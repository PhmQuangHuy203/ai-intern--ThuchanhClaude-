"""Đọc data/intents.json, kiểm tra dữ liệu và chia train/test 80/20 có stratify, theo nhóm câu.

Câu có dấu và câu không dấu cùng nội dung ("Tạm biệt" / "tam biet") là một nhóm và luôn nằm cùng một phía
(train hoặc test, và cùng một fold khi CV), để điểm test / CV không cao giả vì model đã thấy bản kia.

Chạy: docker compose run --rm dev python dataset.py  (in thống kê dữ liệu và kết quả chia tập)
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from sklearn.model_selection import StratifiedGroupKFold

import config
from preprocess import normalize, normalize_no_accents


@dataclass
class Split:
    """Kết quả chia tập: câu gốc (chưa tiền xử lý) và nhãn intent."""

    x_train: list[str]
    x_test: list[str]
    y_train: list[str]
    y_test: list[str]


def load_intents(path: Path = config.INTENTS_PATH) -> list[dict]:
    """Đọc danh sách intent từ file JSON có dạng {"intents": [...]}."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)["intents"]


def validate_intents(intents: list[dict]) -> list[str]:
    """Kiểm tra dữ liệu theo yêu cầu đề bài, trả về danh sách lỗi (rỗng = hợp lệ)."""
    loi: list[str] = []
    if len(intents) < config.MIN_INTENTS:
        loi.append(f"Cần ít nhất {config.MIN_INTENTS} intent, hiện có {len(intents)}")
    tags = [it.get("tag") for it in intents]
    for tag, n in Counter(tags).items():
        if n > 1:
            loi.append(f"Tag '{tag}' bị lặp {n} lần")
    for it in intents:
        tag = it.get("tag")
        n_pat = len(it.get("patterns", []))
        n_res = len(it.get("responses", []))
        if n_pat < config.MIN_PATTERNS:
            loi.append(f"'{tag}': cần ít nhất {config.MIN_PATTERNS} câu mẫu, hiện có {n_pat}")
        if not config.MIN_RESPONSES <= n_res <= config.MAX_RESPONSES:
            loi.append(
                f"'{tag}': cần {config.MIN_RESPONSES}–{config.MAX_RESPONSES} câu trả lời, hiện có {n_res}"
            )
    # Cùng một câu (sau chuẩn hóa) ở hai intent: to_xy chỉ giữ lần đầu, nhãn còn lại bị bỏ âm thầm
    noi_gap: dict[str, str] = {}
    for it in intents:
        for p in it.get("patterns", []):
            khoa = normalize(p)
            truoc = noi_gap.setdefault(khoa, it.get("tag"))
            if khoa and truoc != it.get("tag"):
                loi.append(f"Câu '{p}' nằm ở cả '{truoc}' và '{it.get('tag')}'")
    return loi


def to_xy(intents: list[dict]) -> tuple[list[str], list[str]]:
    """Trải phẳng thành (câu, nhãn), bỏ câu trùng sau khi chuẩn hóa.

    Bỏ trùng TRƯỚC khi chia tập để cùng một câu không rơi vào cả train lẫn test
    (nếu không, điểm trên tập test sẽ cao giả vì model đã "thấy" câu đó).
    """
    texts: list[str] = []
    labels: list[str] = []
    da_gap: set[str] = set()
    for it in intents:
        for p in it["patterns"]:
            khoa = normalize(p)
            if not khoa or khoa in da_gap:
                continue
            da_gap.add(khoa)
            texts.append(p)
            labels.append(it["tag"])
    return texts, labels


def split_data(
    texts: list[str],
    labels: list[str],
    test_size: float = config.TEST_SIZE,
    seed: int = config.SEED,
) -> Split:
    """Chia train/test có stratify (tỷ lệ mỗi intent gần như nhau) và theo nhóm câu (xem `nhom_cau`)."""
    idx_tr, idx_te = chia_theo_nhom(texts, labels, test_size, seed)
    return Split([texts[i] for i in idx_tr], [texts[i] for i in idx_te],
                 [labels[i] for i in idx_tr], [labels[i] for i in idx_te])


def nhom_cau(texts: list[str]) -> list[str]:
    """Mã nhóm của từng câu: chuỗi đã bỏ dấu, nên câu có dấu và không dấu cùng nội dung chung một nhóm."""
    return [normalize_no_accents(t) for t in texts]


def chia_theo_nhom(texts: list[str], labels: list[str], test_size: float, seed: int) -> tuple[list[int], list[int]]:
    """Chỉ số (train, test). Lấy fold đầu của StratifiedGroupKFold với số fold = 1 / test_size (0.2 -> 5),
    nên tập test khoảng `test_size`, có đủ mọi intent và không nhóm câu nào nằm ở cả hai phía."""
    k = max(2, round(1 / test_size))
    cv = StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=seed)
    idx_tr, idx_te = next(cv.split(texts, labels, groups=nhom_cau(texts)))
    return [int(i) for i in idx_tr], [int(i) for i in idx_te]


def load_oos(path: Path = config.OOS_PATH) -> list[str]:
    """Đọc câu ngoài phạm vi (mỗi dòng một câu, bỏ dòng trống và dòng bắt đầu bằng #)."""
    with open(path, encoding="utf-8") as f:
        return [d.strip() for d in f if d.strip() and not d.startswith("#")]


def main() -> int:
    intents = load_intents()
    loi = validate_intents(intents)
    if loi:
        print("Dữ liệu chưa hợp lệ:")
        for l in loi:
            print(" -", l)
        return 1

    texts, labels = to_xy(intents)
    sp = split_data(texts, labels)
    dem_train, dem_test = Counter(sp.y_train), Counter(sp.y_test)

    print(f"Số intent: {len(intents)} | số câu (đã bỏ trùng): {len(texts)}")
    print(f"Train: {len(sp.x_train)} | Test: {len(sp.x_test)} | seed={config.SEED}")
    print(f"{'intent':<16}{'train':>7}{'test':>6}")
    for it in intents:
        tag = it["tag"]
        print(f"{tag:<16}{dem_train[tag]:>7}{dem_test[tag]:>6}")
    print(f"Câu ngoài phạm vi (oos.txt): {len(load_oos())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
