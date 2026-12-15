"""Dạy bot qua giao diện chat: hàng chờ câu mới -> quản trị duyệt -> thêm vào intents.json -> train lại.

Luồng:
1. Người dùng chọn đúng chủ đề cho một câu hỏi -> `them_cho_duyet` ghi vào logs/pending.json.
   Câu chưa được duyệt thì KHÔNG ảnh hưởng gì tới bot (tránh bị dạy sai).
2. Quản trị (tab Quản trị, có mật khẩu) gọi `duyet` -> câu được thêm vào `patterns` của intent,
   hoặc `xoa` -> bỏ khỏi hàng chờ.
3. `train_lai` chạy lại đúng quy trình của train.py (CV, chọn model, chọn ngưỡng) trong tiến trình con.
   Sau đó app nạp lại model mới.

Chỉ thêm câu mẫu vào intent đã có; tạo intent mới hoặc sửa câu trả lời vẫn làm bằng tay trong intents.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

import config
from preprocess import normalize

# Chỉ cho một lần train chạy tại một thời điểm
_KHOA_TRAIN = threading.Lock()
# Câu dạy bot dài quá thường là dán nhầm; giới hạn để hàng chờ gọn
MAX_DO_DAI = 200


def _doc_json(path: Path, mac_dinh):
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return mac_dinh
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _ghi_json(data, path: Path) -> None:
    """Ghi ra file tạm rồi thay thế, để file không bị hỏng nếu đang ghi thì dừng giữa chừng."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tam = path.with_name(path.name + ".tmp")
    with open(tam, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tam, path)


def doc_cho_duyet(pending_path: Path = config.PENDING_PATH) -> list[dict]:
    """Danh sách câu đang chờ duyệt: [{"id", "thoi_gian", "cau", "tag"}, ...]."""
    return _doc_json(pending_path, [])


def them_cho_duyet(
    cau: str,
    tag: str,
    intents_path: Path = config.INTENTS_PATH,
    pending_path: Path = config.PENDING_PATH,
) -> tuple[bool, str]:
    """Thêm (câu, tag) vào hàng chờ. Trả về (thành công?, thông báo cho người dùng)."""
    cau = " ".join((cau or "").split())
    if not cau:
        return False, "Bạn chưa nhập câu hỏi."
    if len(cau) > MAX_DO_DAI:
        return False, f"Câu hỏi dài quá (tối đa {MAX_DO_DAI} ký tự)."
    intents = _doc_json(intents_path, {"intents": []})["intents"]
    tags = {it["tag"] for it in intents}
    if tag not in tags:
        return False, "Bạn chưa chọn chủ đề hợp lệ."
    khoa = normalize(cau)
    if not khoa:
        return False, "Câu hỏi không có chữ nào."
    for it in intents:
        if any(normalize(p) == khoa for p in it["patterns"]):
            return False, f"Bot đã biết câu này (chủ đề {it['tag']})."
    cho = doc_cho_duyet(pending_path)
    if any(normalize(c["cau"]) == khoa for c in cho):
        return False, "Câu này đã có trong hàng chờ duyệt."
    moi_id = max((c["id"] for c in cho), default=0) + 1
    cho.append({"id": moi_id, "thoi_gian": datetime.now().isoformat(timespec="seconds"), "cau": cau, "tag": tag})
    _ghi_json(cho, pending_path)
    return True, "Cảm ơn bạn! Câu hỏi đã được gửi, quản trị viên sẽ duyệt rồi train lại bot."


def duyet(
    ids: list[int],
    intents_path: Path = config.INTENTS_PATH,
    pending_path: Path = config.PENDING_PATH,
) -> int:
    """Thêm các câu có id trong `ids` vào patterns của intent tương ứng, bỏ khỏi hàng chờ.

    Trả về số câu đã thêm. Câu trùng với câu đã có hoặc thuộc intent đã bị xóa thì chỉ bỏ khỏi hàng chờ.
    """
    ids = {int(i) for i in ids}
    cho = doc_cho_duyet(pending_path)
    data = _doc_json(intents_path, {"intents": []})
    theo_tag = {it["tag"]: it for it in data["intents"]}
    da_co = {normalize(p) for it in data["intents"] for p in it["patterns"]}
    so_them = 0
    con_lai = []
    for c in cho:
        if c["id"] not in ids:
            con_lai.append(c)
            continue
        khoa = normalize(c["cau"])
        if c["tag"] in theo_tag and khoa not in da_co:
            theo_tag[c["tag"]]["patterns"].append(c["cau"])
            da_co.add(khoa)
            so_them += 1
    if so_them:
        _ghi_json(data, intents_path)
    _ghi_json(con_lai, pending_path)
    return so_them


def xoa(ids: list[int], pending_path: Path = config.PENDING_PATH) -> int:
    """Bỏ các câu có id trong `ids` khỏi hàng chờ (không thêm vào dữ liệu). Trả về số câu đã bỏ."""
    ids = {int(i) for i in ids}
    cho = doc_cho_duyet(pending_path)
    con_lai = [c for c in cho if c["id"] not in ids]
    _ghi_json(con_lai, pending_path)
    return len(cho) - len(con_lai)


def train_lai(timeout: int = 900) -> tuple[bool, str]:
    """Chạy `python train.py` trong tiến trình con. Trả về (thành công?, log của lần train)."""
    if not _KHOA_TRAIN.acquire(blocking=False):
        return False, "Đang có một lần train khác chạy, vui lòng chờ."
    try:
        env = dict(os.environ)
        # Thư mục gốc trong container không được mount -> ghi báo cáo vào reports/
        env.setdefault("MODEL_REPORT_PATH", str(config.REPORTS_DIR / "MODEL_REPORT.md"))
        try:
            kq = subprocess.run(
                [sys.executable, "train.py"], cwd=config.BASE_DIR, env=env,
                capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False, f"Train quá {timeout} giây, đã dừng."
        log = (kq.stdout + ("\n" + kq.stderr if kq.returncode else "")).strip()
        return kq.returncode == 0, log
    finally:
        _KHOA_TRAIN.release()
