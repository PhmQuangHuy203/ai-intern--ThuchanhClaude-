"""Bước 5–6 – Điểm vào: chạy pipeline một lần hoặc theo lịch hằng ngày.

    python main.py run                    # báo cáo cho hôm nay
    python main.py run --date 2026-11-11  # báo cáo cho một ngày cụ thể
    python main.py schedule               # chạy mỗi ngày lúc REPORT_TIME (mặc định 08:00)
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import schedule

from analyze import summarize
from clean import load_history, merge_history, to_dataframe
from fetch import DEFAULT_URL, FetchError, fetch_daily_weather
from report import write_report

log = logging.getLogger("auto_report")


def env_float(name: str, default: float) -> float:
    return float(os.getenv(name) or default)


def env_int(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


CITY = os.getenv("CITY") or "Hà Nội"
LATITUDE = env_float("LATITUDE", 21.0285)
LONGITUDE = env_float("LONGITUDE", 105.8542)
API_URL = os.getenv("API_URL") or DEFAULT_URL
DAYS = env_int("DAYS", 30)
REPORT_TIME = os.getenv("REPORT_TIME") or "08:00"
TIMEZONE = os.getenv("TZ") or "Asia/Ho_Chi_Minh"
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR") or "output")


def setup_logging(output_dir: Path) -> None:
    """Ghi log ra màn hình và ra file output/logs/auto_report.log."""
    log_dir = output_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_dir / "auto_report.log", encoding="utf-8"),
        ],
        force=True,
    )


def today_local() -> date:
    return datetime.now(ZoneInfo(TIMEZONE)).date()


def run_pipeline(report_date: date, output_dir: Path = OUTPUT_DIR) -> int:
    """Chạy đủ 4 bước. Trả về 0 nếu có báo cáo, 1 nếu không tạo được (không ném lỗi ra ngoài)."""
    history_path = output_dir / "history.csv"
    log.info("=== Bắt đầu báo cáo %s cho ngày %s ===", CITY, report_date)
    try:
        try:
            raw = fetch_daily_weather(LATITUDE, LONGITUDE, report_date, DAYS, url=API_URL)
            df = merge_history(to_dataframe(raw), history_path)
        except (FetchError, ValueError) as err:
            log.error("Không lấy được dữ liệu mới: %s", err)
            df = load_history(history_path)
            if df.empty:
                log.error("Chưa có dữ liệu lịch sử để dùng thay. Dừng, không tạo báo cáo.")
                return 1
            log.warning("Dùng dữ liệu lịch sử đã lưu (%d ngày) để tạo báo cáo.", len(df))

        # Chỉ phân tích DAYS ngày gần nhất tính đến ngày báo cáo, dù lịch sử dài hơn
        window = df[df["date"] <= str(report_date)].sort_values("date").tail(DAYS)
        summary = summarize(window, report_date)
        if summary.report_date != report_date:
            log.warning("Chưa có dữ liệu ngày %s, dùng ngày %s", report_date, summary.report_date)
        excel_path, _ = write_report(window, summary, output_dir, CITY)
        log.info("Hoàn tất: %s (%d giá trị bất thường)", excel_path, len(summary.anomalies))
        return 0
    except Exception:  # lưới an toàn cuối cùng: ghi traceback vào log thay vì làm sập chương trình
        log.exception("Pipeline lỗi ngoài dự kiến")
        return 1


def run_schedule(at: str, run_now: bool) -> None:
    """Chạy pipeline mỗi ngày lúc `at` (giờ theo biến TZ)."""
    schedule.every().day.at(at, TIMEZONE).do(lambda: run_pipeline(today_local()))
    log.info("Đã lên lịch chạy mỗi ngày lúc %s (%s). Ctrl+C để dừng.", at, TIMEZONE)
    if run_now:
        run_pipeline(today_local())
    while True:
        schedule.run_pending()
        time.sleep(30)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Báo cáo thời tiết tự động hằng ngày")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Chạy pipeline một lần")
    run.add_argument("--date", type=date.fromisoformat, help="Ngày báo cáo YYYY-MM-DD (mặc định: hôm nay)")

    sched = sub.add_parser("schedule", help="Chạy theo lịch hằng ngày")
    sched.add_argument("--time", default=REPORT_TIME, help="Giờ chạy HH:MM (mặc định REPORT_TIME)")
    sched.add_argument("--run-now", action="store_true", help="Chạy ngay một lần khi khởi động")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(OUTPUT_DIR)
    if args.command == "run":
        return run_pipeline(args.date or today_local())
    try:
        run_schedule(args.time, args.run_now)
    except KeyboardInterrupt:
        log.info("Đã dừng lịch chạy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
