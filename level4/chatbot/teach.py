"""Quản trị dữ liệu của bot (tab Quản trị): sửa câu trả lời và train lại.

- `ds_cau_tra_loi` / `sua_cau_tra_loi`: xem và sửa câu trả lời đang có (`responses`, `followups`, `qa`) trong
  data/intents.json. Bot dùng câu mới ngay, không cần train lại.
- `train_lai`: chạy lại đúng quy trình của train.py (CV, chọn model, chọn ngưỡng) trong tiến trình con.
  Sau đó app nạp lại model mới.

Thêm câu mẫu (`patterns`), cặp hỏi–đáp (`qa`), intent mới hay từ khóa `followups` thì sửa tay intents.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import config

# Chỉ cho một lần train chạy tại một thời điểm
_KHOA_TRAIN = threading.Lock()
# Đọc - sửa - ghi intents.json phải trọn một lượt, để hai quản trị thao tác cùng lúc không ghi đè nhau
_KHOA_DU_LIEU = threading.Lock()
# Câu trả lời dài quá thường là dán nhầm
MAX_TRA_LOI = 500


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


def _cac_muc(it: dict) -> list[tuple[str, str, str]]:
    """(mã mục, mô tả, câu trả lời) của mọi câu trả lời trong một intent.

    Mã mục: "responses:<số thứ tự>", "followups:<từ khóa>", "qa:<câu hỏi>".
    """
    khong_dung = " (không dùng: chủ đề này chỉ trả lời theo từ khóa)" if it.get("chi_theo_tu_khoa") else ""
    return (
        [(f"responses:{i}", f"Câu trả lời chung {i + 1}{khong_dung}", c) for i, c in enumerate(it["responses"])]
        + [(f"followups:{k}", f"Khi câu hỏi có từ \"{k}\"", c) for k, c in it.get("followups", {}).items()]
        + [(f"qa:{q['cau']}", f"Câu đã dạy \"{q['cau']}\"", q["tra_loi"]) for q in it.get("qa", [])]
    )


def ds_cau_tra_loi(tag: str, intents_path: Path = config.INTENTS_PATH) -> list[tuple[str, str, str]]:
    """Các câu trả lời sửa được của chủ đề `tag`: [(mã mục, mô tả, câu trả lời), ...]; tag lạ -> []."""
    for it in _doc_json(intents_path, {"intents": []})["intents"]:
        if it["tag"] == tag:
            return _cac_muc(it)
    return []


def sua_cau_tra_loi(
    tag: str, muc: str, cu: str, moi: str, intents_path: Path = config.INTENTS_PATH,
) -> tuple[bool, str]:
    """Thay câu trả lời ở mục `muc` (mã do `ds_cau_tra_loi` trả về) của chủ đề `tag`. Trả về (đã lưu?, thông báo).

    `cu` là câu trả lời lúc quản trị mở ra sửa: dữ liệu hiện tại khác `cu` nghĩa là người khác vừa sửa,
    khi đó không lưu để khỏi ghi đè.
    """
    moi = (moi or "").strip()
    if not tag or not muc:
        return False, "❌ Chưa lưu: hãy chọn chủ đề và câu trả lời cần sửa."
    if not moi:
        return False, "❌ Chưa lưu: câu trả lời không được để trống."
    if len(moi) > MAX_TRA_LOI:
        return False, f"❌ Chưa lưu: câu trả lời dài {len(moi)} ký tự (tối đa {MAX_TRA_LOI})."
    with _KHOA_DU_LIEU:
        data = _doc_json(intents_path, {"intents": []})
        it = next((x for x in data["intents"] if x["tag"] == tag), None)
        hien_tai = {m: c for m, _, c in _cac_muc(it)} if it else {}
        if muc not in hien_tai or hien_tai[muc] != cu:
            return False, "❌ Chưa lưu: câu trả lời này vừa được thay đổi ở nơi khác. Hãy chọn lại chủ đề rồi sửa lại."
        if moi == cu.strip():
            return False, "Nội dung không thay đổi, không cần lưu."
        loai, khoa = muc.split(":", 1)
        if loai == "responses":
            it["responses"][int(khoa)] = moi
        elif loai == "followups":
            it["followups"][khoa] = moi
        else:
            next(q for q in it["qa"] if q["cau"] == khoa)["tra_loi"] = moi
        _ghi_json(data, intents_path)
        # Cùng một câu trả lời có thể nằm ở nhiều mục; nhắc để bot không trả lời hai kiểu khác nhau
        con_lai = [f"{x['tag']} – {mo_ta}" for x in data["intents"] for _, mo_ta, c in _cac_muc(x) if c == cu]
    tb = "✅ Đã lưu. Bot dùng câu trả lời mới ngay, không cần train lại."
    if con_lai:
        tb += "\n\n⚠️ Câu trả lời cũ vẫn còn ở: " + "; ".join(con_lai) + ". Sửa thêm nếu cần."
    return True, tb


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
