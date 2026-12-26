"""Tab Tổng quan (dashboard): gom số liệu từ các file dữ liệu sẵn có và vẽ thành HTML.

- `so_lieu` chỉ tính, `ve_html` chỉ vẽ. Mỗi lần mở tab là đọc lại file nên số luôn mới.
- Ai mở app cũng xem được tab này, nên chỉ có số tổng, không có tên nhân viên hay tên công việc.
- Đi muộn và ngày nghỉ lấy từ `cham_cong.bang_cong`, nên khớp với bảng công ở tab Quản trị.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

import cham_cong as cc
import config
import cong_viec as cv
from phong_hop import bay_gio_vn, lich_phong
from xin_nghi import doc_don

KY = (7, 30)          # số ngày xem được, tính cả hôm nay
SAP_DEN_HAN = 7       # việc "sắp đến hạn": hạn trong bấy nhiêu ngày tới

# ---- Tính số liệu ----

def so_lieu(so_ngay: int = 30, bay_gio: datetime | None = None, nv_path: Path = config.NHAN_VIEN_PATH,
            log_path: Path = config.CHAM_CONG_LOG, don_path: Path = config.XIN_NGHI_PATH,
            dat_path: Path = config.DAT_PHONG_PATH, viec_path: Path = config.CONG_VIEC_PATH,
            phong_path: Path = config.PHONG_HOP_PATH) -> dict:
    bay_gio = bay_gio or bay_gio_vn()
    hom_nay = bay_gio.date()
    tu = hom_nay - timedelta(days=so_ngay - 1)
    theo_ngay = {tu + timedelta(days=i): {"dung_gio": 0, "di_muon": 0, "nghi": 0, "hop": 0} for i in range(so_ngay)}

    phut_muon = nghi_phep = nghi_khong_luong = 0
    don = doc_don(don_path)
    for d in cc.bang_cong(cc.doc_luot(log_path), don=[x for x in don if x["trang_thai"] == "da_duyet"]):
        o = theo_ngay.get(datetime.strptime(d[0], "%d/%m/%Y").date())
        if o is None:
            continue
        vao, muon, ghi_chu = d[3], d[6], d[8]
        # Có đơn nghỉ mà vẫn vào ca thì tính là đi làm: mỗi người mỗi ngày chỉ nằm trong một nhóm
        if vao:
            o["di_muon" if muon else "dung_gio"] += 1
            phut_muon += muon or 0
        elif cc.GHI_CHU_NGHI["nghi_phep"] in ghi_chu:
            o["nghi"] += 1
            nghi_phep += 1
        elif cc.GHI_CHU_NGHI["nghi_khong_luong"] in ghi_chu:
            o["nghi"] += 1
            nghi_khong_luong += 1
    for d in doc_don(dat_path):
        o = theo_ngay.get(date.fromisoformat(d["ngay"]))
        if o is not None and d["trang_thai"] == "da_dat":
            o["hop"] += 1

    nv = cc.doc_nhan_vien(nv_path)
    phong_ban = [x.get("phong_ban", "") for x in nv.values()]
    viec = cv.doc_viec(viec_path)
    dang_lam = [v for v in viec if v["trang_thai"] == "dang_lam"]
    gio = f"{bay_gio:%H:%M}"
    phong_hop = []
    for p, ban, trong in lich_phong(hom_nay, dat_path, phong_path):
        dang_hop = any(a <= gio < b for a, b in (x.split("–") for x in ban))
        phong_hop.append({**p, "ban": ban, "trong": trong, "la": "hop" if dang_hop else "trong" if trong else "het"})
    so_qua_han = sum(cv.qua_han(v, hom_nay) for v in dang_lam)
    return {
        "luc": bay_gio, "so_ngay": so_ngay, "tu": tu, "den": hom_nay, "theo_ngay": theo_ngay,
        "nhan_vien": len(nv), "hom_nay_di_lam": theo_ngay[hom_nay]["dung_gio"] + theo_ngay[hom_nay]["di_muon"],
        "hom_nay_nghi": theo_ngay[hom_nay]["nghi"],
        "phong_ban": len({p for p in phong_ban if p}), "theo_phong": Counter(p for p in phong_ban if p), "chua_xep_phong": sum(not p for p in phong_ban),
        "dang_lam": len(dang_lam), "qua_han": so_qua_han, "phong_hop": phong_hop,
        "hoan_thanh": sum(v["trang_thai"] == "hoan_thanh" for v in viec),
        "sap_den_han": sum(hom_nay <= date.fromisoformat(v["han"]) <= hom_nay + timedelta(days=SAP_DEN_HAN)
                           for v in dang_lam),
        "di_muon": sum(o["di_muon"] for o in theo_ngay.values()), "phut_muon": phut_muon,
        "nghi_phep": nghi_phep, "nghi_khong_luong": nghi_khong_luong,
        "don_cho_duyet": sum(d["trang_thai"] == "cho_duyet" for d in don),
    }


# ---- Vẽ HTML ----

TIM, NGOC, SAN_HO, XAM = "#7c5ce6", "#00b5c4", "#fa6f6f", "#c3c9d4"
# (khóa, tên, màu) của biểu đồ đi làm
CHUOI = (("dung_gio", "Đúng giờ", TIM), ("nghi", "Nghỉ", NGOC), ("di_muon", "Đi muộn", SAN_HO))
_HINH = {  # nét vẽ biểu tượng 24x24 trong ô số
    "nguoi": "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM5 20c0-4 3-6 7-6s7 2 7 6",
    "phong": "M5 20V5h9v15M14 10h5v10M3 20h18M8 9h3M8 13h3",
    "viec": "M4 8h16v11H4zM9 8V5h6v3M4 13h16",
    "han": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v5M12 16v.1",
}


def _phan_tram(a: int, tong: int) -> int:
    return round(100 * a / tong) if tong else 0


def _o_so(hinh: str, mau: str, ten: str, so: int, phu: str) -> str:
    return (f'<div class="tq-the tq-so"><span class="tq-hinh" style="background:{mau}"><svg viewBox="0 0 24 24" '
            f'aria-hidden="true"><path d="{_HINH[hinh]}"/></svg></span><div><div class="tq-ten">{ten}</div>'
            f'<div class="tq-gia-tri">{so}</div><div class="tq-phu">{phu}</div></div></div>')


def _the(ten: str, phu: str, noi_dung: str, lop: str = "") -> str:
    return (f'<section class="tq-the {lop}"><h3>{ten}</h3>' + (f'<div class="tq-phu">{phu}</div>' if phu else "")
            + noi_dung + "</section>")


def _buoc(lon_nhat: int) -> int:
    """Khoảng cách vạch chia trục đứng (số nguyên, tối đa 5 vạch)."""
    co = 1
    while True:
        for b in (co, 2 * co, 5 * co):
            if b * 5 >= lon_nhat:
                return b
        co *= 10


def _duong_cong(y: list[float]) -> str:
    """Đường cong mượt qua các điểm (x = 0.5, 1.5…), không vượt quá giá trị hai đầu mỗi đoạn (Fritsch–Carlson)."""
    doc = [b - a for a, b in zip(y, y[1:])]
    m = [doc[0]] + [0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(doc, doc[1:])] + [doc[-1]] if doc else [0]
    d = f"M0.5 {y[0]:.2f}"
    for i in range(len(doc)):
        d += (f"C{i + 0.5 + 1 / 3:.3f} {y[i] + m[i] / 3:.2f} {i + 1.5 - 1 / 3:.3f} {y[i + 1] - m[i + 1] / 3:.2f} "
              f"{i + 1.5} {y[i + 1]:.2f}")
    return d


def _bieu_do(theo_ngay: dict) -> str:
    """Biểu đồ đường đi làm theo ngày; rê chuột hoặc Tab vào một ngày thì hiện số. Kèm bảng số liệu mở ra được."""
    # Cuối tuần không ai đi làm thì bỏ, để đường không tụt về 0 mỗi tuần
    ngay = {d: o for d, o in theo_ngay.items() if d.weekday() < 5 or any(o[k] for k, _, _ in CHUOI)}
    tong = {k: sum(o[k] for o in ngay.values()) for k, _, _ in CHUOI}
    ca = sum(tong.values())
    if not ca:
        return '<div class="tq-trong">Chưa có dữ liệu trong khoảng này.</div>'
    chu_giai = '<div class="tq-chu-giai">' + "".join(
        f'<div><span><i style="background:{mau}"></i>{ten}</span><strong>{_phan_tram(tong[k], ca)}%</strong></div>'
        for k, ten, mau in CHUOI) + "</div>"
    lon_nhat = max(o[k] for o in ngay.values() for k, _, _ in CHUOI)
    buoc = _buoc(lon_nhat)
    dinh = buoc * -(-lon_nhat // buoc)
    vach = "".join(f'<div class="tq-vach{" tq-day" if not v else ""}" style="bottom:{100 * v / dinh:.1f}%">'
                   f"<span>{v}</span></div>" for v in range(0, dinh + 1, buoc))
    n = len(ngay)
    duong = "".join(f'<path d="{_duong_cong([100 - 100 * o[k] / dinh for o in ngay.values()])}" stroke="{mau}"/>'
                    for k, _, mau in CHUOI)
    cot, cach_nhan = [], max(1, round(n / 6))
    for i, (d, o) in enumerate(ngay.items()):
        ten_ngay = f"{config.THU[d.weekday()]} {d:%d/%m}"
        cham = "".join(f'<b style="bottom:{100 * o[k] / dinh:.1f}%;border-color:{mau}"></b>' for k, _, mau in CHUOI)
        so = "".join(f'<span><i style="border-color:{mau}"></i>{ten}<strong>{o[k]}</strong></span>'
                     for k, ten, mau in CHUOI)
        doc = f"{ten_ngay}: " + ", ".join(f"{ten} {o[k]}" for k, ten, _ in CHUOI)
        nhan = f"<em>{d:%d/%m}</em>" if (n - 1 - i) % cach_nhan == 0 else ""
        cot.append(f'<div class="tq-cot" tabindex="0" role="img" aria-label="{doc}">{cham}{nhan}'
                   f'<div class="tq-chu{" tq-ben-trai" if i >= n / 2 else ""}"><u>{ten_ngay}</u>{so}</div></div>')
    dong = "".join(f"<tr><td>{d:%d/%m/%Y}</td>" + "".join(f"<td>{o[k]}</td>" for k, _, _ in CHUOI)
                   + f"<td>{o['hop']}</td></tr>" for d, o in reversed(theo_ngay.items()) if any(o.values()))
    bang = ('<details class="tq-chi-tiet"><summary>Xem bảng số liệu</summary><table><thead><tr><th>Ngày</th>'
            + "".join(f"<th>{ten}</th>" for _, ten, _ in CHUOI)
            + f"<th>Lượt họp</th></tr></thead><tbody>{dong}</tbody></table></details>")
    return (f'{chu_giai}<div class="tq-ve">{vach}<svg viewBox="0 0 {n} 100" preserveAspectRatio="none" aria-hidden="true">'
            f'{duong}</svg><div class="tq-cac-cot">{"".join(cot)}</div></div>{bang}')


def _thanh(phan: list[tuple[str, int, str]], lop: str) -> str:
    """Thanh chia phần theo tỷ lệ, tô sọc chéo như mẫu; phần bằng 0 thì bỏ."""
    doan = "".join(f'<span title="{ten}: {so}" style="flex-grow:{so};background-color:{mau}"></span>'
                   for ten, so, mau in phan if so)
    return f'<div class="tq-thanh {lop}">{doan or "<span></span>"}</div>'


def _dong_phan(phan: list[tuple[str, int, str]]) -> str:
    tong = sum(so for _, so, _ in phan)
    return '<div class="tq-dong">' + "".join(
        f'<div><span><i style="background:{mau}"></i>{ten}</span><b>{so}</b><b>{_phan_tram(so, tong)}%</b></div>'
        for ten, so, mau in phan) + "</div>"


def _phan_phong_ban(s: dict) -> list[tuple[str, int, str]]:
    """Hai phòng đông nhất, các phòng còn lại gộp vào "Phòng khác", rồi người chưa xếp phòng."""
    ds = sorted(s["theo_phong"].items(), key=lambda x: (-x[1], x[0]))
    dau, con = (ds, []) if len(ds) <= 3 else (ds[:2], ds[2:])
    phan = [(escape(ten), so, mau) for (ten, so), mau in zip(dau, (TIM, NGOC, SAN_HO))]
    if con:
        phan.append(("Phòng khác", sum(so for _, so in con), SAN_HO))
    if s["chua_xep_phong"]:
        phan.append(("Chưa xếp phòng", s["chua_xep_phong"], XAM))
    return phan


def _nua_vong(phan: list[tuple[str, int, str]], so_giua: int, chu: str) -> str:
    """Biểu đồ nửa vòng tròn; chiều dài cung chuẩn hóa thành 100."""
    tong, qua, cung = sum(so for _, so, _ in phan), 0.0, ""
    khe = 1.5 if len(phan) > 1 else 0
    for ten, so, mau in phan:
        dai = 100 * so / tong
        cung += (f'<path d="M12 62A50 50 0 0 1 112 62" pathLength="100" stroke="{mau}" '
                 f'stroke-dasharray="{max(dai - khe, .5):.2f} 200" stroke-dashoffset="{-qua:.2f}"><title>{ten}: {so}</title></path>')
        qua += dai
    return (f'<div class="tq-vong"><svg viewBox="0 0 124 66" role="img" aria-label="{so_giua} {chu}">'
            f'<path d="M12 62A50 50 0 0 1 112 62" stroke="#e3e7ee"/>{cung}</svg><div><strong>{so_giua}</strong>{chu}</div></div>')


_NHAN_PHONG = {"hop": "Đang họp", "trong": "Đang trống", "het": "Kín cả ngày"}


def _bang_phong(s: dict) -> str:
    dong = "".join(
        f'<tr><td><strong>{escape(p["ten"])}</strong><small>{escape(p["thiet_bi"] or "")}</small></td>'
        f'<td>{p["suc_chua"]} người</td><td>{", ".join(p["ban"]) or "–"}</td><td>{", ".join(p["trong"]) or "–"}</td>'
        f'<td><span class="tq-nhan tq-nhan-{p["la"]}">{_NHAN_PHONG[p["la"]]}</span></td></tr>' for p in s["phong_hop"])
    return ('<div class="tq-cuon"><table><thead><tr><th>Phòng</th><th>Sức chứa</th><th>Đã đặt</th><th>Còn trống</th>'
            f"<th>Hiện tại</th></tr></thead><tbody>{dong}</tbody></table></div>")


def ve_html(s: dict) -> str:
    khoang = f"{s['tu']:%d/%m} – {s['den']:%d/%m/%Y}"
    chua_xep = f"{s['chua_xep_phong']} người chưa xếp phòng" if s["chua_xep_phong"] else "Mọi người đã xếp phòng"
    o_so = [
        _o_so("nguoi", TIM, "Tổng số nhân viên", s["nhan_vien"],
              f"Hôm nay: {s['hom_nay_di_lam']} đã vào ca, {s['hom_nay_nghi']} nghỉ"),
        _o_so("phong", NGOC, "Phòng ban", s["phong_ban"], chua_xep),
        _o_so("viec", TIM, "Việc đang thực hiện", s["dang_lam"], f"{s['sap_den_han']} việc đến hạn trong {SAP_DEN_HAN} ngày"),
        _o_so("han", SAN_HO, "Việc quá hạn", s["qua_han"], "⚠ Cần xử lý" if s["qua_han"] else "Không có việc trễ hạn"),
    ]
    nghi = [("Nghỉ phép", s["nghi_phep"], TIM), ("Không lương", s["nghi_khong_luong"], NGOC)]
    viec = [("Đang làm, còn hạn", s["dang_lam"] - s["qua_han"], TIM), ("Hoàn thành", s["hoan_thanh"], NGOC),
            ("Quá hạn", s["qua_han"], SAN_HO)]
    phong_ban = _phan_phong_ban(s)
    so_hop = sum(o["hop"] for o in s["theo_ngay"].values())
    trai = (_the("Hoạt động công ty", f"Số nhân viên theo ngày · {khoang}", _bieu_do(s["theo_ngay"]))
            + _the("Phòng họp hôm nay", f"{so_hop} lượt họp trong {s['so_ngay']} ngày qua", _bang_phong(s)))
    phai = (_the("Nghỉ phép và đi muộn", khoang,
                 '<div class="tq-doi">' + "".join(f"<div>{ten}<strong>{so} ngày</strong></div>" for ten, so, _ in nghi)
                 + "</div>" + _thanh(nghi, "tq-day-cao")
                 + f'<div class="tq-nhan-manh"><strong>{s["di_muon"]}</strong> lượt đi muộn</div>'
                   f'<div class="tq-phu">Tổng {s["phut_muon"]} phút</div>'
                   f'<div class="tq-nhan-manh"><strong>{s["don_cho_duyet"]}</strong> đơn chờ duyệt</div>'
                   '<div class="tq-phu">Hiện tại, mọi loại đơn</div>')
            + _the("Nhân viên theo phòng ban", "",
                   (_nua_vong(phong_ban, s["nhan_vien"], "nhân viên") + _dong_phan(phong_ban)) if phong_ban
                   else '<div class="tq-trong">Chưa có nhân viên.</div>')
            + _the("Trạng thái công việc", f"Tổng {sum(so for _, so, _ in viec)} việc, không tính việc đã hủy",
                   _thanh(viec, "tq-day-mong") + _dong_phan(viec)))
    return (f'<div class="tq"><div class="tq-hang-so">{"".join(o_so)}</div><div class="tq-cot-trai">{trai}</div><div class="tq-cot-phai">{phai}'
            f'<div class="tq-phu tq-luc">Cập nhật lúc {s["luc"]:%H:%M %d/%m/%Y}</div></div></div>')


CSS = """
#the-tong-quan { gap: 14px !important; }
#tq-loc { align-items: center !important; gap: 10px !important; }
#tq-loc > :first-child { flex: 1 1 240px !important; }
#tq-loc .dau-the .ten { font-size: 22px; font-weight: 600; }
#tq-loc .dau-the .phu { font-size: 13px; color: #5f6675; }
#tq-ky { border: none !important; background: transparent !important; padding: 0 !important; }
#tq-ky .wrap { gap: 8px !important; flex-wrap: nowrap; }
#tq-ky input { position: absolute; opacity: 0; }
#tq-ky label, #tq-moi { border: 1px solid #b9c0cd !important; border-radius: 999px !important; padding: 7px 16px !important;
                        font-size: 13px !important; font-weight: 500 !important; background: transparent !important;
                        box-shadow: none !important; white-space: nowrap; }
#tq-ky label span { margin: 0 !important; }
#tq-ky label:has(input:checked) { background: #fff !important; border-color: #7c5ce6 !important; color: #6a48d8 !important; }
#tq-ky label:has(input:focus-visible) { outline: 2px solid #7c5ce6; }

.tq { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 14px; align-items: start; color: #1b1d2a; }
.tq-cot-trai, .tq-cot-phai { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.tq-hang-so { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.tq-the { background: #fff; border-radius: 18px; padding: 20px; min-width: 0; }
.tq-the h3 { font-size: 17px !important; font-weight: 600 !important; margin: 0 0 2px !important; color: #1b1d2a; }
.tq-phu { font-size: 12.5px; color: #5f6675; }
.tq strong { color: inherit; font-weight: 600; }
.tq i { display: inline-block; width: 8px; height: 13px; border-radius: 3px; margin-right: 8px; vertical-align: -2px; flex: none; }
.tq-so { display: flex; gap: 12px; padding: 18px; }
.tq-hinh { flex: none; width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; }
.tq-hinh svg { width: 18px; fill: none; stroke: #fff; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }
.tq-ten { font-size: 13px; color: #5f6675; }
.tq-gia-tri { font-size: 30px; font-weight: 600; line-height: 1.25; }
.tq-trong { padding: 32px 0; text-align: center; color: #5f6675; font-size: 13px; }

.tq-chu-giai { display: flex; flex-wrap: wrap; gap: 12px 44px; margin-top: 16px; font-size: 13px; color: #5f6675; }
.tq-chu-giai strong { display: block; font-size: 20px; color: #1b1d2a; }
.tq-ve { position: relative; height: 210px; margin: 26px 4px 34px 26px; }
.tq-ve > svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.tq-ve > svg path { fill: none; stroke-width: 2px; stroke-linecap: round; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
.tq-vach { position: absolute; left: 0; right: 0; border-top: 1px dashed #cfd5df; }
.tq-day { border-top: 1px solid #aab2c0; }
.tq-vach span { position: absolute; left: -26px; top: -8px; width: 16px; text-align: right; font-size: 11px;
                line-height: 16px; color: #5f6675; font-variant-numeric: tabular-nums; }
.tq-cac-cot { position: absolute; inset: 0; display: flex; }
.tq-cot { position: relative; flex: 1 1 0; min-width: 0; outline: none; }
.tq-cot::before { content: ""; position: absolute; inset: 0; width: 10px; left: calc(50% - 5px); opacity: 0;
                  background: linear-gradient(#c9f3f5, #a48df0 55%, #fcdcdc); }
.tq-cot b { display: none; position: absolute; left: calc(50% - 5px); width: 10px; height: 10px; margin-bottom: -5px;
            border: 2px solid; border-radius: 50%; background: #fff; }
.tq-cot:hover::before, .tq-cot:focus::before { opacity: 1; }
.tq-cot:hover b, .tq-cot:focus b { display: block; }
.tq-cot em { position: absolute; top: 100%; left: 50%; transform: translateX(-50%); margin-top: 8px; font-style: normal;
             font-size: 11px; color: #5f6675; white-space: nowrap; }
.tq-chu { display: none; position: absolute; top: 8px; left: calc(50% + 12px); z-index: 5; flex-direction: column; gap: 4px;
          min-width: 130px; padding: 10px 14px; border-radius: 12px; background: #15172b; color: #fff; font-size: 12.5px;
          white-space: nowrap; pointer-events: none; }
.tq-ben-trai { left: auto; right: calc(50% + 12px); }
.tq-chu u { color: #fff !important; text-decoration: none; font-size: 13px; margin-bottom: 2px; }
.tq-chu span { display: flex; align-items: center; color: #fff; }
.tq-chu span strong { margin-left: auto; padding-left: 16px; }
.tq-chu i { width: 9px; height: 9px; border: 2px solid; border-radius: 50%; background: transparent; }
.tq-cot:hover .tq-chu, .tq-cot:focus .tq-chu { display: flex; }
.tq-chi-tiet summary { cursor: pointer; font-size: 12.5px; color: #5f6675; }

.tq-cuon { overflow-x: auto; margin-top: 10px; }
.tq table { width: 100%; border: none !important; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; margin: 0; }
.tq th, .tq td { text-align: left; padding: 10px 12px 10px 0; border: none; border-bottom: 1px solid #e9ecf2; vertical-align: top; }
.tq th { font-weight: 600; white-space: nowrap; color: #1b1d2a; }
.tq thead, .tq tbody, .tq tr { border: none !important; }
.tq tr:last-child td { border-bottom: none; }
.tq td small { display: block; font-size: 11.5px; color: #5f6675; }
.tq td:first-child { min-width: 96px; } .tq td:nth-child(n+3) { white-space: nowrap; }
.tq-nhan { display: inline-block; padding: 3px 11px; border-radius: 999px; font-size: 12px; white-space: nowrap; color: #fff; }
.tq-nhan-hop { background: #c93d3d; } .tq-nhan-trong { background: #0a7f46; } .tq-nhan-het { background: #5f6675; }

.tq-thanh { display: flex; gap: 3px; margin-top: 12px; }
.tq-thanh span { flex: 1 1 0; min-width: 6px; background-color: #e3e7ee;
                 background-image: repeating-linear-gradient(135deg, rgba(255,255,255,.22) 0 2px, transparent 2px 7px); }
.tq-day-cao span { height: 34px; border-radius: 10px; }
.tq-day-mong span { height: 9px; border-radius: 3px; }
.tq-doi { display: flex; justify-content: space-between; margin-top: 14px; font-size: 12.5px; color: #5f6675; }
.tq-doi strong { display: block; font-size: 14px; color: #1b1d2a; }
.tq-nhan-manh { margin-top: 14px; font-size: 13.5px; }
.tq-nhan-manh strong { font-size: 20px; }
.tq-vong { position: relative; width: 190px; margin: 14px auto 6px; text-align: center; }
.tq-vong svg { display: block; width: 100%; }
.tq-vong path { fill: none; stroke-width: 11; }
.tq-vong > div { position: absolute; left: 0; right: 0; bottom: 0; font-size: 12.5px; color: #5f6675; line-height: 1.3; }
.tq-vong strong { display: block; font-size: 22px; color: #1b1d2a; }
.tq-dong { margin-top: 12px; font-size: 13px; }
.tq-dong > div { display: grid; grid-template-columns: minmax(0, 1fr) 34px 44px; padding: 6px 0; }
.tq-dong b { font-weight: 500; text-align: right; }
.tq-luc { text-align: right; }
@media (max-width: 1100px) { .tq { grid-template-columns: minmax(0, 1fr); }
  .tq-cot-phai { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); } }
@media (max-width: 1100px) { .tq-hang-so { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 600px) { .tq-hang-so { gap: 10px; }
  .tq-so { flex-direction: column; padding: 14px; } .tq-the { padding: 16px; } .tq-chu-giai { gap: 12px 24px; } }
"""
