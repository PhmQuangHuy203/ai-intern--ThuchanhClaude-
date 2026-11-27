# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A daily weather report pipeline: fetch daily data from the Open-Meteo API (free, no key), clean it, analyze it, and write an Excel report with a chart. Defaults to Hà Nội, last 30 days. Docstrings, comments, log messages, Excel sheet names and column labels are in Vietnamese; keep new ones in Vietnamese to match.

## Commands

All Python runs inside the container (see "Quy tắc riêng" below). Rebuild the image after changing code or `requirements.txt`, because the code is copied into the image, not mounted.

```bash
docker compose build                                                   # build/rebuild the image
docker compose up --build                                              # one report now, then daily at 08:00
docker compose run --rm report pytest -q                               # all tests (no network; the API is faked)
docker compose run --rm report pytest tests/test_fetch.py::test_retries_after_network_error_then_succeeds   # one test
docker compose run --rm report python main.py run                      # one report for today (TZ-local date)
docker compose run --rm report python main.py run --date 2026-11-11    # report for a specific date
docker compose down
```

`pytest.ini` sets `pythonpath = .`, so tests import modules by flat name (`import main`, `from fetch import ...`). There is no package; all modules live at the repo root.

## Architecture

Linear pipeline, one module per step, orchestrated by `main.run_pipeline`:

`fetch.fetch_daily_weather` (raw JSON) → `clean.to_dataframe` → `clean.merge_history` (merges into and rewrites `output/history.csv`) → slice to the last `DAYS` rows up to the report date → `analyze.summarize` (returns a `Summary` dataclass) → `report.write_report` (writes `chart_YYYY-MM-DD.png` and `report_YYYY-MM-DD.xlsx` with sheets `Tóm tắt`, `Dữ liệu`, `Bất thường`).

Key cross-module behaviors:
- **Graceful degradation.** `run_pipeline` never raises. If fetching or parsing fails (`FetchError` or `ValueError`), it falls back to `history.csv`. With no history it returns exit code 1. Any other exception is logged with a traceback and also returns 1. Keep this contract when you change the pipeline.
- **`clean.clean` is the single normalizer.** It runs on fresh API data, on loaded history and on merged data. It parses dates, dedupes by date (last wins, so new data overrides history), interpolates missing temperatures, sets missing precipitation to 0 and derives `temp_mean`. Internal column names are `date, temp_max, temp_min, precipitation, temp_mean`, mapped from API names in `clean.COLUMNS`.
- **Report date may shift.** If there is no row for the requested date, `summarize` uses the latest earlier date, and output filenames use `summary.report_date`, not the requested date.
- **Anomalies** use |z| > 2 within the analysis window, per metric in `analyze.METRICS`.

## Configuration gotchas

- Env vars (`CITY`, `LATITUDE`, `LONGITUDE`, `API_URL`, `DAYS`, `REPORT_TIME`, `TZ`, `OUTPUT_DIR`) are read into module-level constants in `main.py` **at import time**. Tests override them with `monkeypatch.setattr(main, "DAYS", ...)`, not by setting env vars. `.env` is loaded only by docker-compose; plain `python main.py` does not read it.
- `fetch.py` hard-codes `timezone: Asia/Ho_Chi_Minh` in the API params, independent of the `TZ` env var.
- Fetch retries sleep `backoff * attempt` seconds. Tests pass `backoff=0` and inject a fake `session`. Do the same in new fetch tests.
- `report.py` forces the matplotlib `Agg` backend before importing pyplot so it runs headless in the container.
- The Open-Meteo forecast endpoint only covers roughly the last 3 months. Older dates need `archive-api.open-meteo.com`.
- `output/` and `.env` are git-ignored. `output/` is bind-mounted into the container at `/app/output`.

## Quy tắc riêng

- Luôn trả lời bằng tiếng Việt.
- Mọi lệnh Python chạy trong container, không chạy python trực tiếp trên máy.
- Chạy test bằng: `docker compose run --rm report pytest -q`
- Chạy báo cáo bằng: `docker compose run --rm report python main.py run`
- Không sửa file ngoài `tests/` khi chưa hỏi tôi.
