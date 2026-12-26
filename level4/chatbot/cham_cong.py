"""Chấm công: nhân viên vào ca / tan ca bằng mã NV + mã PIN; quản trị xem bảng công và xuất Excel.

- Danh sách nhân viên: `data/nhan_vien.json` (git-ignore), dạng {mã: {"ten", "pin", "phong_ban"}}. PIN lưu dạng băm
  PBKDF2-SHA256 có salt, không lưu PIN gốc. Quản trị thêm / sửa / xóa nhân viên ở tab Quản trị.
- Lượt chấm: `logs/cham_cong.csv` (ma, ten, loai = vao/ra, thoi_gian ISO giờ Việt Nam), chỉ ghi thêm.
- Bảng công tính theo giờ chuẩn trong config (8:30–17:30, nghỉ trưa 12:00–13:00): giờ vào là lượt vào
  đầu tiên trong ngày, giờ ra là lượt tan ca cuối cùng; số giờ làm đã trừ phần trùng giờ nghỉ trưa.
- Đơn đã duyệt ở tab Xin nghỉ (xin_nghi.py) được đưa vào bảng công: xin đến muộn thì đi muộn tính từ giờ đã xin,
  ngày nghỉ phép / nghỉ không lương có dòng ghi chú riêng và được đếm ở bảng tổng hợp.
- Nhập sai PIN `SAI_TOI_DA` lần liên tiếp thì mã đó bị khóa `KHOA_GIAY` giây (chống đoán PIN).
Không hỗ trợ ca qua đêm (vào và ra phải cùng một ngày).
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import config

COT_LOG = ["ma", "ten", "loai", "thoi_gian"]
COT_BANG = ["Ngày", "Mã NV", "Họ tên", "Giờ vào", "Giờ ra", "Số giờ làm",
            "Đi muộn (phút)", "Về sớm (phút)", "Ghi chú"]
COT_TONG_HOP = ["Mã NV", "Họ tên", "Số ngày công", "Tổng giờ làm",
                "Số lần đi muộn", "Số lần về sớm", "Số ngày chưa tan ca",
                "Ngày nghỉ phép", "Ngày nghỉ không lương"]
# Ghi chú trong bảng công cho ngày có đơn nghỉ đã duyệt (xin_nghi.py); tong_hop đếm theo các ghi chú này
GHI_CHU_NGHI = {"nghi_phep": "Nghỉ phép (đã duyệt)", "nghi_khong_luong": "Nghỉ không lương (đã duyệt)"}
COT_NHAN_VIEN = ["Mã NV", "Họ tên", "Phòng ban"]
MA_HOP_LE = re.compile(r"^[A-Z0-9_-]{2,20}$")
PIN_HOP_LE = re.compile(r"^\d{4,6}$")
THANG_HOP_LE = re.compile(r"^\d{4}-\d{2}$")
SAI_TOI_DA = 5
KHOA_GIAY = 300
_VONG_BAM = 100_000

_khoa_ghi = threading.Lock()  # một lượt ghi file tại một thời điểm (app phục vụ nhiều phiên cùng lúc)
_sai_pin: dict[str, list[float]] = {}  # mã -> các lần nhập sai PIN gần đây (time.monotonic)


# ---- PIN ----

def bam_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, _VONG_BAM)
    return f"pbkdf2${salt.hex()}${h.hex()}"


def kiem_pin(pin: str, da_bam: str) -> bool:
    try:
        _, salt, h = da_bam.split("$")
    except ValueError:
        return False
    thu = hashlib.pbkdf2_hmac("sha256", (pin or "").encode(), bytes.fromhex(salt), _VONG_BAM)
    return hmac.compare_digest(thu.hex(), h)


# ---- Nhân viên ----

def chuan_hoa_ma(ma: str) -> str:
    return (ma or "").strip().upper()


def doc_nhan_vien(path: Path = config.NHAN_VIEN_PATH) -> dict[str, dict]:
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _ghi_json(path: Path, data) -> None:
    """Ghi file tạm rồi os.replace để file không bao giờ bị ghi dở."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tam = path.with_suffix(path.suffix + ".tmp")
    with open(tam, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tam, path)


def bang_nhan_vien(path: Path = config.NHAN_VIEN_PATH) -> list[list[str]]:
    """[[mã, tên, phòng ban], ...] để hiển thị (không có PIN)."""
    return [[ma, nv["ten"], nv.get("phong_ban", "")] for ma, nv in sorted(doc_nhan_vien(path).items())]


def luu_nhan_vien(ma: str, ten: str, pin: str, path: Path = config.NHAN_VIEN_PATH,
                  phong_ban: str = "") -> tuple[bool, str]:
    """Thêm nhân viên mới (bắt buộc có PIN) hoặc sửa nhân viên cũ (PIN, phòng ban để trống thì giữ như cũ)."""
    phong_ban = " ".join((phong_ban or "").split())
    ma, ten, pin = chuan_hoa_ma(ma), (ten or "").strip(), (pin or "").strip()
    if not MA_HOP_LE.match(ma):
        return False, "❌ Chưa lưu: mã NV chỉ gồm chữ, số, '-' hoặc '_', dài 2–20 ký tự."
    if not ten:
        return False, "❌ Chưa lưu: chưa nhập họ tên."
    if pin and not PIN_HOP_LE.match(pin):
        return False, f"❌ Chưa lưu: mã PIN phải gồm 4–6 chữ số (bạn đã nhập {len(pin)} ký tự{'' if pin.isdigit() else ', có ký tự không phải số'})."
    with _khoa_ghi:
        ds = doc_nhan_vien(path)
        cu = ds.get(ma)
        if cu is None and not pin:
            return False, "❌ Chưa lưu: nhân viên mới cần có mã PIN."
        # Gõ khác hoa / thường thì dùng lại tên phòng đã có, để không đếm thành hai phòng ban
        phong_ban = next((nv["phong_ban"] for nv in ds.values()
                          if nv.get("phong_ban", "").casefold() == phong_ban.casefold() != ""), phong_ban)
        ds[ma] = {"ten": ten, "pin": bam_pin(pin) if pin else cu["pin"],
                  "phong_ban": phong_ban or (cu or {}).get("phong_ban", "")}
        _ghi_json(path, ds)
    _sai_pin.pop(ma, None)
    return True, f"✅ Đã {'cập nhật' if cu else 'thêm'} nhân viên {ma} – {ten}."


def xoa_nhan_vien(ma: str, path: Path = config.NHAN_VIEN_PATH) -> tuple[bool, str]:
    """Xóa khỏi danh sách (không chấm công được nữa); các lượt chấm cũ vẫn giữ trong log."""
    ma = chuan_hoa_ma(ma)
    with _khoa_ghi:
        ds = doc_nhan_vien(path)
        if ma not in ds:
            return False, f"Không có nhân viên {ma}."
        ten = ds.pop(ma)["ten"]
        _ghi_json(path, ds)
    return True, f"Đã xóa nhân viên {ma} – {ten}. Lịch sử chấm công cũ vẫn được giữ."


def xac_thuc(ma: str, pin: str, path: Path = config.NHAN_VIEN_PATH,
             bay_gio=time.monotonic) -> tuple[dict | None, str]:
    """(nhân viên, "") nếu đúng mã + PIN; (None, lý do) nếu sai hoặc đang bị khóa."""
    ma = chuan_hoa_ma(ma)
    if not ma or not pin:
        return None, "Nhập mã nhân viên và mã PIN."
    t = bay_gio()
    gan_day = [x for x in _sai_pin.get(ma, []) if t - x < KHOA_GIAY]
    if len(gan_day) >= SAI_TOI_DA:
        con = int(KHOA_GIAY - (t - gan_day[0])) // 60 + 1
        return None, f"Mã {ma} đang tạm khóa do nhập sai PIN nhiều lần. Thử lại sau khoảng {con} phút."
    nv = doc_nhan_vien(path).get(ma)
    if nv is None or not kiem_pin(pin, nv["pin"]):
        _sai_pin[ma] = gan_day + [t]
        # Cùng một thông báo cho "sai mã" và "sai PIN" để không lộ mã nào tồn tại
        return None, "Sai mã nhân viên hoặc mã PIN."
    _sai_pin.pop(ma, None)
    return {"ma": ma, "ten": nv["ten"]}, ""


# ---- Lượt chấm công ----

def doc_luot(log_path: Path = config.CHAM_CONG_LOG) -> list[dict]:
    log_path = Path(log_path)
    if not log_path.exists():
        return []
    with open(log_path, encoding="utf-8", newline="") as f:
        return [{**r, "luc": datetime.fromisoformat(r["thoi_gian"])} for r in csv.DictReader(f)]


def _ghi_luot(log_path: Path, nv: dict, loai: str, luc: datetime) -> None:
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    moi = not log_path.exists() or log_path.stat().st_size == 0
    with open(log_path, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if moi:
            w.writerow(COT_LOG)
        w.writerow([nv["ma"], nv["ten"], loai, luc.isoformat(timespec="seconds")])


def _phut(t) -> int:
    return t.hour * 60 + t.minute


def _gio_phut(phut: float) -> str:
    phut = int(round(phut))
    return f"{phut // 60} giờ {phut % 60:02d} phút"


def _so_phut_lam(vao: datetime, ra: datetime) -> float:
    """Số phút từ vào đến ra, trừ phần trùng với giờ nghỉ trưa."""
    tong = (ra - vao).total_seconds() / 60
    bd = vao.replace(hour=config.NGHI_TRUA[0].hour, minute=config.NGHI_TRUA[0].minute, second=0, microsecond=0)
    kt = vao.replace(hour=config.NGHI_TRUA[1].hour, minute=config.NGHI_TRUA[1].minute, second=0, microsecond=0)
    trung = (min(ra, kt) - max(vao, bd)).total_seconds() / 60
    return max(0.0, tong - max(0.0, trung))


def cham_nhan_dien(ma: str, pin: str, loai: str, nv_path: Path = config.NHAN_VIEN_PATH,
                   log_path: Path = config.CHAM_CONG_LOG,
                   luc: datetime | None = None) -> tuple[dict | None, bool, str]:
    """Ghi một lượt vào ca (loai="vao") hoặc tan ca (loai="ra"). Trả về (nhân viên, thành công, thông báo).

    Nhân viên đã xác thực (None nếu sai mã/PIN) để app nhớ người dùng trong phiên.

    Đúng PIN nhưng bị từ chối (vào ca lần hai, tan ca khi chưa vào) vẫn trả về nhân viên.
    """
    if loai not in ("vao", "ra"):
        raise ValueError(f"loai phải là 'vao' hoặc 'ra', nhận '{loai}'")
    nv, loi = xac_thuc(ma, pin, nv_path)
    if nv is None:
        return None, False, loi
    ok, tb = _cham_da_xac_thuc(nv, loai, log_path, luc)
    return nv, ok, tb


def _cham_da_xac_thuc(nv: dict, loai: str, log_path: Path, luc: datetime | None) -> tuple[bool, str]:
    luc = luc or datetime.now(config.GIO_VN)
    ngay = f"{config.THU[luc.weekday()]} {luc:%d/%m/%Y}"
    with _khoa_ghi:
        hom_nay = [r for r in doc_luot(log_path) if r["ma"] == nv["ma"] and r["luc"].date() == luc.date()]
        vao = [r["luc"] for r in hom_nay if r["loai"] == "vao"]
        ra = [r["luc"] for r in hom_nay if r["loai"] == "ra"]
        if loai == "vao":
            if vao:
                return False, f"{nv['ten']} đã vào ca hôm nay lúc **{min(vao):%H:%M}**."
            _ghi_luot(log_path, nv, "vao", luc)
            tb = f"Chào **{nv['ten']}**! Đã ghi giờ vào ca **{luc:%H:%M}** ({ngay})."
            muon = _phut(luc) - _phut(config.GIO_VAO_CA)
            return True, tb + (f" Bạn đi muộn {muon} phút." if muon > 0 else " Chúc bạn một ngày làm việc hiệu quả!")
        if not vao:
            return False, f"{nv['ten']} chưa vào ca hôm nay, bấm **Vào ca** trước."
        _ghi_luot(log_path, nv, "ra", luc)
    tb = f"Tạm biệt **{nv['ten']}**! Đã ghi giờ tan ca **{luc:%H:%M}** ({ngay})."
    if ra:
        tb += f" (Cập nhật, lần trước {max(ra):%H:%M}.)"
    tb += f" Hôm nay bạn làm {_gio_phut(_so_phut_lam(min(vao), luc))}."
    som = _phut(config.GIO_TAN_CA) - _phut(luc)
    return True, tb + (f" Về sớm {som} phút." if som > 0 else "")


# ---- Bảng công ----

def thang_nay() -> str:
    return f"{datetime.now(config.GIO_VN):%Y-%m}"


def don_da_duyet(path: Path = config.XIN_NGHI_PATH) -> list[dict]:
    """Các đơn xin nghỉ đã được duyệt (đọc logs/xin_nghi.json)."""
    from xin_nghi import doc_don  # import muộn: xin_nghi.py import cham_cong

    return [d for d in doc_don(path) if d["trang_thai"] == "da_duyet"]


def _ap_don(don: list[dict], thang: str | None, ma: str | None):
    """Từ các đơn đã duyệt: {(ngày, mã): (loại nghỉ, tên)} và {(ngày, mã): giờ được phép đến}."""
    nghi: dict[tuple[date, str], tuple[str, str]] = {}
    den_muon: dict[tuple[date, str], object] = {}
    for d in don:
        if d.get("trang_thai", "da_duyet") != "da_duyet" or (ma and d["ma"] != ma):
            continue
        tu, den = date.fromisoformat(d["tu_ngay"]), date.fromisoformat(d["den_ngay"])
        for i in range((den - tu).days + 1):
            ngay = tu + timedelta(days=i)
            if ngay.weekday() >= 5 or (thang and f"{ngay:%Y-%m}" != thang):
                continue
            if d["loai"] == "den_muon":
                den_muon[(ngay, d["ma"])] = datetime.strptime(d["gio_den"], "%H:%M").time()
            elif d["loai"] in GHI_CHU_NGHI:
                nghi[(ngay, d["ma"])] = (d["loai"], d["ten"])
    return nghi, den_muon


def bang_cong(luot: list[dict], thang: str | None = None, ma: str | None = None,
              don: list[dict] | None = None) -> list[list]:
    """Mỗi dòng một (ngày, nhân viên), theo cột COT_BANG, sắp theo ngày rồi mã. `thang` dạng YYYY-MM.

    `don`: đơn xin nghỉ đã duyệt (`don_da_duyet()`). Ngày xin đến muộn: đi muộn tính từ giờ đã xin.
    Ngày nghỉ phép / nghỉ không lương (thứ Hai – thứ Sáu): có dòng riêng dù không chấm công.
    """
    ma = chuan_hoa_ma(ma) if ma else None
    nhom: dict[tuple[date, str], dict] = defaultdict(lambda: {"vao": [], "ra": [], "ten": ""})
    for r in luot:
        if thang and f"{r['luc']:%Y-%m}" != thang:
            continue
        if ma and r["ma"] != ma:
            continue
        g = nhom[(r["luc"].date(), r["ma"])]
        g[r["loai"]].append(r["luc"])
        g["ten"] = r["ten"]
    nghi, den_muon = _ap_don(don or [], thang, ma)
    for khoa, (_, ten) in nghi.items():
        nhom[khoa]["ten"] = nhom[khoa]["ten"] or ten
    dong = []
    for (ngay, m), g in sorted(nhom.items()):
        vao = min(g["vao"]) if g["vao"] else None
        ra = max((x for x in g["ra"] if vao is None or x >= vao), default=None)
        gio_duoc_den = den_muon.get((ngay, m), config.GIO_VAO_CA)
        muon = max(0, _phut(vao) - _phut(gio_duoc_den)) if vao else ""
        som = max(0, _phut(config.GIO_TAN_CA) - _phut(ra)) if ra else ""
        so_gio = round(_so_phut_lam(vao, ra) / 60, 2) if vao and ra else ""
        ghi_chu = []
        if (ngay, m) in nghi:
            ghi_chu.append(GHI_CHU_NGHI[nghi[(ngay, m)][0]])
        elif not vao:
            ghi_chu.append("Thiếu giờ vào")
        if vao and not ra:
            ghi_chu.append("Chưa tan ca")
        if (ngay, m) in den_muon:
            ghi_chu.append(f"Xin đến muộn đến {gio_duoc_den:%H:%M} (đã duyệt)")
        if ngay.weekday() >= 5:
            ghi_chu.append("Cuối tuần")
        dong.append([f"{ngay:%d/%m/%Y}", m, g["ten"], f"{vao:%H:%M}" if vao else "",
                     f"{ra:%H:%M}" if ra else "", so_gio, muon, som, "; ".join(ghi_chu)])
    return dong


def tong_hop(bang: list[list]) -> list[list]:
    """Gộp bảng công theo nhân viên, theo cột COT_TONG_HOP."""
    tong: dict[str, dict] = {}
    for _, m, ten, vao, ra, so_gio, muon, som, ghi_chu in bang:
        t = tong.setdefault(m, {"ten": ten, "ngay": 0, "gio": 0.0, "muon": 0, "som": 0, "chua_ra": 0,
                                "nghi_phep": 0, "nghi_khong_luong": 0})
        if vao:
            t["ngay"] += 1
        if so_gio != "":
            t["gio"] += so_gio
        t["muon"] += bool(muon)
        t["som"] += bool(som)
        t["chua_ra"] += bool(vao and not ra)
        for loai, nhan in GHI_CHU_NGHI.items():
            t[loai] += nhan in ghi_chu
    return [[m, t["ten"], t["ngay"], round(t["gio"], 2), t["muon"], t["som"], t["chua_ra"],
             t["nghi_phep"], t["nghi_khong_luong"]] for m, t in sorted(tong.items())]


def _tom_tat_nghi(t: list) -> str:
    """', nghỉ phép 2 ngày, nghỉ không lương 1 ngày' (bỏ phần bằng 0) từ một dòng tong_hop."""
    return "".join(f", {ten} {so} ngày" for ten, so in (("nghỉ phép", t[7]), ("nghỉ không lương", t[8])) if so)


def lich_su(ma: str, pin: str, thang: str | None = None, nv_path: Path = config.NHAN_VIEN_PATH,
            log_path: Path = config.CHAM_CONG_LOG,
            don_path: Path = config.XIN_NGHI_PATH) -> tuple[bool, str, list[list]]:
    """Bảng công của chính nhân viên trong tháng (mặc định tháng này), cần đúng mã + PIN."""
    nv, loi = xac_thuc(ma, pin, nv_path)
    if nv is None:
        return False, loi, []
    thang = thang or thang_nay()
    bang = bang_cong(doc_luot(log_path), thang, nv["ma"], don_da_duyet(don_path))
    if not bang:
        return True, f"{nv['ten']} chưa có lượt chấm công nào trong tháng {thang}.", []
    t = tong_hop(bang)[0]
    return True, (f"**{nv['ten']}** – tháng {thang}: {t[2]} ngày công, {t[3]} giờ làm, "
                  f"đi muộn {t[4]} lần, về sớm {t[5]} lần{_tom_tat_nghi(t)}."), bang


def xuat_excel(bang: list[list], tong: list[list], path: Path) -> Path:
    """Ghi file Excel 2 sheet: "Tổng hợp" (theo nhân viên) và "Chi tiết" (theo ngày)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    for ws, cot, dong in ((wb.active, COT_TONG_HOP, tong), (wb.create_sheet(), COT_BANG, bang)):
        ws.title = "Tổng hợp" if cot is COT_TONG_HOP else "Chi tiết"
        ws.append(cot)
        for o in ws[1]:
            o.font = Font(bold=True, color="FFFFFF")
            o.fill = PatternFill("solid", fgColor="1FB5D3")
        for d in dong:
            ws.append(d)
        for i, ten_cot in enumerate(cot, start=1):
            rong = max([len(str(ten_cot))] + [len(str(d[i - 1])) for d in dong])
            ws.column_dimensions[ws.cell(1, i).column_letter].width = min(rong + 3, 40)
        ws.freeze_panes = "A2"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ---- Hỏi trong khung chat: "hôm nay tôi chấm công chưa?" ----
# Nhận ra câu hỏi tra cứu bằng quy tắc (không qua model): hành động chấm công + "chưa" / "lúc mấy giờ".
# Câu hỏi quy định như "quên chấm công thì sao", "chưa chấm công thì bị gì" không khớp, vẫn để model trả lời.
_CAU_TRA_CUU = re.compile(
    r"(?<!\w)(cham cong|check ?in|check ?out|vao ca|tan ca|ra ca|cham vao|cham ra|quet the|quet van tay)"
    r"(\s+\w+)?\s+(chua|luc may gio|luc may h|may gio|luc nao)(?!\w)"
)
# Phiên chat nhớ mã nhân viên bao lâu sau lần nhập đúng PIN gần nhất ở tab Chấm công
NHO_PHIEN_GIAY = 15 * 60


def la_cau_tra_cuu(text_khong_dau: str) -> bool:
    """Câu (đã bỏ dấu, chữ thường) có phải hỏi trạng thái chấm công của chính mình không."""
    return _CAU_TRA_CUU.search(text_khong_dau) is not None


def trang_thai_hom_nay(ma: str, log_path: Path = config.CHAM_CONG_LOG, luc: datetime | None = None,
                       nv_path: Path = config.NHAN_VIEN_PATH, don_path: Path = config.XIN_NGHI_PATH) -> str:
    """Câu trả lời cho "hôm nay tôi chấm công chưa" của nhân viên `ma`."""
    luc = luc or datetime.now(config.GIO_VN)
    ma = chuan_hoa_ma(ma)
    ngay = f"{config.THU[luc.weekday()]} {luc:%d/%m/%Y}"
    hom_nay = [r for r in doc_luot(log_path) if r["luc"].date() == luc.date()]
    bang = [d for d in bang_cong(hom_nay, f"{luc:%Y-%m}", ma, don_da_duyet(don_path)) if d[0] == f"{luc:%d/%m/%Y}"]
    ten = bang[0][2] if bang else doc_nhan_vien(nv_path).get(ma, {}).get("ten", ma)
    nghi = next((n for n in GHI_CHU_NGHI.values() if bang and n in bang[0][8]), None)
    if nghi and not bang[0][3]:
        return f"Hôm nay ({ngay}) **{ten}** có đơn **{nghi[:nghi.index(' (')].lower()}** đã được duyệt, không cần chấm công."
    if not bang or not bang[0][3]:
        return (f"Hôm nay ({ngay}) **{ten}** chưa chấm công vào ca. "
                "Bạn mở tab **🕘 Chấm công** và bấm **Vào ca** nhé.")
    _, _, _, vao, ra, so_gio, muon, som, _ = bang[0]
    tb = f"Rồi nhé! Hôm nay ({ngay}) **{ten}** đã vào ca lúc **{vao}**"
    tb += f" (muộn {muon} phút)" if muon else ""
    tb += " – đã có đơn xin đến muộn được duyệt" if "Xin đến muộn" in bang[0][8] else ""
    if not ra:
        return tb + ", chưa tan ca. Nhớ bấm **Tan ca** trước khi về nhé."
    return tb + (f" và tan ca lúc **{ra}**" + (f" (sớm {som} phút)" if som else "")
                 + f", làm {_gio_phut(so_gio * 60)}.")


CHUA_BIET_AI = ("Mình chưa biết bạn là ai nên chưa tra được 🙂 Bạn mở tab **🕘 Chấm công**, nhập mã NV + PIN "
                "rồi bấm **Xem bảng công tháng này** (hoặc Vào ca / Tan ca), sau đó quay lại hỏi mình. "
                f"Mình nhớ bạn trong {NHO_PHIEN_GIAY // 60} phút.")


# ---- Hỏi trong khung chat: "tháng này tôi đi muộn mấy lần?" ----
# Cần đủ 3 phần: chủ thể (tôi / mình / tháng này…), mục thống kê (đi muộn, về sớm, ngày công, số giờ)
# và từ hỏi số lượng (mấy, bao nhiêu). Không dùng "muon" đứng một mình vì bỏ dấu thì trùng với "muốn".
_TK_CHU_THE = re.compile(r"(?<!\w)(thang nay|thang truoc|toi|minh|em|tui)(?!\w)")
_TK_MUON = re.compile(r"(?<!\w)(di muon|den muon|vao muon|di tre|den tre|vao tre)(?!\w)")
_TK_SOM = re.compile(r"(?<!\w)(ve som|ra som|tan som)(?!\w)")
_TK_CONG = re.compile(r"(?<!\w)(ngay cong|lam bao nhieu ngay|lam may ngay|lam bao nhieu gio|lam duoc bao nhieu gio|so gio lam|may gio lam)(?!\w)")
_TK_HOI = re.compile(r"(?<!\w)(may|bao nhieu|bn)(?!\w)")
# Câu hỏi quy định ("đi muộn mấy lần thì bị phạt?") để model trả lời
_TK_LOAI_TRU = re.compile(r"(?<!\w)(bi phat|bi tru|thi bi|co bi|quy dinh|thi sao|duoc phep)(?!\w)")
TOI_DA_LIET_KE = 10


def la_cau_thong_ke(text_khong_dau: str) -> bool:
    """Câu (đã bỏ dấu) có phải hỏi thống kê chấm công trong tháng của chính mình không."""
    t = text_khong_dau
    co_muc = _TK_MUON.search(t) or _TK_SOM.search(t) or _TK_CONG.search(t)
    return bool(co_muc and _TK_CHU_THE.search(t) and _TK_HOI.search(t) and not _TK_LOAI_TRU.search(t))


def thong_ke_thang(ma: str, text_khong_dau: str, log_path: Path = config.CHAM_CONG_LOG,
                   luc: datetime | None = None, nv_path: Path = config.NHAN_VIEN_PATH,
                   don_path: Path = config.XIN_NGHI_PATH) -> str:
    """Trả lời câu hỏi thống kê tháng này (hoặc "tháng trước") của nhân viên `ma`."""
    luc = luc or datetime.now(config.GIO_VN)
    if re.search(r"(?<!\w)thang truoc(?!\w)", text_khong_dau):
        luc = luc.replace(day=1) - timedelta(days=1)
        ten_thang = f"Tháng trước ({luc:%m/%Y})"
    else:
        ten_thang = f"Tháng này ({luc:%m/%Y})"
    ma = chuan_hoa_ma(ma)
    bang = bang_cong(doc_luot(log_path), f"{luc:%Y-%m}", ma, don_da_duyet(don_path))
    ten = bang[0][2] if bang else doc_nhan_vien(nv_path).get(ma, {}).get("ten", ma)
    if not bang:
        return f"{ten_thang} **{ten}** chưa có lượt chấm công nào."
    t = tong_hop(bang)[0]
    _, _, ngay_cong, tong_gio, so_muon, so_som = t[:6]
    tom_tat = (f"Cả tháng: {ngay_cong} ngày công, {tong_gio:g} giờ làm, "
               f"đi muộn {so_muon} lần, về sớm {so_som} lần{_tom_tat_nghi(t)}.")

    def liet_ke(cot: int) -> str:
        ngay = [f"{d[0][:5]} ({d[cot]} phút)" for d in bang if d[cot]]
        them = f" và {len(ngay) - TOI_DA_LIET_KE} ngày khác" if len(ngay) > TOI_DA_LIET_KE else ""
        return ", ".join(ngay[:TOI_DA_LIET_KE]) + them

    for mau, so, cot, viec in ((_TK_MUON, so_muon, 6, "đi muộn"), (_TK_SOM, so_som, 7, "về sớm")):
        if mau.search(text_khong_dau):
            if not so:
                return f"{ten_thang} **{ten}** không {viec} lần nào 👍 {tom_tat}"
            tong_phut = sum(d[cot] for d in bang if d[cot])
            return (f"{ten_thang} **{ten}** {viec} **{so} lần**, tổng {tong_phut} phút: {liet_ke(cot)}. "
                    f"{tom_tat}")
    return f"{ten_thang} **{ten}**: {tom_tat[len('Cả tháng: '):]}"
