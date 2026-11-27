"""Bước 1 – Thu thập: gọi API Open-Meteo lấy thời tiết theo ngày, có thử lại khi lỗi."""

from __future__ import annotations

import logging
import time
from datetime import date, timedelta
from typing import Any

import requests

log = logging.getLogger(__name__)

DEFAULT_URL = "https://api.open-meteo.com/v1/forecast"
DAILY_FIELDS = "temperature_2m_max,temperature_2m_min,precipitation_sum"


class FetchError(RuntimeError):
    """API không trả được dữ liệu dùng được, kể cả sau khi đã thử lại."""


def fetch_daily_weather(
    latitude: float,
    longitude: float,
    end: date,
    days: int = 30,
    *,
    url: str = DEFAULT_URL,
    retries: int = 3,
    timeout: float = 10.0,
    backoff: float = 2.0,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Lấy `days` ngày dữ liệu, kết thúc ở ngày `end`.

    Thử lại tối đa `retries` lần khi lỗi mạng, lỗi HTTP hoặc phản hồi sai định dạng,
    chờ `backoff * số lần thử` giây giữa các lần. Hết lượt thì ném `FetchError`.
    """
    params: dict[str, str | float] = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": DAILY_FIELDS,
        "timezone": "Asia/Ho_Chi_Minh",
        "start_date": (end - timedelta(days=days - 1)).isoformat(),
        "end_date": end.isoformat(),
    }
    http = session or requests.Session()
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            response = http.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            data: dict[str, Any] = response.json()
            if "daily" not in data:
                raise ValueError(f"Phản hồi thiếu khóa 'daily': {str(data)[:200]}")
            log.info(
                "Đã lấy %d ngày dữ liệu (lần thử %d)", len(data["daily"].get("time", [])), attempt
            )
            return data
        except (requests.RequestException, ValueError) as err:
            last_error = err
            log.warning("Lần thử %d/%d thất bại: %s", attempt, retries, err)
            if attempt < retries:
                time.sleep(backoff * attempt)

    raise FetchError(f"Không lấy được dữ liệu sau {retries} lần thử: {last_error}")
