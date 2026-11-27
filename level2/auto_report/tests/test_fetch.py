from datetime import date

import pytest
import requests

from fetch import FetchError, fetch_daily_weather


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


class FakeSession:
    """Trả lần lượt các phản hồi (hoặc ném lỗi) đã chuẩn bị, ghi lại tham số đã gửi."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def get(self, url, params, timeout):
        self.calls.append(params)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


GOOD = {"daily": {"time": ["2026-11-11"], "temperature_2m_max": [30]}}


def test_retries_after_network_error_then_succeeds():
    session = FakeSession(requests.ConnectionError("mất mạng"), FakeResponse(GOOD))
    data = fetch_daily_weather(21.0, 105.8, date(2026, 11, 11), 7, session=session, backoff=0)
    assert data == GOOD
    assert len(session.calls) == 2


def test_requests_correct_date_range():
    session = FakeSession(FakeResponse(GOOD))
    fetch_daily_weather(21.0, 105.8, date(2026, 11, 11), 7, session=session, backoff=0)
    assert session.calls[0]["start_date"] == "2026-11-05"
    assert session.calls[0]["end_date"] == "2026-11-11"


def test_raises_fetch_error_after_all_retries():
    session = FakeSession(
        FakeResponse({}, status=500), requests.Timeout("quá lâu"), FakeResponse({"error": True})
    )
    with pytest.raises(FetchError):
        fetch_daily_weather(21.0, 105.8, date(2026, 11, 11), session=session, retries=3, backoff=0)
    assert len(session.calls) == 3
