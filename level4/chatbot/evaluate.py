"""Hàm đánh giá dùng chung cho mọi model: accuracy, F1 từng intent, confusion matrix, tỷ lệ hỏi lại.

Baseline (ngày 7) và MLP (ngày 8–9) đều gọi các hàm ở đây để số liệu so sánh được với nhau.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import matplotlib

matplotlib.use("Agg")  # vẽ ra file, không cần màn hình (chạy trong container)
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    ConfusionMatrixDisplay,
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedGroupKFold  # noqa: E402

from dataset import nhom_cau  # noqa: E402


def evaluate(y_true: list[str], y_pred: list[str], labels: list[str]) -> dict:
    """Tính accuracy, macro-F1, precision/recall/F1 từng intent và confusion matrix.

    `labels` cố định thứ tự hàng/cột của confusion matrix (thường là thứ tự intent trong intents.json).
    """
    report = classification_report(
        y_true, y_pred, labels=labels, output_dict=True, zero_division=0
    )
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        "per_intent": {
            tag: {
                "precision": round(report[tag]["precision"], 4),
                "recall": round(report[tag]["recall"], 4),
                "f1": round(report[tag]["f1-score"], 4),
                "support": int(report[tag]["support"]),
            }
            for tag in labels
        },
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }


def reject_rate(max_probs, threshold: float) -> float:
    """Tỷ lệ câu có xác suất cao nhất dưới ngưỡng, tức là bot sẽ hỏi lại.

    - Trên câu ngoài phạm vi (oos.txt): càng cao càng tốt.
    - Trên câu hợp lệ của tập test: càng thấp càng tốt (từ chối nhầm).
    """
    max_probs = np.asarray(max_probs, dtype=float)
    if max_probs.size == 0:
        return 0.0
    return float((max_probs < threshold).mean())


def save_confusion_matrix(
    y_true: list[str], y_pred: list[str], labels: list[str], path: Path, title: str
) -> Path:
    """Vẽ confusion matrix (hàng = nhãn thật, cột = nhãn dự đoán) và lưu PNG."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 8))
    ConfusionMatrixDisplay.from_predictions(
        y_true, y_pred, labels=labels, ax=ax, colorbar=False, xticks_rotation=45, cmap="Blues"
    )
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def save_json(data: dict, path: Path) -> Path:
    """Ghi JSON tiếng Việt (không escape dấu), thụt lề cho dễ đọc."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def format_report(name: str, metrics: dict) -> str:
    """Chuỗi tóm tắt để in ra màn hình: accuracy, macro-F1 và các intent có F1 < 1."""
    dong = [f"[{name}] accuracy={metrics['accuracy']:.3f} | macro-F1={metrics['macro_f1']:.3f}"]
    yeu = {t: m for t, m in metrics["per_intent"].items() if m["f1"] < 1.0}
    for tag, m in sorted(yeu.items(), key=lambda kv: kv[1]["f1"]):
        dong.append(f"    {tag:<16} P={m['precision']:.2f} R={m['recall']:.2f} F1={m['f1']:.2f}")
    return "\n".join(dong)


# ---- Cross-validation và chọn ngưỡng (chỉ dùng tập train + oos.txt, không dùng test) ----

def cross_val_proba(
    make_model: Callable[[], object],
    x: list[str],
    y: list[str],
    labels: list[str],
    folds: int,
    seed: int,
) -> np.ndarray:
    """Xác suất out-of-fold: mỗi câu train được dự đoán bởi model KHÔNG học câu đó (kể cả bản có dấu /
    không dấu của nó: fold chia theo nhóm câu `dataset.nhom_cau`).

    `make_model()` trả về model mới chưa fit, có `fit`, `predict_proba` và `classes_`
    (Pipeline của scikit-learn và MLPClassifier đều thỏa). Cột kết quả theo thứ tự `labels`.
    """
    x_arr, y_arr = np.asarray(x, dtype=object), np.asarray(y)
    oof = np.zeros((len(x), len(labels)))
    cv = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=seed)
    for idx_tr, idx_va in cv.split(x_arr, y_arr, groups=nhom_cau(list(x))):
        model = make_model().fit(list(x_arr[idx_tr]), list(y_arr[idx_tr]))
        cot = [labels.index(c) for c in model.classes_]
        oof[np.ix_(idx_va, cot)] = model.predict_proba(list(x_arr[idx_va]))
    return oof


def proba_to_labels(proba: np.ndarray, labels: list[str]) -> list[str]:
    """Lấy intent có xác suất cao nhất cho từng dòng."""
    return [labels[i] for i in proba.argmax(axis=1)]


def threshold_table(
    valid_proba: np.ndarray,
    y_valid: list[str],
    labels: list[str],
    oos_max_probs,
    grid=None,
) -> list[dict]:
    """Với mỗi ngưỡng: tỷ lệ câu hợp lệ được trả lời ĐÚNG và tỷ lệ câu ngoài phạm vi bị hỏi lại.

    score = trung bình hai tỷ lệ trên (cân bằng giữa "trả lời được" và "biết hỏi lại").
    """
    grid = np.round(np.arange(0.10, 0.91, 0.05), 2) if grid is None else grid
    max_p = valid_proba.max(axis=1)
    dung = np.array(proba_to_labels(valid_proba, labels)) == np.asarray(y_valid)
    oos_max_probs = np.asarray(oos_max_probs, dtype=float)
    bang = []
    for t in grid:
        tra_loi_dung = float(((max_p >= t) & dung).mean())
        oos_hoi_lai = reject_rate(oos_max_probs, t)
        bang.append({
            "threshold": float(t),
            "valid_answered_correct": tra_loi_dung,
            "valid_rejected": reject_rate(max_p, t),
            "oos_rejected": oos_hoi_lai,
            "score": (tra_loi_dung + oos_hoi_lai) / 2,
        })
    return bang


def choose_threshold(bang: list[dict], tolerance: float = 0.02) -> float:
    """Ngưỡng NHỎ NHẤT có score cách score cao nhất không quá `tolerance`.

    Khi nhiều ngưỡng gần như ngang điểm, chọn ngưỡng nhỏ để bot ít hỏi lại câu hợp lệ
    (hỏi lại quá nhiều làm người dùng khó chịu hơn là thỉnh thoảng trả lời câu ngoài phạm vi).
    """
    cao_nhat = max(r["score"] for r in bang)
    return min(r["threshold"] for r in bang if r["score"] >= cao_nhat - tolerance)


# ---- Chấm một model đã fit trên tập test ----

def score_model(model, x_test, y_test, labels, oos, threshold: float) -> tuple[dict, list[str]]:
    """Trả về (metrics, y_pred) trên tập test, kèm tỷ lệ hỏi lại trên test và oos ở `threshold`."""
    proba = proba_by_labels(model, x_test, labels)
    y_pred = proba_to_labels(proba, labels)
    m = evaluate(y_test, y_pred, labels)
    m["threshold"] = threshold
    m["reject_rate_test"] = reject_rate(proba.max(axis=1), threshold)
    m["reject_rate_oos"] = reject_rate(proba_by_labels(model, oos, labels).max(axis=1), threshold)
    return m, y_pred


def proba_by_labels(model, x, labels) -> np.ndarray:
    """predict_proba với cột sắp lại theo thứ tự `labels`."""
    p = model.predict_proba(list(x))
    out = np.zeros((len(x), len(labels)))
    out[:, [labels.index(c) for c in model.classes_]] = p
    return out


def save_loss_curve(history: dict, path: Path, title: str) -> Path:
    """Vẽ loss theo epoch: train và validation (nếu có). Validation tách từ tập train, không phải test."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    epochs = range(1, len(history["train_loss"]) + 1)
    ax.plot(epochs, history["train_loss"], label="train")
    if history.get("val_loss"):
        ax.plot(epochs, history["val_loss"], label="validation")
    ax.set_xlabel("epoch")
    ax.set_ylabel("cross-entropy loss")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path
