"""Công việc: quản trị giao việc cho nhân viên, theo dõi hạn; tab Tổng quan đếm việc đang làm / quá hạn.

Việc lưu ở `logs/cong_viec.json` (git-ignore): danh sách dict, `trang_thai` là dang_lam / hoan_thanh / da_huy.
"Quá hạn" không lưu mà tính lúc xem: việc còn đang làm và hạn đã qua (đến hết ngày hạn vẫn là đúng hạn).
"""
from __future__ import annotations

import threading
from datetime import date, datetime
from pathlib import Path

import cham_cong as cc
import config
from xin_nghi import _doc_id, _ghi, doc_don as doc_viec, doc_ngay

TRANG_THAI = {"dang_lam": "🔵 Đang thực hiện", "hoan_thanh": "✅ Hoàn thành", "da_huy": "Đã hủy"}
COT_VIEC = ["Mã việc", "Công việc", "Mã NV", "Người làm", "Hạn", "Trạng thái"]
MAX_TEN_VIEC = 200

_khoa = threading.Lock()


def _hom_nay() -> date:
    return datetime.now(config.GIO_VN).date()


def qua_han(v: dict, hom_nay: date) -> bool:
    return v["trang_thai"] == "dang_lam" and date.fromisoformat(v["han"]) < hom_nay


def them_viec(ten: str, ma: str, han: str, nv_path: Path = config.NHAN_VIEN_PATH,
              path: Path = config.CONG_VIEC_PATH, hom_nay: date | None = None) -> tuple[bool, str]:
    """Giao một việc mới cho nhân viên `ma`, hạn dạng 24/12/2026."""
    ten, ma, d = " ".join((ten or "").split()), cc.chuan_hoa_ma(ma), doc_ngay(han)
    if not ten:
        return False, "Hãy nhập tên công việc."
    if len(ten) > MAX_TEN_VIEC:
        return False, f"Tên công việc dài quá (tối đa {MAX_TEN_VIEC} ký tự)."
    nv = cc.doc_nhan_vien(nv_path).get(ma)
    if nv is None:
        return False, f"Không có nhân viên {ma}." if ma else "Hãy nhập mã nhân viên làm việc này."
    if d is None:
        return False, "Hạn chưa đúng dạng, hãy nhập kiểu 24/12/2026."
    with _khoa:
        ds = doc_viec(path)
        moi = {"id": max((v["id"] for v in ds), default=0) + 1, "ten_viec": ten, "ma": ma, "ten": nv["ten"],
               "han": d.isoformat(), "trang_thai": "dang_lam",
               "tao_luc": datetime.now(config.GIO_VN).isoformat(timespec="seconds")}
        _ghi(ds + [moi], path)
    tb = f"✅ Đã giao việc **#{moi['id']}** cho {nv['ten']}, hạn {d:%d/%m/%Y}."
    return True, tb + (" ⚠️ Hạn này đã qua nên việc được tính là quá hạn." if d < (hom_nay or _hom_nay()) else "")


def doi_trang_thai(id_viec, trang_thai: str, path: Path = config.CONG_VIEC_PATH) -> tuple[bool, str]:
    """Chuyển việc sang hoàn thành / hủy, hoặc mở lại (dang_lam)."""
    if trang_thai not in TRANG_THAI:
        raise ValueError(f"Trạng thái không hợp lệ: '{trang_thai}'")
    id_viec = _doc_id(id_viec)
    if id_viec is None:
        return False, "Nhập mã việc (số ở cột Mã việc)."
    with _khoa:
        ds = doc_viec(path)
        v = next((x for x in ds if x["id"] == id_viec), None)
        if v is None:
            return False, f"Không có việc #{id_viec}."
        if v["trang_thai"] == trang_thai:
            return False, f"Việc #{id_viec} đã ở trạng thái {TRANG_THAI[trang_thai]} rồi."
        v["trang_thai"] = trang_thai
        v["cap_nhat_luc"] = datetime.now(config.GIO_VN).isoformat(timespec="seconds")
        _ghi(ds, path)
    return True, f"Việc #{id_viec} chuyển sang {TRANG_THAI[trang_thai]}."


def bang_viec(chi_dang_lam: bool = True, path: Path = config.CONG_VIEC_PATH,
              hom_nay: date | None = None) -> list[list]:
    """Dòng hiển thị theo COT_VIEC, hạn gần nhất trước."""
    hom_nay = hom_nay or _hom_nay()
    return [[v["id"], v["ten_viec"], v["ma"], v["ten"], f"{date.fromisoformat(v['han']):%d/%m/%Y}",
             "⚠️ Quá hạn" if qua_han(v, hom_nay) else TRANG_THAI[v["trang_thai"]]]
            for v in sorted(doc_viec(path), key=lambda x: (x["han"], x["id"]))
            if not chi_dang_lam or v["trang_thai"] == "dang_lam"]
