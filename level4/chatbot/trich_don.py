"""Tách thông tin đơn nghỉ từ câu chat: "mai em xin nghỉ phép 2 ngày vì con ốm" -> loại, từ ngày, đến ngày, lý do.

Dùng quy tắc (regex trên chuỗi bỏ dấu), không dùng model, nên gõ không dấu cũng được và không cần train lại.
Chỉ nhận câu XIN nghỉ / đến muộn có ngày cụ thể (`trich` trả về None với câu khác, để model trả lời như cũ).
Module này không gửi đơn: app điền sẵn vào tab Xin nghỉ, nhân viên kiểm tra, nhập PIN rồi tự gửi.
Không bao giờ tách mã PIN từ câu chat.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

import config
from preprocess import remove_accents
from xin_nghi import LOAI, LUI_TOI_DA, MAX_LY_DO, so_ngay_lam

# ---- Nhận ra câu xin nghỉ ----
# "nghỉ việc", "nghỉ trưa", "nghỉ thai sản"... là chủ đề khác, không phải đơn ở tab Xin nghỉ
_NGHI = re.compile(r"\bnghi\b(?! (?:viec(?! (?:rieng|nha|gia dinh))|trua|bu|huu|le|tet|thai san|cuoi|hieu|hi)\b)")
# "toi muon" bỏ dấu có thể là "tôi muốn", nên "tới muộn" chỉ nhận khi gõ có dấu (_TOI_MUON)
_TOI_MUON = re.compile(r"\btới muộn\b")
_MUON = re.compile(r"\b(?:den|di|vao|toi(?= tre| lam| cong ty| van phong))(?: lam| cong ty| ca| van phong)? (?:muon|tre)\b")
_XIN = re.compile(r"\b(?:xin|muon|can|se|dinh|phai|dang ky|tao don|lam don|cho (?:em|e|toi|minh|chau|con)|duoc khong)\b")
_CHU_THE_NGHI = re.compile(r"\b(?:toi|em|e|minh|chau) nghi\b")
# Câu hỏi quy định / tra cứu / hủy đơn: không phải xin nghỉ
_CAU_HOI = re.compile(
    r"\b(?:bao nhieu|bao lau|may (?:ngay|gio|lan|hom)|the nao|ntn|lam sao|o dau|cho ai|giay to|co sao|co phai|co can|sao khong|thi sao"
    r"|bi (?:phat|tru)|tru luong|duyet chua|duoc duyet|con phep|huy|khong nghi|khong xin|lo (?:di|den))\b|\bchua\W*$")

# ---- Ngày ----
_SO = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5}
_THU = {"hai": 0, "ba": 1, "tu": 2, "nam": 3, "sau": 4, "bay": 5}
_NOI = r"(?:-|–|~|den het|den|toi|va)"
_KHOANG = re.compile(rf"(?<![\d/:h.])(\d{{1,2}})\s*{_NOI}\s*(?:ngay )?(\d{{1,2}})(?:/| thang )(\d{{1,2}})"
                     r"(?:(?:/| nam )(\d{4}|\d{2}))?(?![\d/])")
_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_NGAY_THANG = re.compile(r"(?<![\d/])(\d{1,2})(?:/| thang )(\d{1,2})(?:(?:/| nam )(\d{4}|\d{2}))?(?![\d/])")
_NGAY_GACH = re.compile(r"(?<![\d/])(\d{1,2})-(\d{1,2})-(\d{4})\b")
_TUAN = r"tuan (?:sau|toi|nay)"
_NGAY_THU = re.compile(rf"\b(?:thu (hai|ba|tu|nam|sau|bay|[2-7])|t([2-7])|(chu nhat|cn))\b"
                       rf"(?: ({_TUAN}|toi(?! (?:thu|t[2-7]|ngay|chu|\d))))?")
_NGAY_LE = re.compile(r"\bngay (\d{1,2})\b(?! ?ngay)")
_HET_TUAN = re.compile(r"\bhet tuan(?: nay)?\b")
_TUONG_DOI = [(re.compile(r"\b(?:hom|sang|chieu|bua) nay\b|^nay\b"), 0),
              (re.compile(r"\bhom qua\b"), -1),
              (re.compile(r"\bngay kia\b"), 2),
              (re.compile(r"\b(?:ngay |sang |chieu )?mai\b"), 1)]
_SO_NGAY = re.compile(r"(?<!thu )\b(\d{1,2}|mot|hai|ba|bon|nam) (?:ngay|hom)\b")
_GIUA_NOI = re.compile(rf"^[\s,]*{_NOI}(?: ngay)?\s*$")
_GIUA_VA = re.compile(r"^[\s,]*va(?: ngay)?\s*$")
_GIUA_CHU_THICH = re.compile(r"^[\s,(]*(?:ngay)?[\s(]*$")
_NUA_NGAY = re.compile(r"\b1/2 ngay\b|\bnua (?:ngay|buoi)\b|\bbuoi (?:sang|chieu)\b|\b(?:1|mot) buoi\b"
                       r"|\bnghi (?:sang|chieu)\b|\b(?:sang|chieu) (?:mai|nay|thu)\b")

# ---- Giờ đến ----
_MUON_BAO_LAU = re.compile(
    r"\b(?:muon|tre) (?:khoang |tam |chung )?(?:(nua) tieng|(\d{1,3}) ?(?:phut|p)\b"
    r"|(\d|mot|hai|ba) ?(?:tieng|gio)( ruoi)?(?: (\d{1,2}) ?(?:phut|p)\b)?)")
_GIO = re.compile(r"(?<![\d/])(\d{1,2}) ?(?:h|:|gio)(?: ?(\d{2})\b(?!/)|( ruoi))?(?: (sang|chieu))?")

# ---- Lý do ----
_CO_DAU = re.compile(r"\b(?:lý do|lí do|bởi vì|tại vì|vì|do|để)\b", re.I)
_KHONG_DAU = re.compile(r"\b(?:ly do|boi vi|tai vi|vi|do|de)\b")
_LY_DO_QUEN = re.compile(
    r"\b(?:(?:con|me|bo|vo|chong|ba|ong)(?: (?:em|e|toi|minh|chau))? )?(?:bi )?(?:om|sot|cam cum|dau (?:bung|dau|rang|lung|hong|da day|mat|chan|nguoi))\b"
    r"|\bve que\b|\b(?:co )?viec (?:rieng|gia dinh|nha|ban)\b|\bco viec\b|\bdi (?:kham(?: benh)?|vien|du lich)\b"
    r"|\b(?:dam|an) cuoi\b|\bdam tang\b")
_DUOI = re.compile(r"[\s,.;:!?()]*\b(?:duoc khong|dc khong|duoc k|dc k|nhe|nha|a|ah|voi)[\s,.;:!?()]*$")
_MA_NV = re.compile(r"\bnv ?(\d{1,6})\b")


def _ngay(nam: int, thang: int, ngay: int) -> date | None:
    try:
        return date(nam, thang, ngay)
    except ValueError:
        return None


def _ngay_thang(d: str, m: str, y: str | None, hom_nay: date) -> date | None:
    """Không ghi năm thì lấy năm nay; đã qua quá `LUI_TOI_DA` ngày thì hiểu là năm sau (và ngược lại lúc đầu năm)."""
    if y:
        return _ngay(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d))
    kq = _ngay(hom_nay.year, int(m), int(d))
    som_nhat = hom_nay - timedelta(days=LUI_TOI_DA)
    if kq and kq < som_nhat:
        return _ngay(hom_nay.year + 1, int(m), int(d))
    truoc = _ngay(hom_nay.year - 1, int(m), int(d))
    return truoc if truoc and truoc >= som_nhat else kq


def _tinh_thu(thu: int, tuan: str | None, moc: date, hom_nay: date) -> date:
    """`tuan`: "sau" / "nay" -> đúng tuần đó; "toi" -> lần tới, sau hôm nay; None -> lần gần nhất kể từ `moc`."""
    if tuan in ("sau", "nay"):
        dau_tuan = hom_nay - timedelta(days=hom_nay.weekday())
        return dau_tuan + timedelta(days=thu + (7 if tuan == "sau" else 0))
    if tuan == "toi":
        moc = max(moc, hom_nay + timedelta(days=1))
    return moc + timedelta(days=(thu - moc.weekday()) % 7)


def _tim_ngay(kd: str, goc: str, hom_nay: date) -> tuple[date | None, date | None, str, bool]:
    """Trả về (từ ngày, đến ngày hoặc None, câu đã che phần ngày, có ngày rời bị bỏ qua)."""
    moc: list[dict] = []  # mỗi mốc: bd, kt (vị trí), loai: so / thu / le / khac, ngay hoặc dữ liệu để tính sau
    che = kd

    def them(m: re.Match, **k) -> None:
        nonlocal che
        moc.append({"bd": m.start(), "kt": m.end(), **k})
        che = che[:m.start()] + "\0" * (m.end() - m.start()) + che[m.end():]

    for m in _ISO.finditer(che):
        them(m, loai="so", ngay=_ngay(*map(int, m.groups())))
    for m in _NGAY_GACH.finditer(che):
        them(m, loai="so", ngay=_ngay(int(m[3]), int(m[2]), int(m[1])))
    for m in _KHOANG.finditer(che):  # "25-26/12", "từ 25 đến 27/12"
        den = _ngay_thang(m[2], m[3], m[4], hom_nay)
        tu = _ngay(den.year, den.month, int(m[1])) if den else None
        them(m, loai="so", ngay=tu, den=den)
    for m in _NGAY_THANG.finditer(che):
        them(m, loai="so", ngay=_ngay_thang(m[1], m[2], m[3], hom_nay))
    tuan_chung = re.search(_TUAN, kd)
    for m in _NGAY_THU.finditer(che):
        so = m[1] or m[2]
        thu = 6 if m[3] else (int(so) - 2 if so.isdigit() else _THU[so])
        rieng = m[4].split()[-1] if m[4] else None
        if m[4] and m[4] == "tuan toi":
            rieng = "sau"
        them(m, loai="thu", thu=thu, tuan=rieng)
    for m in _HET_TUAN.finditer(che):
        them(m, loai="thu", thu=4, tuan=None)
    for bt, lech in _TUONG_DOI:
        for m in bt.finditer(che):
            them(m, loai="khac", ngay=hom_nay + timedelta(days=lech))
    # "mốt" (ngày kia) chỉ nhận khi gõ có dấu, vì bỏ dấu thì trùng với "một"
    for m in re.finditer(r"\b(?:ngày )?mốt\b", goc):
        them(m, loai="khac", ngay=hom_nay + timedelta(days=2))
    for m in _NGAY_LE.finditer(che):  # "ngày 25": tháng này, đã qua thì tháng sau
        them(m, loai="le", so=int(m[1]))

    moc.sort(key=lambda x: x["bd"])
    # "thứ Sáu ngày 25/12", "mai (24/12)": hai cách ghi của cùng một ngày, giữ ngày ghi bằng số
    i = 0
    while i + 1 < len(moc):
        a, b = moc[i], moc[i + 1]
        if _GIUA_CHU_THICH.match(kd[a["kt"]:b["bd"]]) and "so" in (a["loai"], b["loai"]) and a["loai"] != b["loai"]:
            moc.pop(i if b["loai"] == "so" else i + 1)
        else:
            i += 1
    if not moc:
        return None, None, che, False

    chung = None
    if tuan_chung:
        chung = "nay" if tuan_chung[0].endswith("nay") else "sau"

    def tinh(x: dict, tu: date | None = None, dung_chung: bool = True) -> date | None:
        goc_tinh = tu or hom_nay
        if x["loai"] == "thu":
            return _tinh_thu(x["thu"], x["tuan"] or (chung if dung_chung else None), goc_tinh, hom_nay)
        if x["loai"] == "le":
            kq = _ngay(goc_tinh.year, goc_tinh.month, x["so"])
            if kq is None or kq < goc_tinh:
                sau = goc_tinh.replace(day=1) + timedelta(days=32)
                kq = _ngay(sau.year, sau.month, x["so"])
            return kq
        return x["ngay"]

    a = moc[0]
    tu, den = tinh(a), a.get("den")
    con_lai = moc[1:]
    if tu and den is None and con_lai:
        b = con_lai[0]
        giua = kd[a["kt"]:b["bd"]]
        if _GIUA_NOI.match(giua):
            cuoi = tinh(b, tu)
            if cuoi and cuoi < tu and a["loai"] == "thu" and not a["tuan"]:
                tu = tinh(a, dung_chung=False)  # "từ thứ 6 đến thứ 2 tuần sau": thứ 6 là của tuần này
            # "25/12 và 30/12" là hai ngày rời, chỉ gộp khi không có ngày làm việc nào ở giữa
            if cuoi and (not _GIUA_VA.match(giua) or so_ngay_lam(tu, cuoi) <= 2):
                den = cuoi
                con_lai = con_lai[1:]
    return tu, den, che, any(_GIUA_VA.match(kd[x["kt"]:y["bd"]]) for x, y in zip(moc, moc[1:])
                             if y in con_lai)


def _them_ngay_lam(tu: date, so_ngay: int) -> date:
    """Ngày cuối của đợt nghỉ `so_ngay` ngày làm việc bắt đầu từ `tu` (bỏ qua thứ Bảy, Chủ nhật)."""
    d, dem = tu, int(tu.weekday() < 5)
    while dem < so_ngay:
        d += timedelta(days=1)
        dem += d.weekday() < 5
    return d


def _tim_gio(che: str) -> str:
    """Giờ đến: "9h30", "9 giờ rưỡi", hoặc "muộn 30 phút" (tính từ giờ vào ca). Không có -> ''."""
    m = _MUON_BAO_LAU.search(che)
    if m:
        if m[1]:
            phut = 30
        elif m[2]:
            phut = int(m[2])
        else:
            phut = _SO.get(m[3]) or int(m[3])
            phut = phut * 60 + (30 if m[4] else int(m[5] or 0))
        if phut <= 4 * 60:  # "đến muộn 9 giờ" là giờ đến, không phải muộn 9 tiếng
            return f"{datetime.combine(date(2000, 1, 1), config.GIO_VAO_CA) + timedelta(minutes=phut):%H:%M}"
    m = _GIO.search(che)
    if not m:
        return ""
    gio, phut = int(m[1]), 30 if m[3] else int(m[2] or 0)
    if m[4] == "chieu" and gio < 12:
        gio += 12
    return f"{gio:02d}:{phut:02d}" if gio < 24 and phut < 60 else ""


def _tim_ly_do(kd: str, goc: str, che: str, vi_tri_xin: int) -> str:
    """Phần sau "vì / do / lý do / để"; không có thì tìm lý do quen thuộc ("về quê", "con ốm")."""
    co_dau = goc.lower() != kd
    for m in (_CO_DAU.finditer(goc) if co_dau else _KHONG_DAU.finditer(kd)):
        tu_khoa = remove_accents(m[0]).lower()
        if tu_khoa == "de" and m.start() < vi_tri_xin:
            continue  # "để em nghỉ mai": không phải lý do
        bd = m.end()
        sau = re.match(r"[\s:]*(?:la |vi )?[\s:]*", kd[bd:])
        bd += sau.end()
        kt = len(kd)
        # Dừng ở cuối câu, hoặc ở "nên em xin nghỉ..." khi lý do đứng trước
        dung = re.search(r"[!?\n]|\.(?:\s|$)|,? nen (?:em|e|toi|minh|chau|xin|mai|hom)\b|,? (?:em|e|toi|minh|chau) (?:xin|muon)\b",
                         kd[bd:])
        if dung:
            kt = bd + dung.start()
        chu = "".join(" " if c == "\0" else g for c, g in zip(che[bd:kt], goc[bd:kt]))
        chu = _gon(chu)
        if chu:
            return chu
    m = _LY_DO_QUEN.search(che)
    return goc[m.start():m.end()] if m else ""


def _gon(chu: str) -> str:
    """Bỏ khoảng trắng thừa, đuôi "được không ạ", và "từ / ngày" sót lại sau khi che ngày."""
    chu = " ".join(chu.split())
    while True:
        m = _DUOI.search(remove_accents(chu).lower())
        moi = chu[:m.start()] if m else chu
        moi = re.sub(r"(?:^|\s)(?:từ|tu|ngày|ngay|vào|vao|đến|den|lúc|luc)$", "", moi).strip(" ,.;:!?()-")
        if moi == chu:
            return chu[:MAX_LY_DO]
        chu = moi


def trich(cau: str, hom_nay: date | None = None) -> dict | None:
    """Tách thông tin từ câu xin nghỉ. Không phải câu xin nghỉ có ngày cụ thể -> None.

    Kết quả: loai, tu_ngay, den_ngay (dd/mm/yyyy, '' nếu một ngày), gio_den, ly_do, ma ('' nếu không có),
    luu_y (danh sách điều người dùng cần kiểm tra).
    """
    hom_nay = hom_nay or datetime.now(config.GIO_VN).date()
    goc = " ".join(unicodedata.normalize("NFC", cau or "").split())
    kd = remove_accents(goc).lower()
    if len(kd) != len(goc):  # ký tự lạ làm lệch vị trí: dùng luôn chuỗi bỏ dấu
        goc = kd
    muon, nghi = _MUON.search(kd) or _TOI_MUON.search(goc.lower()), _NGHI.search(kd)
    if not (muon or nghi) or _CAU_HOI.search(kd):
        return None
    # "muon" bỏ dấu có thể là "muộn" hoặc "muốn": bỏ cụm "đến muộn" rồi mới tìm từ xin
    con_lai = _MUON.sub(" ", kd)
    # "xin nghỉ mai, thứ Hai đến muộn": cụm đứng trước quyết định loại đơn
    den_muon = bool(muon) and (not nghi or muon.start() < nghi.start())

    nua_ngay = _NUA_NGAY.search(kd)
    de_tim = kd.replace("1/2 ngay", "nua ngay")  # "1/2 ngày" không phải mùng 1 tháng 2 (giữ nguyên độ dài)
    tu, den, che, bo_ngay = _tim_ngay(de_tim, goc.lower(), hom_nay)
    if tu is None:
        return None
    gio = _tim_gio(che) if den_muon else ""
    if not (_XIN.search(con_lai) or (gio if den_muon else _CHU_THE_NGHI.search(kd))):
        return None

    luu_y = []
    if den_muon:
        loai, den = "den_muon", None
    elif "khong luong" in kd:
        loai = "nghi_khong_luong"
    else:
        loai = "nghi_phep"
        if not re.search(r"\bphep\b", kd):
            luu_y.append("Bạn chưa nói rõ loại nghỉ nên mình chọn **Nghỉ phép**; đổi lại nếu muốn nghỉ không lương.")
    if not den_muon:
        m = _SO_NGAY.search(che)
        if den is None and m:
            den = _them_ngay_lam(tu, min(_SO.get(m[1]) or int(m[1]), 30))
        if nua_ngay:
            luu_y.append("Đơn tính theo cả ngày, chưa hỗ trợ nghỉ nửa buổi; hãy ghi rõ buổi nghỉ trong lý do.")
        if bo_ngay:
            luu_y.append("Các ngày không liền nhau thì gửi mỗi đợt một đơn; mình mới điền đợt đầu tiên.")
    ma = _MA_NV.search(kd)
    return {
        "loai": loai,
        "tu_ngay": f"{tu:%d/%m/%Y}",
        "den_ngay": f"{den:%d/%m/%Y}" if den and den != tu else "",
        "gio_den": gio,
        "ly_do": _tim_ly_do(kd, goc, che, (muon if den_muon else nghi).start()),
        "ma": f"NV{ma[1]}" if ma else "",
        "luu_y": luu_y,
    }


def _co_thu(ngay: str) -> str:
    d = datetime.strptime(ngay, "%d/%m/%Y").date()
    return f"{config.THU[d.weekday()]}, {ngay}"


def tom_tat(tt: dict) -> str:
    """Tin nhắn của bot: các trường đã tách, trường còn thiếu và việc cần làm tiếp."""
    thieu = "_chưa có_"
    dong = [f"- **Loại đơn:** {LOAI[tt['loai']]}"]
    if tt["loai"] == "den_muon":
        dong += [f"- **Ngày:** {_co_thu(tt['tu_ngay'])}", f"- **Giờ đến:** {tt['gio_den'] or thieu}"]
    elif tt["den_ngay"]:
        dong += [f"- **Từ ngày:** {_co_thu(tt['tu_ngay'])}", f"- **Đến ngày:** {_co_thu(tt['den_ngay'])}"]
    else:
        dong.append(f"- **Ngày:** {_co_thu(tt['tu_ngay'])}")
    dong.append(f"- **Lý do:** {tt['ly_do'] or thieu}")
    if tt["ma"]:
        dong.append(f"- **Mã nhân viên:** {tt['ma']}")
    kq = "Mình tách được thông tin đơn của bạn:\n\n" + "\n".join(dong)
    if tt["luu_y"]:
        kq += "\n\n" + "\n\n".join(f"⚠️ {x}" for x in tt["luu_y"])
    return kq + ("\n\nMình đã điền sẵn vào tab 📝 Xin nghỉ, **đơn chưa được gửi**. Bạn mở tab đó, kiểm tra lại, "
                 "nhập mã nhân viên + PIN rồi bấm **Gửi đơn** nhé.")
