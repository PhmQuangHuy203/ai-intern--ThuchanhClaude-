from datetime import date

import main
from fetch import FetchError


def failing_fetch(*args, **kwargs):
    raise FetchError("API lỗi")


def test_api_down_without_history_does_not_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "fetch_daily_weather", failing_fetch)
    assert main.run_pipeline(date(2026, 11, 11), tmp_path) == 1
    assert not list(tmp_path.glob("report_*.xlsx"))


def test_api_down_uses_saved_history(tmp_path, monkeypatch):
    (tmp_path / "history.csv").write_text(
        "date,temp_max,temp_min,precipitation\n"
        "2026-11-10,30,20,0\n"
        "2026-11-11,31,21,2\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(main, "fetch_daily_weather", failing_fetch)
    assert main.run_pipeline(date(2026, 11, 11), tmp_path) == 0
    assert (tmp_path / "report_2026-11-11.xlsx").exists()
    assert (tmp_path / "chart_2026-11-11.png").exists()


def test_report_only_uses_last_days_window(tmp_path, monkeypatch):
    import pandas as pd

    rows = ["date,temp_max,temp_min,precipitation"]
    rows += [f"2026-11-{day:02d},{30 + day},20,0" for day in range(1, 11)]
    (tmp_path / "history.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(main, "fetch_daily_weather", failing_fetch)
    monkeypatch.setattr(main, "DAYS", 3)

    assert main.run_pipeline(date(2026, 11, 10), tmp_path) == 0
    data = pd.read_excel(tmp_path / "report_2026-11-10.xlsx", sheet_name="Dữ liệu")
    assert data["date"].tolist() == ["2026-11-08", "2026-11-09", "2026-11-10"]
