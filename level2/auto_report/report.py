"""Bước 4 – Xuất báo cáo: biểu đồ xu hướng (PNG) và file Excel có sheet tóm tắt."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # vẽ ra file, không cần màn hình (chạy được trong container)
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from openpyxl.drawing.image import Image as XLImage  # noqa: E402

from analyze import Summary  # noqa: E402

log = logging.getLogger(__name__)


def plot_trend(df: pd.DataFrame, summary: Summary, path: Path) -> Path:
    """Vẽ nhiệt độ cao/thấp (đường) và lượng mưa (cột), đánh dấu ngày bất thường."""
    fig, ax_temp = plt.subplots(figsize=(10, 5))
    ax_rain = ax_temp.twinx()

    ax_rain.bar(df["date"], df["precipitation"], color="#9ecae1", alpha=0.6, label="Lượng mưa (mm)")
    ax_temp.plot(df["date"], df["temp_max"], color="#d62728", marker="o", label="Cao nhất (°C)")
    ax_temp.plot(df["date"], df["temp_min"], color="#1f77b4", marker="o", label="Thấp nhất (°C)")

    temp_anomalies = summary.anomalies[summary.anomalies["metric"].isin(["temp_max", "temp_min"])]
    for _, row in temp_anomalies.iterrows():
        ax_temp.scatter(row["date"], row[row["metric"]], s=160, facecolors="none", edgecolors="black")

    ax_temp.set_zorder(ax_rain.get_zorder() + 1)
    ax_temp.patch.set_visible(False)
    ax_temp.set_title(f"Xu hướng thời tiết đến ngày {summary.report_date:%d/%m/%Y}")
    ax_temp.set_ylabel("Nhiệt độ (°C)")
    ax_rain.set_ylabel("Lượng mưa (mm)")
    handles = ax_temp.get_legend_handles_labels()[0] + ax_rain.get_legend_handles_labels()[0]
    labels = ax_temp.get_legend_handles_labels()[1] + ax_rain.get_legend_handles_labels()[1]
    ax_temp.legend(handles, labels, loc="upper left")
    fig.autofmt_xdate()
    fig.tight_layout()

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


def summary_table(summary: Summary) -> pd.DataFrame:
    """Bảng tóm tắt từng chỉ số cho sheet đầu tiên của file Excel."""
    rows = []
    for metric in summary.metrics:
        rows.append(
            {
                "Chỉ số": metric.label,
                "Hôm nay": round(metric.today, 2),
                "Hôm qua": None if metric.yesterday is None else round(metric.yesterday, 2),
                "Thay đổi (%)": None if metric.change_pct is None else round(metric.change_pct, 1),
                f"Trung bình {summary.days} ngày": round(metric.mean, 2),
                "Bất thường hôm nay": "CÓ" if metric.is_anomaly else "",
            }
        )
    return pd.DataFrame(rows)


def write_report(
    df: pd.DataFrame, summary: Summary, out_dir: Path, city: str = ""
) -> tuple[Path, Path]:
    """Ghi file Excel (3 sheet) và biểu đồ PNG. Trả về (đường dẫn Excel, đường dẫn PNG)."""
    stamp = f"{summary.report_date:%Y-%m-%d}"
    chart_path = plot_trend(df, summary, out_dir / f"chart_{stamp}.png")
    excel_path = out_dir / f"report_{stamp}.xlsx"

    data = df.assign(date=df["date"].dt.strftime("%Y-%m-%d"))
    anomalies = summary.anomalies.copy()
    if not anomalies.empty:
        anomalies["date"] = pd.to_datetime(anomalies["date"]).dt.strftime("%Y-%m-%d")

    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        header = pd.DataFrame(
            {"Báo cáo": [f"Thời tiết {city}".strip(), f"Ngày {summary.report_date:%d/%m/%Y}"]}
        )
        header.to_excel(writer, sheet_name="Tóm tắt", index=False)
        summary_table(summary).to_excel(writer, sheet_name="Tóm tắt", index=False, startrow=4)
        data.to_excel(writer, sheet_name="Dữ liệu", index=False)
        anomalies.to_excel(writer, sheet_name="Bất thường", index=False)

        sheet = writer.sheets["Tóm tắt"]
        for column_cells in sheet.columns:
            width = max(len(str(cell.value or "")) for cell in column_cells)
            sheet.column_dimensions[column_cells[0].column_letter].width = min(width + 2, 40)
        sheet.add_image(XLImage(str(chart_path)), "A12")

    log.info("Đã ghi báo cáo %s và biểu đồ %s", excel_path, chart_path)
    return excel_path, chart_path
