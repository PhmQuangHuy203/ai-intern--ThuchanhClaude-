"""Dạy bot qua giao diện chat: hàng chờ câu mới -> quản trị duyệt -> thêm vào intents.json -> train lại.

Luồng:
1. Người dùng chọn đúng chủ đề cho một câu hỏi (có thể kèm câu trả lời) -> `them_cho_duyet` ghi vào
   logs/pending.json. Câu chưa được duyệt thì KHÔNG ảnh hưởng gì tới bot (tránh bị dạy sai).
2. Quản trị (tab Quản trị, có mật khẩu) gọi `duyet` -> câu được thêm vào `patterns` của intent, câu trả lời
   (nếu có) thành một cặp trong `qa` mà bot dùng ngay khi nạp lại dữ liệu; hoặc `xoa` -> bỏ khỏi hàng chờ.
3. `train_lai` chạy lại đúng quy trình của train.py (CV, chọn model, chọn ngưỡng) trong tiến trình con.
   Sau đó app nạp lại model mới.

Ngoài ra quản trị sửa được câu trả lời đang có (`responses`, `followups`, `qa`) bằng `sua_cau_tra_loi`.
Tạo intent mới, thêm / bớt từ khóa `followups` vẫn làm bằng tay trong intents.json.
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
from preprocess import normalize, normalize_no_accents

# Chỉ cho một lần train chạy tại một thời điểm
_KHOA_TRAIN = threading.Lock()
# Đọc - sửa - ghi intents.json phải trọn một lượt, để hai quản trị thao tác cùng lúc không ghi đè nhau
_KHOA_DU_LIEU = threading.Lock()
# Câu dạy bot dài quá thường là dán nhầm; giới hạn để hàng chờ gọn
MAX_DO_DAI = 200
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


def doc_cho_duyet(pending_path: Path = config.PENDING_PATH) -> list[dict]:
    """Danh sách câu đang chờ duyệt: [{"id", "thoi_gian", "cau", "tag"}, ...]."""
    return _doc_json(pending_path, [])


def them_cho_duyet(
    cau: str,
    tag: str,
    intents_path: Path = config.INTENTS_PATH,
    pending_path: Path = config.PENDING_PATH,
    tra_loi: str = "",
) -> tuple[bool, str]:
    """Thêm (câu, tag, câu trả lời nếu có) vào hàng chờ. Trả về (thành công?, thông báo cho người dùng).

    Không có câu trả lời: chỉ dạy bot nhận ra cách hỏi (câu sẽ vào `patterns`).
    Có câu trả lời: dạy thêm cặp hỏi–đáp (vào `qa`); câu bot đã biết vẫn được gửi để cập nhật câu trả lời.
    """
    cau = " ".join((cau or "").split())
    tra_loi = (tra_loi or "").strip()
    if not cau:
        return False, "Bạn chưa nhập câu hỏi."
    if len(cau) > MAX_DO_DAI:
        return False, f"Câu hỏi dài quá (tối đa {MAX_DO_DAI} ký tự)."
    if len(tra_loi) > MAX_TRA_LOI:
        return False, f"Câu trả lời dài quá (tối đa {MAX_TRA_LOI} ký tự)."
    intents = _doc_json(intents_path, {"intents": []})["intents"]
    tags = {it["tag"] for it in intents}
    if tag not in tags:
        return False, "Bạn chưa chọn chủ đề hợp lệ."
    khoa = normalize(cau)
    if not khoa:
        return False, "Câu hỏi không có chữ nào."
    if not tra_loi:
        for it in intents:
            if any(normalize(p) == khoa for p in it["patterns"]):
                return False, f"Bot đã biết câu này (chủ đề {it['tag']}). Muốn đổi câu trả lời thì nhập thêm câu trả lời."
    cho = doc_cho_duyet(pending_path)
    if any(normalize(c["cau"]) == khoa for c in cho):
        return False, "Câu này đã có trong hàng chờ duyệt."
    moi_id = max((c["id"] for c in cho), default=0) + 1
    cho.append({"id": moi_id, "thoi_gian": datetime.now().isoformat(timespec="seconds"), "cau": cau, "tag": tag,
                "tra_loi": tra_loi})
    _ghi_json(cho, pending_path)
    return True, "Cảm ơn bạn! Câu hỏi đã được gửi, quản trị viên sẽ duyệt rồi train lại bot."


def duyet(
    ids: list[int],
    intents_path: Path = config.INTENTS_PATH,
    pending_path: Path = config.PENDING_PATH,
) -> int:
    """Áp dụng các câu có id trong `ids` vào dữ liệu rồi bỏ khỏi hàng chờ.

    - Câu hỏi chưa có thì thêm vào `patterns` của intent.
    - Có câu trả lời thì ghi cặp hỏi–đáp vào `qa` của intent; câu hỏi (bỏ dấu) đã có trong `qa` của bất kỳ
      intent nào thì thay câu trả lời cũ, nên dạy lại cùng câu hỏi là cách cập nhật câu trả lời.
    Trả về số câu đã làm thay đổi dữ liệu. Câu trùng hoàn toàn hoặc thuộc intent đã bị xóa chỉ bị bỏ khỏi hàng chờ.
    """
    with _KHOA_DU_LIEU:
        return _duyet(ids, intents_path, pending_path)


def _duyet(ids: list[int], intents_path: Path, pending_path: Path) -> int:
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
        if c["tag"] not in theo_tag:
            continue
        doi = False
        khoa = normalize(c["cau"])
        if khoa not in da_co:
            theo_tag[c["tag"]]["patterns"].append(c["cau"])
            da_co.add(khoa)
            doi = True
        if c.get("tra_loi"):
            doi = _ghi_qa(data["intents"], theo_tag[c["tag"]], c["cau"], c["tra_loi"]) or doi
        so_them += doi
    if so_them:
        _ghi_json(data, intents_path)
    _ghi_json(con_lai, pending_path)
    return so_them


def _ghi_qa(intents: list[dict], dich: dict, cau: str, tra_loi: str) -> bool:
    """Ghi cặp hỏi–đáp vào `dich["qa"]`, bỏ cặp cũ cùng câu hỏi (bỏ dấu) ở mọi intent. Trả về True nếu dữ liệu đổi."""
    khoa = normalize_no_accents(cau)
    cu = [(it, q) for it in intents for q in it.get("qa", []) if normalize_no_accents(q["cau"]) == khoa]
    if len(cu) == 1 and cu[0][0] is dich and cu[0][1]["tra_loi"] == tra_loi:
        return False
    for it, q in cu:
        it["qa"].remove(q)
    dich.setdefault("qa", []).append({"cau": cau, "tra_loi": tra_loi})
    return True


def xoa(ids: list[int], pending_path: Path = config.PENDING_PATH) -> int:
    """Bỏ các câu có id trong `ids` khỏi hàng chờ (không thêm vào dữ liệu). Trả về số câu đã bỏ."""
    ids = {int(i) for i in ids}
    cho = doc_cho_duyet(pending_path)
    con_lai = [c for c in cho if c["id"] not in ids]
    _ghi_json(con_lai, pending_path)
    return len(cho) - len(con_lai)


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
