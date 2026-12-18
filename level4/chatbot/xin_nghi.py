"""Xin nghỉ: nhân viên gửi đơn bằng mã NV + mã PIN, quản trị duyệt / từ chối ở tab Quản trị.

Ba loại đơn (`LOAI`):
- nghỉ phép: từ ngày – đến ngày, tính số ngày làm việc (thứ Hai – thứ Sáu). Mỗi năm `config.NGAY_PHEP_NAM`
  ngày; đơn chờ duyệt cũng được giữ chỗ, nên không gửi được quá số ngày phép còn lại.
- nghỉ không lương: từ ngày – đến ngày, không giới hạn số ngày.
- xin đến muộn: một ngày + giờ dự kiến đến (sau giờ vào ca, trước giờ tan ca).

Đơn lưu ở `logs/xin_nghi.json` (git-ignore): danh sách dict, `trang_thai` là cho_duyet / da_duyet / tu_choi / da_huy.
Không cho hai đơn còn hiệu lực (chờ duyệt / đã duyệt) của cùng một người trùng ngày nhau.
Xác thực dùng chung `cham_cong.xac_thuc`, nên sai PIN nhiều lần cũng bị khóa như ở tab Chấm công.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

import cham_cong as cc
import config

LOAI = {"nghi_phep": "Nghỉ phép", "nghi_khong_luong": "Nghỉ không lương", "den_muon": "Xin đến muộn"}
TRANG_THAI = {"cho_duyet": "⏳ Chờ duyệt", "da_duyet": "✅ Đã duyệt", "tu_choi": "❌ Từ chối", "da_huy": "Đã hủy"}
CON_HIEU_LUC = ("cho_duyet", "da_duyet")
COT_DON = ["Mã đơn", "Mã NV", "Họ tên", "Loại", "Từ ngày", "Đến ngày", "Số ngày", "Giờ đến",
           "Lý do", "Trạng thái", "Ghi chú duyệt", "Gửi lúc"]
MAX_LY_DO = 300
MAX_SO_NGAY = 30       # một đơn nghỉ dài nhất (ngày lịch)
LUI_TOI_DA = 30        # cho gửi bù đơn của ngày đã qua, tối đa bấy nhiêu ngày
_GIO = re.compile(r"^(\d{1,2})[:hH](\d{2})?$")

_khoa = threading.Lock()


# ---- Đọc / ghi ----

def doc_don(path: Path = config.XIN_NGHI_PATH) -> list[dict]:
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _ghi(ds: list[dict], path: Path) -> None:
    """Ghi file tạm rồi os.replace để file không bao giờ bị ghi dở."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tam = path.with_suffix(path.suffix + ".tmp")
    with open(tam, "w", encoding="utf-8") as f:
        json.dump(ds, f, ensure_ascii=False, indent=2)
    os.replace(tam, path)


# ---- Ngày giờ ----

def doc_ngay(s: str) -> date | None:
    """'dd/mm/yyyy', 'd/m/yyyy', 'dd-mm-yyyy' hoặc 'yyyy-mm-dd' -> date; sai dạng -> None."""
    s = (s or "").strip()
    for dang in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, dang).date()
        except ValueError:
            pass
    return None


def doc_gio(s: str):
    """'9:15', '09:15', '9h15', '9h' -> time; sai dạng -> None."""
    m = _GIO.match((s or "").strip())
    if not m:
        return None
    gio, phut = int(m.group(1)), int(m.group(2) or 0)
    if gio > 23 or phut > 59:
        return None
    return datetime(2000, 1, 1, gio, phut).time()


def so_ngay_lam(tu: date, den: date) -> int:
    """Số ngày thứ Hai – thứ Sáu trong khoảng [tu, den]."""
    return sum((tu + timedelta(days=i)).weekday() < 5 for i in range((den - tu).days + 1))


def _ngay(d: str) -> date:
    return date.fromisoformat(d)


def _trung(a: dict, tu: date, den: date) -> bool:
    return _ngay(a["tu_ngay"]) <= den and tu <= _ngay(a["den_ngay"])


def phep_da_dung(ds: list[dict], ma: str, nam: int) -> int:
    """Số ngày nghỉ phép của `ma` trong năm `nam` đang chờ duyệt hoặc đã duyệt."""
    return sum(d["so_ngay"] for d in ds if d["ma"] == ma and d["loai"] == "nghi_phep"
               and d["trang_thai"] in CON_HIEU_LUC and _ngay(d["tu_ngay"]).year == nam)


# ---- Nhân viên ----

def gui_don(ma: str, pin: str, loai: str, tu_ngay: str, den_ngay: str = "", gio_den: str = "",
            ly_do: str = "", nv_path: Path = config.NHAN_VIEN_PATH, path: Path = config.XIN_NGHI_PATH,
            hom_nay: date | None = None) -> tuple[dict | None, bool, str]:
    """Gửi một đơn. Trả về (nhân viên đã xác thực hoặc None, thành công, thông báo)."""
    nv, loi = cc.xac_thuc(ma, pin, nv_path)
    if nv is None:
        return None, False, loi
    hom_nay = hom_nay or datetime.now(config.GIO_VN).date()
    ly_do = " ".join((ly_do or "").split())
    if loai not in LOAI:
        return nv, False, "Hãy chọn loại đơn."
    tu = doc_ngay(tu_ngay)
    if tu is None:
        return nv, False, "Ngày chưa đúng dạng, hãy nhập kiểu 24/12/2026."
    if loai == "den_muon":
        den = tu
        gio = doc_gio(gio_den)
        if gio is None:
            return nv, False, "Giờ đến dự kiến chưa đúng dạng, hãy nhập kiểu 9:30."
        if not config.GIO_VAO_CA < gio < config.GIO_TAN_CA:
            return nv, False, (f"Giờ đến dự kiến phải sau {config.GIO_VAO_CA:%H:%M} và trước "
                               f"{config.GIO_TAN_CA:%H:%M}. Nghỉ cả ngày thì chọn Nghỉ phép hoặc Nghỉ không lương.")
    else:
        den = doc_ngay(den_ngay) if (den_ngay or "").strip() else tu
        if den is None:
            return nv, False, "\"Đến ngày\" chưa đúng dạng, hãy nhập kiểu 24/12/2026 (để trống nếu nghỉ 1 ngày)."
        if den < tu:
            return nv, False, "\"Đến ngày\" phải từ \"Từ ngày\" trở đi."
        if (den - tu).days + 1 > MAX_SO_NGAY:
            return nv, False, f"Một đơn nghỉ tối đa {MAX_SO_NGAY} ngày, hãy tách thành nhiều đơn."
        gio = None
    if tu < hom_nay - timedelta(days=LUI_TOI_DA):
        return nv, False, f"Chỉ gửi bù được đơn trong vòng {LUI_TOI_DA} ngày đã qua."
    so_ngay = so_ngay_lam(tu, den)
    if so_ngay == 0:
        return nv, False, "Khoảng ngày bạn chọn rơi vào cuối tuần, không cần xin nghỉ."
    if not ly_do:
        return nv, False, "Hãy ghi lý do."
    if len(ly_do) > MAX_LY_DO:
        return nv, False, f"Lý do dài quá (tối đa {MAX_LY_DO} ký tự)."
    if loai == "nghi_phep" and tu.year != den.year:
        return nv, False, "Đơn nghỉ phép qua năm mới thì tách thành hai đơn (phép tính theo từng năm)."

    with _khoa:
        ds = doc_don(path)
        for d in ds:
            if d["ma"] == nv["ma"] and d["trang_thai"] in CON_HIEU_LUC and _trung(d, tu, den):
                return nv, False, (f"Bạn đã có đơn #{d['id']} ({LOAI[d['loai']]}, "
                                   f"{TRANG_THAI[d['trang_thai']].lower()}) trùng ngày. Hủy đơn đó trước nếu muốn đổi.")
        if loai == "nghi_phep":
            con = config.NGAY_PHEP_NAM - phep_da_dung(ds, nv["ma"], tu.year)
            if so_ngay > con:
                return nv, False, (f"Năm {tu.year} bạn còn {max(con, 0)} ngày phép (đã tính cả đơn đang chờ duyệt), "
                                   f"đơn này cần {so_ngay} ngày. Phần thiếu có thể xin Nghỉ không lương.")
        don = {
            "id": max((d["id"] for d in ds), default=0) + 1,
            "ma": nv["ma"], "ten": nv["ten"], "loai": loai,
            "tu_ngay": tu.isoformat(), "den_ngay": den.isoformat(), "so_ngay": so_ngay,
            "gio_den": f"{gio:%H:%M}" if gio else "", "ly_do": ly_do,
            "trang_thai": "cho_duyet", "ghi_chu": "",
            "gui_luc": datetime.now(config.GIO_VN).isoformat(timespec="seconds"),
        }
        ds.append(don)
        _ghi(ds, path)

    tb = f"✅ Đã gửi đơn **#{don['id']}** – {LOAI[loai]} " + _mo_ta_ngay(don) + ". Đơn đang chờ quản trị duyệt."
    if loai == "nghi_phep":
        tb += f" Năm {tu.year} bạn còn {con - so_ngay} ngày phép."
        if so_ngay_lam(hom_nay, tu) - 1 < config.BAO_TRUOC_NGAY and tu >= hom_nay:
            tb += (f"\n\n⚠️ Quy định là báo trước ít nhất {config.BAO_TRUOC_NGAY} ngày làm việc; "
                   "đơn gửi muộn có thể bị từ chối.")
    return nv, True, tb


def _mo_ta_ngay(d: dict) -> str:
    tu, den = _ngay(d["tu_ngay"]), _ngay(d["den_ngay"])
    if d["loai"] == "den_muon":
        return f"ngày {tu:%d/%m/%Y}, dự kiến đến lúc {d['gio_den']}"
    if tu == den:
        return f"ngày {tu:%d/%m/%Y}"
    return f"từ {tu:%d/%m/%Y} đến {den:%d/%m/%Y} ({d['so_ngay']} ngày làm việc)"


def don_cua_toi(ma: str, pin: str, nv_path: Path = config.NHAN_VIEN_PATH, path: Path = config.XIN_NGHI_PATH,
                hom_nay: date | None = None) -> tuple[dict | None, str, list[list]]:
    """Các đơn của chính nhân viên (mới nhất trước) + số ngày phép còn lại năm nay."""
    nv, loi = cc.xac_thuc(ma, pin, nv_path)
    if nv is None:
        return None, loi, []
    nam = (hom_nay or datetime.now(config.GIO_VN).date()).year
    ds = doc_don(path)
    cua_toi = [d for d in ds if d["ma"] == nv["ma"]]
    con = config.NGAY_PHEP_NAM - phep_da_dung(ds, nv["ma"], nam)
    tb = f"**{nv['ten']}** – năm {nam} còn **{con}/{config.NGAY_PHEP_NAM}** ngày phép (đã trừ cả đơn đang chờ duyệt)."
    if not cua_toi:
        tb += " Bạn chưa gửi đơn nào."
    return nv, tb, bang_don(cua_toi)


def huy_don(ma: str, pin: str, id_don, nv_path: Path = config.NHAN_VIEN_PATH,
            path: Path = config.XIN_NGHI_PATH) -> tuple[dict | None, bool, str]:
    """Nhân viên tự hủy đơn của mình khi đơn còn chờ duyệt."""
    nv, loi = cc.xac_thuc(ma, pin, nv_path)
    if nv is None:
        return None, False, loi
    id_don = _doc_id(id_don)
    with _khoa:
        ds = doc_don(path)
        d = next((x for x in ds if x["id"] == id_don and x["ma"] == nv["ma"]), None)
        if d is None:
            return nv, False, "Không tìm thấy đơn này trong các đơn của bạn."
        if d["trang_thai"] != "cho_duyet":
            return nv, False, f"Đơn #{id_don} đang ở trạng thái {TRANG_THAI[d['trang_thai']]}, không hủy được nữa."
        d["trang_thai"] = "da_huy"
        _ghi(ds, path)
    return nv, True, f"Đã hủy đơn #{id_don}."


# ---- Quản trị ----

def bang_don(ds: list[dict]) -> list[list]:
    """Dòng hiển thị theo COT_DON, đơn mới nhất trước."""
    return [[d["id"], d["ma"], d["ten"], LOAI[d["loai"]], f"{_ngay(d['tu_ngay']):%d/%m/%Y}",
             f"{_ngay(d['den_ngay']):%d/%m/%Y}", d["so_ngay"], d["gio_den"], d["ly_do"],
             TRANG_THAI[d["trang_thai"]], d["ghi_chu"], d["gui_luc"][:16].replace("T", " ")]
            for d in sorted(ds, key=lambda x: x["id"], reverse=True)]


def ds_quan_tri(chi_cho_duyet: bool = True, path: Path = config.XIN_NGHI_PATH) -> list[list]:
    ds = doc_don(path)
    return bang_don([d for d in ds if d["trang_thai"] == "cho_duyet"] if chi_cho_duyet else ds)


def _doc_id(id_don) -> int | None:
    try:
        return int(str(id_don).strip().lstrip("#"))
    except (TypeError, ValueError):
        return None


def xu_ly_don(id_don, chap_nhan: bool, ghi_chu: str = "", path: Path = config.XIN_NGHI_PATH) -> tuple[bool, str]:
    """Duyệt (chap_nhan=True) hoặc từ chối một đơn đang chờ duyệt."""
    id_don = _doc_id(id_don)
    if id_don is None:
        return False, "Nhập mã đơn (số ở cột Mã đơn)."
    ghi_chu = " ".join((ghi_chu or "").split())[:MAX_LY_DO]
    with _khoa:
        ds = doc_don(path)
        d = next((x for x in ds if x["id"] == id_don), None)
        if d is None:
            return False, f"Không có đơn #{id_don}."
        if d["trang_thai"] != "cho_duyet":
            return False, f"Đơn #{id_don} đã ở trạng thái {TRANG_THAI[d['trang_thai']]}, không xử lý lại."
        d["trang_thai"] = "da_duyet" if chap_nhan else "tu_choi"
        d["ghi_chu"] = ghi_chu
        d["xu_ly_luc"] = datetime.now(config.GIO_VN).isoformat(timespec="seconds")
        _ghi(ds, path)
    return True, f"{TRANG_THAI[d['trang_thai']]} đơn #{id_don} của {d['ten']}: {LOAI[d['loai']]} {_mo_ta_ngay(d)}."
