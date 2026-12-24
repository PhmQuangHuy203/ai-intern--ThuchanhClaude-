"""Mượn phòng họp: nhân viên đặt phòng bằng mã NV + mã PIN, còn trống thì có phòng ngay (không cần duyệt).

- Danh sách phòng ở `data/phong_hop.json` (mã, tên, sức chứa, thiết bị).
- Lượt đặt ở `logs/dat_phong.json` (git-ignore), `trang_thai` là da_dat / da_huy.
- Hai lượt đặt cùng phòng không được chồng giờ (liền kề thì được); một người không giữ hai phòng cùng lúc.
- Không chọn phòng thì app lấy phòng nhỏ nhất đủ chỗ, để dành phòng lớn cho nhóm đông.
- Lịch chung (tab Phòng họp, Chat) chỉ hiện giờ bận; tên người đặt và nội dung chỉ quản trị và chính người đó xem được.
"""
from __future__ import annotations

import json
import threading
from datetime import date, datetime, time, timedelta
from pathlib import Path

import cham_cong as cc
import config
from xin_nghi import _doc_id, _ghi, doc_don as doc_dat, doc_gio, doc_ngay

TRANG_THAI = {"da_dat": "✅ Đã đặt", "da_huy": "Đã hủy"}
COT_LICH = ["Phòng", "Sức chứa", "Thiết bị", "Đã có người đặt", "Còn trống"]
COT_DAT = ["Mã đặt", "Phòng", "Ngày", "Giờ", "Số người", "Nội dung", "Mã NV", "Họ tên", "Trạng thái", "Lý do hủy"]
MAX_NOI_DUNG = 200
TRE_PHUT = 15  # vẫn đặt được cuộc họp vừa bắt đầu trong bấy nhiêu phút

_khoa = threading.Lock()


# ---- Đọc dữ liệu ----

def ds_phong(phong_path: Path = config.PHONG_HOP_PATH) -> list[dict]:
    """Các phòng, từ nhỏ đến lớn."""
    with open(phong_path, encoding="utf-8") as f:
        return sorted(json.load(f), key=lambda p: p["suc_chua"])


def ten_phong(ma: str, phong_path: Path = config.PHONG_HOP_PATH) -> str:
    return next((p["ten"] for p in ds_phong(phong_path) if p["ma"] == ma), ma)


def nhan_phong(p: dict) -> str:
    return f"{p['ten']} ({p['suc_chua']} người{', ' + p['thiet_bi'] if p['thiet_bi'] else ''})"


def _gio(t: time) -> str:
    return f"{t:%H:%M}"


def _phut(t: time | str) -> int:
    t = time.fromisoformat(t) if isinstance(t, str) else t
    return t.hour * 60 + t.minute


def bay_gio_vn() -> datetime:
    """Giờ Việt Nam, bỏ thông tin múi giờ để so với ngày giờ người dùng nhập."""
    return datetime.now(config.GIO_VN).replace(tzinfo=None)


def _chong(d: dict, ngay: date, bd: time, kt: time) -> bool:
    """So chuỗi được vì ngày là YYYY-MM-DD và giờ là HH:MM."""
    return (d["trang_thai"] == "da_dat" and d["ngay"] == ngay.isoformat()
            and d["gio_bd"] < _gio(kt) and _gio(bd) < d["gio_kt"])


def kiem_gio(ngay: date, bd: time, kt: time, bay_gio: datetime | None = None) -> str:
    """Lý do không đặt được khung giờ này; '' nếu hợp lệ."""
    bay_gio = bay_gio or bay_gio_vn()
    mo, dong = config.GIO_PHONG_HOP
    ngan, dai = config.HOP_PHUT
    loi = kiem_ngay(ngay, bay_gio)
    if loi:
        return loi
    if kt <= bd:
        return "Giờ kết thúc phải sau giờ bắt đầu."
    if bd < mo or kt > dong:
        return f"Phòng họp chỉ đặt được trong khung {_gio(mo)}–{_gio(dong)}."
    if not ngan <= _phut(kt) - _phut(bd) <= dai:
        return f"Mỗi lượt đặt từ {ngan} phút đến {dai // 60} tiếng."
    if datetime.combine(ngay, bd) < bay_gio - timedelta(minutes=TRE_PHUT):
        return f"{_gio(bd)} hôm nay đã qua rồi."
    return ""


def kiem_ngay(ngay: date, bay_gio: datetime | None = None) -> str:
    hom_nay = (bay_gio or bay_gio_vn()).date()
    if ngay < hom_nay:
        return f"Ngày {ngay:%d/%m/%Y} đã qua rồi."
    if ngay > hom_nay + timedelta(days=config.DAT_PHONG_TRUOC_NGAY):
        return f"Chỉ đặt trước được tối đa {config.DAT_PHONG_TRUOC_NGAY} ngày."
    return ""


def phong_trong(ngay: date, bd: time, kt: time, so_nguoi: int = 1, path: Path = config.DAT_PHONG_PATH,
                phong_path: Path = config.PHONG_HOP_PATH) -> list[dict]:
    """Các phòng đủ chỗ và còn trống suốt [bd, kt), nhỏ nhất trước."""
    ban = {d["phong"] for d in doc_dat(path) if _chong(d, ngay, bd, kt)}
    return [p for p in ds_phong(phong_path) if p["suc_chua"] >= so_nguoi and p["ma"] not in ban]


def lich_phong(ngay: date, path: Path = config.DAT_PHONG_PATH,
               phong_path: Path = config.PHONG_HOP_PATH) -> list[tuple[dict, list[str], list[str]]]:
    """Với mỗi phòng: (phòng, các khoảng đã đặt, các khoảng còn trống) trong ngày."""
    mo, dong = (_gio(t) for t in config.GIO_PHONG_HOP)
    ds = doc_dat(path)
    kq = []
    for p in ds_phong(phong_path):
        ban = sorted((d["gio_bd"], d["gio_kt"]) for d in ds if d["phong"] == p["ma"]
                     and d["ngay"] == ngay.isoformat() and d["trang_thai"] == "da_dat")
        trong, tu = [], mo
        for bd, kt in ban:
            if tu < bd:
                trong.append(f"{tu}–{bd}")
            tu = max(tu, kt)
        if tu < dong:
            trong.append(f"{tu}–{dong}")
        kq.append((p, [f"{a}–{b}" for a, b in ban], trong))
    return kq


def bang_lich(ngay: date, path: Path = config.DAT_PHONG_PATH,
              phong_path: Path = config.PHONG_HOP_PATH) -> list[list]:
    """Dòng hiển thị theo COT_LICH."""
    return [[p["ten"], p["suc_chua"], p["thiet_bi"] or "–", ", ".join(ban) or "–", ", ".join(trong) or "Kín cả ngày"]
            for p, ban, trong in lich_phong(ngay, path, phong_path)]


def bang_dat(ds: list[dict], phong_path: Path = config.PHONG_HOP_PATH) -> list[list]:
    """Dòng hiển thị theo COT_DAT, lượt sớm nhất trước."""
    ten = {p["ma"]: p["ten"] for p in ds_phong(phong_path)}
    return [[d["id"], ten.get(d["phong"], d["phong"]), f"{date.fromisoformat(d['ngay']):%d/%m/%Y}",
             f"{d['gio_bd']}–{d['gio_kt']}", d["so_nguoi"], d["noi_dung"], d["ma"], d["ten"],
             TRANG_THAI[d["trang_thai"]], d["ly_do_huy"]]
            for d in sorted(ds, key=lambda x: (x["ngay"], x["gio_bd"], x["id"]))]


def _da_xong(d: dict, bay_gio: datetime) -> bool:
    return datetime.fromisoformat(f"{d['ngay']}T{d['gio_kt']}") <= bay_gio


# ---- Nhân viên ----

def dat_phong(ma: str, pin: str, phong: str | None, ngay: str, gio_bd: str, gio_kt: str, so_nguoi, noi_dung: str,
              nv_path: Path = config.NHAN_VIEN_PATH, path: Path = config.DAT_PHONG_PATH,
              phong_path: Path = config.PHONG_HOP_PATH,
              bay_gio: datetime | None = None) -> tuple[dict | None, bool, str]:
    """Đặt một phòng; `phong` trống thì tự chọn. Trả về (nhân viên đã xác thực hoặc None, thành công, thông báo)."""
    nv, loi = cc.xac_thuc(ma, pin, nv_path)
    if nv is None:
        return None, False, loi
    bay_gio = bay_gio or bay_gio_vn()
    d, bd, kt = doc_ngay(ngay), doc_gio(gio_bd), doc_gio(gio_kt)
    if d is None:
        return nv, False, "Ngày chưa đúng dạng, hãy nhập kiểu 24/12/2026."
    if bd is None or kt is None:
        return nv, False, "Giờ chưa đúng dạng, hãy nhập kiểu 14:00."
    loi = kiem_gio(d, bd, kt, bay_gio)
    if loi:
        return nv, False, loi
    try:
        so = int(so_nguoi)
    except (TypeError, ValueError, OverflowError):
        so = 0
    if so < 1:
        return nv, False, "Hãy nhập số người họp."
    noi_dung = " ".join((noi_dung or "").split())[:MAX_NOI_DUNG]
    if not noi_dung:
        return nv, False, "Hãy ghi nội dung cuộc họp."
    ds_p = ds_phong(phong_path)
    lon_nhat = ds_p[-1]
    if so > lon_nhat["suc_chua"]:
        return nv, False, f"Phòng lớn nhất ({lon_nhat['ten']}) chứa {lon_nhat['suc_chua']} người."
    chon = next((p for p in ds_p if p["ma"] == phong), None)
    if phong and chon is None:
        return nv, False, "Không có phòng này, hãy chọn lại trong danh sách."
    if chon and so > chon["suc_chua"]:
        return nv, False, f"{chon['ten']} chỉ chứa {chon['suc_chua']} người, hãy chọn phòng lớn hơn."
    # Kiểm tra trống và ghi trong cùng một khóa: hai người bấm cùng lúc thì chỉ một người được phòng
    with _khoa:
        ds = doc_dat(path)
        cua_minh = next((x for x in ds if x["ma"] == nv["ma"] and _chong(x, d, bd, kt)), None)
        if cua_minh:
            return nv, False, (f"Bạn đang giữ {ten_phong(cua_minh['phong'], phong_path)} lúc {cua_minh['gio_bd']}–"
                               f"{cua_minh['gio_kt']} hôm đó (mã đặt #{cua_minh['id']}). Muốn đổi thì hủy lượt này trước.")
        trong = phong_trong(d, bd, kt, so, path, phong_path)
        if chon is None:
            chon = trong[0] if trong else None
        if chon not in trong:
            ly_do = f"{chon['ten']} đã có người đặt" if chon else "Không còn phòng nào đủ chỗ"
            goi_y = f" Còn trống: {', '.join(nhan_phong(p) for p in trong)}." if trong else " Bạn thử khung giờ khác nhé."
            return nv, False, f"{ly_do} trong khung {_gio(bd)}–{_gio(kt)} ngày {d:%d/%m/%Y}.{goi_y}"
        moi = {"id": max((x["id"] for x in ds), default=0) + 1, "phong": chon["ma"], "ma": nv["ma"], "ten": nv["ten"],
               "ngay": d.isoformat(), "gio_bd": _gio(bd), "gio_kt": _gio(kt), "so_nguoi": so, "noi_dung": noi_dung,
               "trang_thai": "da_dat", "ly_do_huy": "", "dat_luc": bay_gio.isoformat(timespec="seconds")}
        _ghi(ds + [moi], path)
    return nv, True, (f"✅ Đã đặt **{chon['ten']}** {_gio(bd)}–{_gio(kt)}, {config.THU[d.weekday()]} {d:%d/%m/%Y} "
                      f"cho {so} người. Mã đặt: **#{moi['id']}** (dùng để hủy).")


def dat_cua_toi(ma: str, pin: str, nv_path: Path = config.NHAN_VIEN_PATH, path: Path = config.DAT_PHONG_PATH,
                bay_gio: datetime | None = None) -> tuple[dict | None, str, list[dict]]:
    """Các lượt đặt chưa kết thúc của chính nhân viên."""
    nv, loi = cc.xac_thuc(ma, pin, nv_path)
    if nv is None:
        return None, loi, []
    ds = sap_toi(path, bay_gio, nv["ma"])
    return nv, (f"{nv['ten']}: {len(ds)} lượt đặt sắp tới." if ds else "Bạn không có lượt đặt phòng nào sắp tới."), ds


def sap_toi(path: Path = config.DAT_PHONG_PATH, bay_gio: datetime | None = None, ma: str | None = None) -> list[dict]:
    """Lượt đặt còn hiệu lực và chưa kết thúc (của một người, hoặc tất cả)."""
    bay_gio = bay_gio or bay_gio_vn()
    return [d for d in doc_dat(path) if d["trang_thai"] == "da_dat" and not _da_xong(d, bay_gio)
            and ma in (None, d["ma"])]


def _huy(id_dat, ma: str | None, ly_do: str, path: Path, phong_path: Path, bay_gio: datetime | None) -> tuple[bool, str]:
    """Hủy một lượt đặt; `ma` khác None thì chỉ hủy được lượt của người đó."""
    id_dat = _doc_id(id_dat)
    with _khoa:
        ds = doc_dat(path)
        d = next((x for x in ds if x["id"] == id_dat and ma in (None, x["ma"])), None)
        if d is None:
            return False, "Không tìm thấy mã đặt này" + (" trong các lượt đặt của bạn." if ma else ".")
        if d["trang_thai"] == "da_huy":
            return False, f"Lượt đặt #{id_dat} đã hủy từ trước."
        if _da_xong(d, bay_gio or bay_gio_vn()):
            return False, f"Lượt đặt #{id_dat} đã kết thúc, không hủy nữa."
        d["trang_thai"], d["ly_do_huy"] = "da_huy", ly_do
        _ghi(ds, path)
    return True, (f"Đã hủy lượt đặt #{id_dat}: {ten_phong(d['phong'], phong_path)} {d['gio_bd']}–{d['gio_kt']} "
                  f"ngày {date.fromisoformat(d['ngay']):%d/%m/%Y}. Phòng đã trống lại.")


def huy_dat(ma: str, pin: str, id_dat, nv_path: Path = config.NHAN_VIEN_PATH, path: Path = config.DAT_PHONG_PATH,
            phong_path: Path = config.PHONG_HOP_PATH, bay_gio: datetime | None = None) -> tuple[dict | None, bool, str]:
    nv, loi = cc.xac_thuc(ma, pin, nv_path)
    if nv is None:
        return None, False, loi
    return nv, *_huy(id_dat, nv["ma"], "", path, phong_path, bay_gio)


# ---- Quản trị ----

def huy_quan_tri(id_dat, ly_do: str, path: Path = config.DAT_PHONG_PATH, phong_path: Path = config.PHONG_HOP_PATH,
                 bay_gio: datetime | None = None) -> tuple[bool, str]:
    """Quản trị hủy lượt đặt của bất kỳ ai, bắt buộc ghi lý do."""
    ly_do = " ".join((ly_do or "").split())[:MAX_NOI_DUNG]
    if not ly_do:
        return False, "Hãy ghi lý do hủy."
    return _huy(id_dat, None, ly_do, path, phong_path, bay_gio)
