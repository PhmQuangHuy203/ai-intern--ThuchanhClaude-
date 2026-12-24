"""Đặt phòng họp qua Chat: tách ngày, giờ, số người, nội dung từ câu chat và hỏi lại phần còn thiếu.

Dùng quy tắc như `trich_don` (không train). Lượt đặt đang dở nhớ trong ctx["dat_phong"]; đủ thông tin thì chọn
phòng trống và điền sẵn tab Phòng họp, không tự đặt. Câu hỏi "phòng họp còn trống không" trả lời theo lịch thật.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time
from pathlib import Path

import config
import phong_hop as ph
from preprocess import remove_accents
from trich_don import _HUY, _MA_NV, _chuan, _co_thu, _gon, _la_hoi_xen, _tim_ngay

# ---- Nhận ra câu đặt phòng ----
_PHONG = r"(?:phong|phog) (?:hop|meeting)\b"
_DAT = re.compile(rf"\b(?:dat|book|dang ky|dang ki|muon|can|xin|giu|lay|thue)\b((?: \S+){{0,4}}?) {_PHONG}")
# "mượn loa cho phòng họp", "muốn hỏi phòng họp...", "muốn đổi giờ đặt phòng họp": không phải đặt phòng
_XEN_GIUA = re.compile(r"\b(?:may|loa|mic|tivi|man hinh|bang|ghe|hoi|biet|xem|bao|doi|sua|huy|loi|ve|gan|canh)\b")
_CAU_HOI = re.compile(
    r"\b(?:lam sao|the nao|ntn|kieu gi|cach|o dau|bao lau|bao nhieu|he thong nao|bang outlook|quy dinh|ai|la gi|ten gi"
    r"|huy|doi (?:gio|lich|phong)|da dat|vua dat|chua|bi|co (?:can|phai)|khong (?:dat|can))\b")
# Hỏi phòng trống ("phòng họp còn trống không", "chiều mai còn phòng họp nào không")
_HOI_TRONG = re.compile(
    rf"{_PHONG}.*\b(?:(?:con|dang|nao|co)(?: phong)? trong\b|trong (?:khong|ko|k|luc nao)\b)"
    rf"|\b(?:con|co)(?: \S+)? {_PHONG}(?: nao)?(?: trong)?(?: (?:nho|lon))?(?: cho \d+ nguoi)?\b.*\b(?:khong|ko|k)\W*$"
    rf"|\b{_PHONG} nao\b.*\btrong\b|\b(?:con|co) phong (?:hop )?(?:nao )?trong\b")
_HOI_KHAC = re.compile(r"\b(?:may chieu|man hinh|tivi|loa|mic|camera|bang trang|wifi|dieu hoa)\b")

# ---- Giờ (trên chuỗi bỏ dấu; "tối" gõ có dấu được đổi thành "t0i" để khỏi lẫn "tôi", "tới") ----
_BUOI = r"(?: ?(?P<{0}>sang|trua|chieu|t0i))?"
_MOC = r"(?P<g{0}>\d{{1,2}})(?: ?(?P<u{0}>h|gio|:)(?: ?(?P<p{0}>[0-5]\d)(?!\d)(?: ?phut)?|(?P<r{0}> ruoi))?)?(?![\d/])"
_KHOANG_GIO = re.compile(r"(?<![\d/:.])" + _MOC.format(1) + _BUOI.format("b1")
                         + r"\s*(?:-|–|~|den het|den|toi)\s*(?:luc )?" + _MOC.format(2) + _BUOI.format("b2"))
_MOT_GIO = re.compile(r"(?<![\d/:.])" + _MOC.format(1) + _BUOI.format("b1"))
_TRUOC_KET_THUC = re.compile(r"\b(?:den|toi|xong|ket thuc)(?: luc)? *$")
_SO = {"mot": 1, "hai": 2, "ba": 3, "bon": 4}
_BAO_LAU = re.compile(
    r"\b(?P<nua>nua) (?:tieng|gio)\b"
    r"|(?<![\d.,])(?P<t>\d|mot|hai|ba|bon)(?P<le>[.,]5)? ?tieng\b(?P<r> ruoi)?(?: (?P<tp>\d{1,2}) ?(?:phut|p)\b)?"
    r"|\btrong (?:vong )?(?P<g>\d) ?gio\b|(?<!h )(?<!gio )(?<![\dh])(?P<p>\d{2,3}) ?(?:phut|p)\b")
_NGUOI = re.compile(r"(?<!\d)(\d{1,4}) ?(?:nguoi|ng|ban|thanh vien|anh em|nhan vien|khach)\b")
_NOI_DUNG = re.compile(r"\b(?:nội dung|noi dung|chủ đề|chu de|để|(?:họp|hop|bàn|ban) (?:về|ve)|về việc|ve viec)\b[\s:]*(?:là |la )?", re.I)
_BO_DAU_CUOI = re.compile(r"(?:^|\s)(?:cho|trong|vào|vao|lúc|luc|từ|tu|chiều|chieu|sáng|sang|khoảng|khoang|hôm|hom)$", re.I)
_TRUONG = ("phong", "ngay", "gio_bd", "gio_kt", "phut", "so_nguoi", "noi_dung", "ma")


def _phut_ngay(gio: int, phut: int, buoi: str | None) -> int | None:
    """Số phút từ 0h. Không nói buổi thì 1–6 giờ hiểu là buổi chiều (phòng họp không mở ban đêm)."""
    if buoi in ("chieu", "t0i") and gio < 12 or buoi == "trua" and gio < 4 or buoi is None and 1 <= gio <= 6:
        gio += 12
    return gio * 60 + phut if gio < 24 else None


def _hm(phut: int | None) -> str:
    return "" if phut is None or phut >= 24 * 60 else f"{phut // 60:02d}:{phut % 60:02d}"


def _doc_moc(m: re.Match, i: int, buoi: str | None) -> int | None:
    return _phut_ngay(int(m[f"g{i}"]), 30 if m[f"r{i}"] else int(m[f"p{i}"] or 0), buoi)


def _bo_sung(tt: dict, cau: str, hom_nay: date, hoi: str | None = None,
             phong_path: Path = config.PHONG_HOP_PATH) -> bool:
    """Tách mọi thông tin có trong câu, ghi vào `tt`. `hoi`: trường bot vừa hỏi, để hiểu câu trả lời gọn như "9 đến 10"."""
    truoc = dict(tt)
    goc, kd = _chuan(cau)
    che = kd
    for m in re.finditer(r"\btối\b", goc, re.I):
        che = che[:m.start()] + "t0i" + che[m.end():]
    co_buoi = che  # còn nguyên chữ chỉ buổi, trước khi che phần ngày

    def xoa(m: re.Match) -> None:
        nonlocal che
        che = che[:m.start()] + "\0" * (m.end() - m.start()) + che[m.end():]

    for p in ph.ds_phong(phong_path):
        # Gọi "phòng Hà Nội" hay "phòng họp Hà Nội" đều được
        ten = "phong (?:hop )?" + re.escape(re.sub(r"^phong (?:hop )?", "", remove_accents(p["ten"]).lower()))
        # "đặt phòng họp 2 tiếng" không phải là chọn "Phòng họp 2"
        m = re.search(rf"\b{ten}\b(?! ?(?:tieng|gio|h|phut|p|nguoi|ng|ban|ngay|den|toi|-|:|/)\b)(?! ?[-:/])", che)
        if m:
            tt["phong"] = p["ma"]
            xoa(m)
    m = _MA_NV.search(che)
    if m:
        tt["ma"] = f"NV{m[1]}"
        xoa(m)
    m = _NGUOI.search(che)
    if m:
        tt["so_nguoi"] = int(m[1])
        xoa(m)

    if hoi == "ngay" and (m := re.fullmatch(r"(?:ngay )?(\d{1,2})\W*", kd)):
        ngay, che = _tim_ngay(f"ngay {m[1]}", "", hom_nay)[0], ""
    else:
        ngay, _, che, _ = _tim_ngay(che, goc.lower(), hom_nay)
    if ngay is None and re.search(r"\bnay\b", goc, re.I):  # "nay 9h", "tối nay" (không phải "này")
        ngay = hom_nay
    if ngay:
        tt["ngay"] = f"{ngay:%d/%m/%Y}"

    m = _BAO_LAU.search(che)
    phut = 0
    if m:
        if m["nua"]:
            phut = 30
        elif m["t"]:
            phut = (_SO.get(m["t"]) or int(m["t"])) * 60 + (30 if m["r"] or m["le"] else int(m["tp"] or 0))
        else:
            phut = int(m["g"]) * 60 if m["g"] else int(m["p"])
        xoa(m)
    buoi_chung = re.search(r"\b(sang|chieu|t0i)\b (?=mai|nay|thu|t[2-7]|ngay|hom|kia|\d)", co_buoi)
    buoi_chung = buoi_chung[1] if buoi_chung else None

    bd = kt = None
    m = next((x for x in _KHOANG_GIO.finditer(che) if x["u1"] or x["u2"] or hoi in ("gio_bd", "gio_kt")), None)
    if m:
        b2 = m["b2"] or buoi_chung
        kt = _doc_moc(m, 2, b2)
        b1 = m["b1"] or buoi_chung or ("t0i" if m["b2"] == "t0i" else None)
        bd = _doc_moc(m, 1, b1)
        xoa(m)
    else:
        m = next((x for x in _MOT_GIO.finditer(che) if x["u1"]), None)
        if m is None and hoi in ("gio_bd", "gio_kt"):
            m = re.fullmatch(r"\W*(?:(?:tu|luc|khoang|tam|den|toi) )*" + _MOC.format(1) + _BUOI.format("b1") + r"\W*", che)
        if m:
            t = _doc_moc(m, 1, m["b1"] or buoi_chung)
            la_kt = bool(_TRUOC_KET_THUC.search(che[:m.start()])) or hoi == "gio_kt"
            bd, kt = (None, t) if la_kt else (t, None)
            xoa(m)
    if bd is not None:
        tt["gio_bd"] = _hm(bd)
        if kt is None and not phut and tt["gio_kt"]:
            tt["gio_kt"] = ""  # dời giờ bắt đầu thì hỏi lại giờ kết thúc
    if kt is not None:
        tt["gio_kt"] = _hm(kt)
        tt["phut"] = 0
    if phut and kt is None:
        tt["phut"] = phut
        tt["gio_kt"] = ""
    if tt["phut"] and tt["gio_bd"] and not tt["gio_kt"]:
        tt["gio_kt"] = _hm(ph._phut(tt["gio_bd"]) + tt["phut"])

    if hoi == "so_nguoi" and not tt["so_nguoi"] and (m := re.fullmatch(r"\D*(\d{1,4})\D*", kd)):
        tt["so_nguoi"] = int(m[1])
    m = None if not che else _NOI_DUNG.search(goc)
    if m:
        # Giữ chữ "họp" cho câu ngắn: "để họp team" -> "họp team"
        chu = "".join(" " if c == "\0" else g for c, g in zip(che[m.end():], goc[m.end():]))
        chu = _gon_noi_dung(chu)
        if remove_accents(chu).lower() not in ("", "hop"):
            tt["noi_dung"] = chu
    if hoi == "noi_dung" and not tt["noi_dung"] and {k: v for k, v in tt.items()} == truoc:
        chu = _gon_noi_dung(goc)
        if re.search(r"[^\W\d_]", chu):
            tt["noi_dung"] = chu
    return tt != truoc


def _gon_noi_dung(chu: str) -> str:
    chu = _gon(chu)
    while (moi := _BO_DAU_CUOI.sub("", chu).strip(" ,.;:-")) != chu:
        chu = moi
    return chu[:ph.MAX_NOI_DUNG]


def trich(cau: str, hom_nay: date | None = None, phong_path: Path = config.PHONG_HOP_PATH) -> dict | None:
    """Thông tin trong câu đặt phòng (trường chưa có để trống). Câu khác -> None."""
    hom_nay = hom_nay or ph.bay_gio_vn().date()
    _, kd = _chuan(cau)
    m = _DAT.search(kd)
    if not m or _XEN_GIUA.search(m[1]) or _CAU_HOI.search(kd):
        return None
    tt = {"phong": "", "ngay": "", "gio_bd": "", "gio_kt": "", "phut": 0, "so_nguoi": 0, "noi_dung": "", "ma": ""}
    _bo_sung(tt, cau, hom_nay, phong_path=phong_path)
    return tt


# ---- Hỏi lại thông tin còn thiếu ----

def thieu(tt: dict) -> str | None:
    """Trường cần hỏi tiếp theo; đủ rồi thì None. Phòng không bắt buộc vì app tự chọn được."""
    return next((k for k in ("ngay", "gio_bd", "gio_kt", "so_nguoi", "noi_dung") if not tt[k]), None)


def cau_hoi(tt: dict) -> str:
    truong = thieu(tt)
    if truong == "ngay":
        return "Bạn cần phòng **ngày nào**? (ví dụ: chiều nay, mai, 25/12)"
    if truong == "gio_bd":
        return "Bạn họp **từ mấy giờ đến mấy giờ**? (ví dụ: 14h đến 15h30)"
    if truong == "gio_kt":
        return f"Bạn họp từ {tt['gio_bd']} **đến mấy giờ**, hoặc họp bao lâu? (ví dụ: 16h, 90 phút)"
    if truong == "so_nguoi":
        return "Cuộc họp có **bao nhiêu người**?"
    return "**Nội dung** cuộc họp là gì? (ví dụ: họp dự án, phỏng vấn)"


def _doc(tt: dict) -> tuple[date | None, time | None, time | None]:
    return (ph.doc_ngay(tt["ngay"]), ph.doc_gio(tt["gio_bd"]) if tt["gio_bd"] else None,
            ph.doc_gio(tt["gio_kt"]) if tt["gio_kt"] else None)


def _kiem_tra(tt: dict, bay_gio: datetime, path: Path, phong_path: Path) -> str:
    """Bỏ các giá trị chắc chắn không đặt được để hỏi lại ngay; chọn phòng khi đã đủ giờ và số người."""
    ds = ph.ds_phong(phong_path)
    ngay, bd, kt = _doc(tt)
    if ngay and (loi := ph.kiem_ngay(ngay, bay_gio)):
        tt["ngay"] = ""
        return loi
    if ngay and bd and kt and (loi := ph.kiem_gio(ngay, bd, kt, bay_gio)):
        loi = f"Mình đang hiểu là {tt['gio_bd']}–{tt['gio_kt']}. {loi}"
        tt.update(gio_bd="", gio_kt="", phut=0)
        return loi
    if tt["so_nguoi"] > ds[-1]["suc_chua"]:
        tt["so_nguoi"] = 0
        return f"Phòng lớn nhất ({ds[-1]['ten']}) chỉ chứa {ds[-1]['suc_chua']} người."
    if not (ngay and bd and kt and tt["so_nguoi"]):
        return ""
    trong = ph.phong_trong(ngay, bd, kt, tt["so_nguoi"], path, phong_path)
    if not trong:
        loi = f"Khung {tt['gio_bd']}–{tt['gio_kt']} ngày {tt['ngay']} không còn phòng nào đủ {tt['so_nguoi']} người."
        ranh = [f"- {p['ten']}: {', '.join(r)}" for p, _, r in ph.lich_phong(ngay, path, phong_path)
                if p["suc_chua"] >= tt["so_nguoi"] and r]
        tt.update(gio_bd="", gio_kt="", phut=0)
        return loi + (" Giờ còn trống trong ngày:\n\n" + "\n".join(ranh) if ranh else " Cả ngày đã kín.")
    if tt["phong"] in [p["ma"] for p in trong]:
        return ""
    cu, tt["phong"] = tt["phong"], trong[0]["ma"]
    if not cu:
        return ""
    p = next(x for x in ds if x["ma"] == cu)
    vi = f"chỉ chứa {p['suc_chua']} người" if p["suc_chua"] < tt["so_nguoi"] else "đã có người đặt khung giờ này"
    return f"{p['ten']} {vi}, mình đổi sang {trong[0]['ten']}."


def _da_co(tt: dict) -> str:
    y = [_co_thu(tt["ngay"])] if tt["ngay"] else []
    if tt["gio_bd"]:
        y.append(f"{tt['gio_bd']}–{tt['gio_kt']}" if tt["gio_kt"] else f"từ {tt['gio_bd']}")
    if tt["so_nguoi"]:
        y.append(f"{tt['so_nguoi']} người")
    if tt["noi_dung"]:
        y.append(tt["noi_dung"])
    return f"Mình ghi nhận: {' · '.join(y)}." if y else "Mình giúp bạn đặt phòng họp nhé."


def tom_tat(tt: dict, path: Path = config.DAT_PHONG_PATH, phong_path: Path = config.PHONG_HOP_PATH) -> str:
    trong = ph.phong_trong(*_doc(tt), tt["so_nguoi"], path, phong_path)
    chon = next(p for p in trong if p["ma"] == tt["phong"])
    khac = [ph.nhan_phong(p) for p in trong if p is not chon]
    kq = (f"Còn phòng cho bạn:\n\n- **Phòng:** {ph.nhan_phong(chon)}\n- **Ngày:** {_co_thu(tt['ngay'])}\n"
          f"- **Giờ:** {tt['gio_bd']}–{tt['gio_kt']}\n- **Số người:** {tt['so_nguoi']}\n- **Nội dung:** {tt['noi_dung']}")
    if khac:
        kq += f"\n\nPhòng khác cũng trống: {', '.join(khac)}."
    return kq + ("\n\nMình đã điền sẵn vào tab 📅 Phòng họp, **phòng chưa được giữ**. Bạn mở tab đó, nhập mã nhân viên "
                 "+ PIN rồi bấm **Đặt phòng** nhé.")


def tiep_nhan(cau: str, ctx: dict, bay_gio: datetime | None = None, path: Path = config.DAT_PHONG_PATH,
              phong_path: Path = config.PHONG_HOP_PATH) -> tuple[str, dict | None] | None:
    """Câu đặt phòng mới, hoặc câu trả lời cho lượt đặt đang dở. Trả về (câu trả lời, thông tin để điền tab
    Phòng họp hoặc None nếu không đổi); không liên quan, kể cả câu hỏi chen ngang -> None."""
    bay_gio = bay_gio or ph.bay_gio_vn()
    dang_do = ctx.get("dat_phong")
    moi = trich(cau, bay_gio.date(), phong_path)
    if dang_do is None:
        if moi is None:
            return None
        tt = moi
    else:
        _, kd = _chuan(cau)
        if _HUY.fullmatch(kd) or re.fullmatch(r"(?:thoi )?(?:huy|khong) (?:dat|dat phong|phong)(?: hop)?(?: nua)?\W*", kd):
            ctx.pop("dat_phong")
            return "Mình đã dừng, chưa có phòng nào được đặt. Cần phòng họp thì bạn cứ nhắn lại nhé.", None
        if moi is None and (_la_hoi_xen(kd) or _HOI_TRONG.search(kd)):
            return None
        tt = dict(dang_do)
        if not _bo_sung(tt, cau, bay_gio.date(), thieu(dang_do), phong_path):
            return (f"Mình chưa nhận ra thông tin này. {cau_hoi(dang_do)}\n\n"
                    "(Nhắn **hủy** nếu không đặt phòng nữa.)"), None
    loi = _kiem_tra(tt, bay_gio, path, phong_path)
    canh_bao = f"⚠️ {loi}" if loi else ""
    if thieu(tt) is None:
        ctx.pop("dat_phong", None)
        return "\n\n".join(x for x in (canh_bao, tom_tat(tt, path, phong_path)) if x), tt
    ctx["dat_phong"] = tt
    return "\n\n".join(x for x in (_da_co(tt), canh_bao, cau_hoi(tt)) if x), tt


def nhac_lai(ctx: dict) -> str:
    """Nối vào sau câu trả lời cho câu hỏi chen ngang khi đang đặt phòng dở."""
    tt = ctx.get("dat_phong")
    return f"\n\n📅 Bạn đang đặt phòng dở: {cau_hoi(tt)} (Nhắn **hủy** nếu không đặt nữa.)" if tt else ""


# ---- Hỏi phòng trống ----

def tra_cuu(cau: str, bay_gio: datetime | None = None, path: Path = config.DAT_PHONG_PATH,
            phong_path: Path = config.PHONG_HOP_PATH) -> str | None:
    """"Chiều mai còn phòng họp nào trống không?" -> trả lời theo lịch thật (không nói ngày thì là hôm nay)."""
    _, kd = _chuan(cau)
    if not _HOI_TRONG.search(kd) or _HOI_KHAC.search(kd):
        return None
    bay_gio = bay_gio or ph.bay_gio_vn()
    tt = dict.fromkeys(_TRUONG, "") | {"phut": 0, "so_nguoi": 0}
    _bo_sung(tt, cau, bay_gio.date(), phong_path=phong_path)
    tt["ngay"] = tt["ngay"] or f"{bay_gio:%d/%m/%Y}"
    ngay, bd, kt = _doc(tt)
    if loi := ph.kiem_ngay(ngay, bay_gio):
        return loi
    can = max(tt["so_nguoi"], 1)
    cho = f" cho {can} người" if tt["so_nguoi"] else ""
    moi_dat = "\n\nMuốn đặt, bạn nhắn ví dụ \"đặt phòng họp mai 14h đến 15h cho 6 người\" hoặc mở tab 📅 Phòng họp."
    if bd and kt:
        if loi := ph.kiem_gio(ngay, bd, kt, bay_gio):
            return loi
        trong = ph.phong_trong(ngay, bd, kt, can, path, phong_path)
        dau = f"{_co_thu(tt['ngay'])}, {tt['gio_bd']}–{tt['gio_kt']}"
        dau = dau[0].upper() + dau[1:]
        if not trong:
            return f"{dau}: không còn phòng họp nào trống{cho}."
        return f"{dau} còn trống{cho}:\n\n" + "\n".join(f"- {ph.nhan_phong(p)}" for p in trong) + moi_dat
    dong = [f"- {ph.nhan_phong(p)}: {', '.join(r) or 'kín cả ngày'}"
            for p, _, r in ph.lich_phong(ngay, path, phong_path) if p["suc_chua"] >= can]
    if not dong:
        return f"Không có phòng họp nào đủ{cho}."
    return f"Giờ còn trống của phòng họp{cho} {_co_thu(tt['ngay'])}:\n\n" + "\n".join(dong) + moi_dat
