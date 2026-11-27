from datetime import date

import pandas as pd
import pytest

from analyze import find_anomalies, pct_change, summarize
from clean import clean


def make_df(temps, start="2026-11-01"):
    dates = pd.date_range(start, periods=len(temps), freq="D")
    return clean(
        pd.DataFrame(
            {
                "date": dates,
                "temp_max": temps,
                "temp_min": [t - 8 for t in temps],
                "precipitation": [0.0] * len(temps),
            }
        )
    )


def test_pct_change_normal_and_edge_cases():
    assert pct_change(110, 100) == pytest.approx(10.0)
    assert pct_change(90, 100) == pytest.approx(-10.0)
    assert pct_change(5, 0) is None
    assert pct_change(5, None) is None
    assert pct_change(5, float("nan")) is None


def test_find_anomalies_flags_values_beyond_two_std():
    df = make_df([25, 26, 25, 24, 25, 26, 25, 24, 25, 40])
    anomalies = find_anomalies(df, "temp_max")
    assert anomalies["temp_max"].tolist() == [40]
    assert anomalies["z_score"].iloc[0] > 2


def test_find_anomalies_constant_series_has_none():
    df = make_df([25] * 10)
    assert find_anomalies(df, "temp_max").empty


def test_summarize_today_yesterday_and_mean():
    df = make_df([20, 22, 24, 26])
    summary = summarize(df, date(2026, 11, 4))
    temp_max = next(m for m in summary.metrics if m.name == "temp_max")
    assert summary.report_date == date(2026, 11, 4)
    assert temp_max.today == 26
    assert temp_max.yesterday == 24
    assert temp_max.change_pct == pytest.approx(8.333, rel=1e-3)
    assert temp_max.mean == 23


def test_summarize_ignores_future_rows_and_falls_back_to_latest_day():
    df = make_df([20, 22, 24, 26])  # 01/11 – 04/11
    summary = summarize(df, date(2026, 11, 3))
    assert summary.report_date == date(2026, 11, 3)
    assert summary.days == 3

    later = summarize(df, date(2026, 11, 30))  # chưa có dữ liệu ngày 30 -> dùng 04/11
    assert later.report_date == date(2026, 11, 4)


def test_summarize_marks_today_as_anomaly():
    df = make_df([25, 26, 25, 24, 25, 26, 25, 24, 25, 40])
    summary = summarize(df, date(2026, 11, 10))
    temp_max = next(m for m in summary.metrics if m.name == "temp_max")
    assert temp_max.is_anomaly
    assert not summary.anomalies.empty


def test_summarize_without_data_raises():
    with pytest.raises(ValueError):
        summarize(make_df([20, 21]), date(2025, 1, 1))
