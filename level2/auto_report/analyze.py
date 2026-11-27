"""Bước 3 – Phân tích: trung bình, thay đổi % so với hôm qua, phát hiện giá trị bất thường."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

METRICS = {
    "temp_max": "Nhiệt độ cao nhất (°C)",
    "temp_min": "Nhiệt độ thấp nhất (°C)",
    "temp_mean": "Nhiệt độ trung bình (°C)",
    "precipitation": "Lượng mưa (mm)",
}


@dataclass
class MetricSummary:
    name: str
    label: str
    today: float
    yesterday: float | None
    change_pct: float | None
    mean: float
    is_anomaly: bool


@dataclass
class Summary:
    report_date: date
    days: int
    metrics: list[MetricSummary] = field(default_factory=list)
    anomalies: pd.DataFrame = field(default_factory=pd.DataFrame)


def pct_change(today: float, yesterday: float | None) -> float | None:
    """Thay đổi % so với hôm qua; không tính được (thiếu số hoặc hôm qua bằng 0) thì trả None."""
    if yesterday is None or math.isnan(yesterday) or math.isnan(today) or yesterday == 0:
        return None
    return (today - yesterday) / abs(yesterday) * 100


def find_anomalies(df: pd.DataFrame, column: str, threshold: float = 2.0) -> pd.DataFrame:
    """Các dòng lệch khỏi trung bình quá `threshold` độ lệch chuẩn (|z| > threshold)."""
    values = df[column]
    std = values.std()
    if pd.isna(std) or std == 0:
        return df.iloc[0:0].assign(metric=pd.Series(dtype=str), z_score=pd.Series(dtype=float))
    z_scores = (values - values.mean()) / std
    mask = z_scores.abs() > threshold
    return df.loc[mask].assign(metric=column, z_score=z_scores[mask].round(2))


def summarize(df: pd.DataFrame, report_date: date, threshold: float = 2.0) -> Summary:
    """Tóm tắt dữ liệu tính đến `report_date` (gồm cả ngày đó).

    Nếu chưa có dữ liệu đúng ngày `report_date`, dùng ngày gần nhất trước đó.
    """
    window = df[df["date"] <= pd.Timestamp(report_date)].sort_values("date")
    if window.empty:
        raise ValueError(f"Không có dữ liệu nào đến ngày {report_date}")

    today_row = window.iloc[-1]
    yesterday_row = window.iloc[-2] if len(window) >= 2 else None
    actual_date = today_row["date"].date()

    metrics: list[MetricSummary] = []
    anomaly_frames: list[pd.DataFrame] = []
    for column, label in METRICS.items():
        anomalies = find_anomalies(window, column, threshold)
        anomaly_frames.append(anomalies)
        today_value = float(today_row[column])
        yesterday_value = None if yesterday_row is None else float(yesterday_row[column])
        metrics.append(
            MetricSummary(
                name=column,
                label=label,
                today=today_value,
                yesterday=yesterday_value,
                change_pct=pct_change(today_value, yesterday_value),
                mean=float(window[column].mean()),
                is_anomaly=bool((anomalies["date"] == today_row["date"]).any()),
            )
        )

    non_empty = [frame for frame in anomaly_frames if not frame.empty]
    all_anomalies = (
        pd.concat(non_empty, ignore_index=True).sort_values("date")
        if non_empty
        else pd.DataFrame(columns=[*window.columns, "metric", "z_score"])
    )
    return Summary(actual_date, len(window), metrics, all_anomalies)
