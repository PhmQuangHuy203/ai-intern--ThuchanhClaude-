import math

import pandas as pd

from clean import clean, load_history, merge_history, to_dataframe


def raw_payload(**overrides):
    daily = {
        "time": ["2026-11-01", "2026-11-02", "2026-11-03"],
        "temperature_2m_max": [30.0, None, 26.0],
        "temperature_2m_min": [20.0, 21.0, 22.0],
        "precipitation_sum": [0.0, None, 5.5],
    }
    daily.update(overrides)
    return {"daily": daily}


def test_to_dataframe_renames_columns_and_adds_mean():
    df = to_dataframe(raw_payload())
    assert list(df.columns) == ["date", "temp_max", "temp_min", "precipitation", "temp_mean"]
    assert df["date"].dtype.kind == "M"  # kiểu datetime
    assert df.loc[0, "temp_mean"] == 25.0


def test_missing_temperature_is_interpolated():
    df = to_dataframe(raw_payload())
    assert df.loc[1, "temp_max"] == 28.0  # nằm giữa 30 và 26


def test_missing_precipitation_becomes_zero():
    df = to_dataframe(raw_payload())
    assert df.loc[1, "precipitation"] == 0.0


def test_duplicate_dates_keep_latest_and_bad_dates_dropped():
    df = pd.DataFrame(
        {
            "date": ["2026-11-02", "khong-phai-ngay", "2026-11-01", "2026-11-02"],
            "temp_max": [30, 31, 29, 33],
            "temp_min": [20, 21, 19, 23],
            "precipitation": [0, 0, 1, 2],
        }
    )
    result = clean(df)
    assert result["date"].dt.strftime("%Y-%m-%d").tolist() == ["2026-11-01", "2026-11-02"]
    assert result.loc[1, "temp_max"] == 33  # dòng trùng sau cùng thắng


def test_text_numbers_are_converted():
    df = pd.DataFrame(
        {"date": ["2026-11-01"], "temp_max": ["30.5"], "temp_min": ["abc"], "precipitation": ["1"]}
    )
    result = clean(df)
    assert result.loc[0, "temp_max"] == 30.5
    assert math.isnan(result.loc[0, "temp_min"])  # không đoán được khi chỉ có 1 dòng


def test_to_dataframe_rejects_missing_columns():
    payload = {"daily": {"time": ["2026-11-01"], "temperature_2m_max": [30]}}
    try:
        to_dataframe(payload)
    except ValueError as err:
        assert "thiếu cột" in str(err)
    else:
        raise AssertionError("phải báo lỗi khi thiếu cột")


def test_merge_history_appends_and_overwrites(tmp_path):
    path = tmp_path / "history.csv"
    first = to_dataframe(raw_payload())
    merge_history(first, path)

    newer = to_dataframe(
        {
            "daily": {
                "time": ["2026-11-03", "2026-11-04"],
                "temperature_2m_max": [27.0, 25.0],
                "temperature_2m_min": [22.0, 18.0],
                "precipitation_sum": [0.0, 1.0],
            }
        }
    )
    merged = merge_history(newer, path)

    assert len(merged) == 4
    assert merged.loc[merged["date"] == "2026-11-03", "temp_max"].item() == 27.0
    assert len(load_history(path)) == 4
