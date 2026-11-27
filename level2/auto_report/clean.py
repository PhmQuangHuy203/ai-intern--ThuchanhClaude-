"""Bước 2 – Làm sạch: chuẩn hóa cột, xử lý giá trị thiếu, lưu lịch sử ra file."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

log = logging.getLogger(__name__)

# Tên cột của API -> tên cột dùng trong chương trình
COLUMNS = {
    "time": "date",
    "temperature_2m_max": "temp_max",
    "temperature_2m_min": "temp_min",
    "precipitation_sum": "precipitation",
}
TEMP_COLUMNS = ["temp_max", "temp_min"]
NUMERIC_COLUMNS = [*TEMP_COLUMNS, "precipitation"]


def to_dataframe(raw: dict[str, Any]) -> pd.DataFrame:
    """Chuyển phản hồi JSON của API thành DataFrame đã làm sạch."""
    df = pd.DataFrame(raw.get("daily", {})).rename(columns=COLUMNS)
    missing = [col for col in COLUMNS.values() if col not in df.columns]
    if missing:
        raise ValueError(f"Dữ liệu thiếu cột: {missing}")
    return clean(df[list(COLUMNS.values())])


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Chuẩn hóa kiểu dữ liệu, bỏ dòng trùng ngày, điền giá trị thiếu.

    - Ngày không đọc được: bỏ dòng.
    - Trùng ngày: giữ dòng sau cùng (dữ liệu mới nhất).
    - Nhiệt độ thiếu: nội suy tuyến tính từ các ngày lân cận.
    - Lượng mưa thiếu: coi là 0.
    """
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    df = df.dropna(subset=["date"])
    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.drop_duplicates(subset="date", keep="last").sort_values("date").reset_index(drop=True)
    df[TEMP_COLUMNS] = df[TEMP_COLUMNS].interpolate(limit_direction="both")
    df["precipitation"] = df["precipitation"].fillna(0.0)
    df["temp_mean"] = (df["temp_max"] + df["temp_min"]) / 2
    return df


def load_history(path: Path) -> pd.DataFrame:
    """Đọc file lịch sử; chưa có file thì trả về DataFrame rỗng."""
    if not path.exists():
        return pd.DataFrame(columns=list(COLUMNS.values()))
    return clean(pd.read_csv(path))


def merge_history(new: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Gộp dữ liệu mới vào lịch sử (dữ liệu mới thắng khi trùng ngày) và ghi lại file."""
    old = load_history(path)
    frames = [frame for frame in (old, new) if not frame.empty]
    merged = clean(pd.concat(frames, ignore_index=True)) if frames else new
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(path, index=False, date_format="%Y-%m-%d")
    log.info("Lịch sử có %d ngày, lưu tại %s", len(merged), path)
    return merged
