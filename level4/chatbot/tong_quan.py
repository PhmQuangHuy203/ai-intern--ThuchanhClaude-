"""Tab Tổng quan (dashboard): gom số liệu từ các file dữ liệu sẵn có và vẽ thành HTML.

- `so_lieu` chỉ tính, `ve_html` chỉ vẽ. Mỗi lần mở tab là đọc lại file nên số luôn mới.
- Ai mở app cũng xem được tab này, nên chỉ có số tổng, không có tên nhân viên hay tên công việc.
- Đi muộn và ngày nghỉ lấy từ `cham_cong.bang_cong`, nên khớp với bảng công ở tab Quản trị.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import cham_cong as cc
import config
import cong_viec as cv
from phong_hop import bay_gio_vn
from xin_nghi import doc_don

KY = (7, 30)          # số ngày xem được, tính cả hôm nay
SAP_DEN_HAN = 7       # việc "sắp đến hạn": hạn trong bấy nhiêu ngày tới
CAO = 170             # chiều cao vùng vẽ của biểu đồ (px)
# (khóa, tên, màu). Màu và thứ tự theo bảng màu đã kiểm tra cho người mù màu, không đổi chỗ tùy ý.
CHUOI_DI_LAM = (("dung_gio", "Đúng giờ", "#257de0"), ("di_muon", "Đi muộn", "#f47230"), ("nghi", "Nghỉ", "#00b894"))
CHUOI_HOP = (("hop", "Lượt họp", "#257de0"),)


# ---- Tính số liệu ----

def so_lieu(so_ngay: int = 30, bay_gio: datetime | None = None, nv_path: Path = config.NHAN_VIEN_PATH,
            log_path: Path = config.CHAM_CONG_LOG, don_path: Path = config.XIN_NGHI_PATH,
            dat_path: Path = config.DAT_PHONG_PATH, viec_path: Path = config.CONG_VIEC_PATH) -> dict:
    hom_nay = (bay_gio or bay_gio_vn()).date()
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
    dang_lam = [v for v in cv.doc_viec(viec_path) if v["trang_thai"] == "dang_lam"]
    so_qua_han = sum(cv.qua_han(v, hom_nay) for v in dang_lam)
    return {
        "luc": bay_gio or bay_gio_vn(), "so_ngay": so_ngay, "tu": tu, "den": hom_nay, "theo_ngay": theo_ngay,
        "nhan_vien": len(nv), "hom_nay_di_lam": theo_ngay[hom_nay]["dung_gio"] + theo_ngay[hom_nay]["di_muon"],
        "hom_nay_nghi": theo_ngay[hom_nay]["nghi"],
        "phong_ban": len({p.casefold() for p in phong_ban if p}), "chua_xep_phong": sum(not p for p in phong_ban),
        "dang_lam": len(dang_lam), "qua_han": so_qua_han,
        "sap_den_han": sum(hom_nay <= date.fromisoformat(v["han"]) <= hom_nay + timedelta(days=SAP_DEN_HAN)
                           for v in dang_lam),
        "di_muon": sum(o["di_muon"] for o in theo_ngay.values()), "phut_muon": phut_muon,
        "nghi_phep": nghi_phep, "nghi_khong_luong": nghi_khong_luong,
        "don_cho_duyet": sum(d["trang_thai"] == "cho_duyet" for d in don),
    }


# ---- Vẽ HTML ----

def _the_so(ten: str, so, phu: str, canh_bao: bool = False) -> str:
    dau = '<span class="tq-canh-bao" aria-hidden="true">⚠</span> ' if canh_bao else ""
    return (f'<div class="tq-so{" tq-xau" if canh_bao else ""}"><div class="tq-ten">{ten}</div>'
            f'<div class="tq-gia-tri">{dau}{so}</div><div class="tq-phu">{phu}</div></div>')


def _buoc(lon_nhat: int) -> int:
    """Khoảng cách vạch chia trục đứng (số nguyên, tối đa 5 vạch)."""
    co = 1
    while True:
        for b in (co, 2 * co, 5 * co):
            if b * 5 >= lon_nhat:
                return b
        co *= 10


def _bieu_do(ten: str, phu: str, chuoi: tuple, theo_ngay: dict) -> str:
    """Biểu đồ cột chồng theo ngày; rê chuột hoặc Tab vào cột thì hiện số. Kèm bảng số liệu mở ra được."""
    tong = {d: sum(o[k] for k, _, _ in chuoi) for d, o in theo_ngay.items()}
    dau = f'<div class="tq-bd"><div class="tq-bd-ten">{ten}</div><div class="tq-phu">{phu}</div>'
    if not any(tong.values()):
        return dau + '<div class="tq-trong">Chưa có dữ liệu trong khoảng này.</div></div>'
    buoc = _buoc(max(tong.values()))
    dinh = buoc * -(-max(tong.values()) // buoc)
    if len(chuoi) > 1:
        dau += '<div class="tq-chu-giai">' + "".join(
            f'<span><i style="background:{mau}"></i>{t}</span>' for _, t, mau in chuoi) + "</div>"
    vach = "".join(f'<div class="tq-vach{" tq-day" if not v else ""}" style="bottom:{v / dinh * CAO:.1f}px">'
                   f"<span>{v}</span></div>" for v in range(0, dinh + 1, buoc))
    n, cot = len(theo_ngay), []
    cach_nhan = max(1, round(n / 5))
    for i, (d, o) in enumerate(theo_ngay.items()):
        doan = "".join(f'<b style="height:{o[k] / dinh * CAO - 2:.1f}px;background:{mau}"></b>'
                       for k, _, mau in chuoi if o[k])
        so = "".join(f'<span><i style="background:{mau}"></i>{t}: <strong>{o[k]}</strong></span>'
                     for k, t, mau in chuoi)
        ngay = f"{config.THU[d.weekday()]} {d:%d/%m}"
        doc = f"{ngay}: " + ", ".join(f"{t} {o[k]}" for k, t, _ in chuoi)
        # Nhãn trục ngang thưa dần theo số ngày, luôn có hôm nay (cột cuối)
        nhan = f"<em>{d:%d/%m}</em>" if (n - 1 - i) % cach_nhan == 0 else ""
        ben = " tq-trai" if i < n / 3 else (" tq-phai" if i >= n * 2 / 3 else "")
        cot.append(f'<div class="tq-cot" tabindex="0" role="img" aria-label="{doc}"><div class="tq-chong">{doan}</div>'
                   f'{nhan}<div class="tq-chu{ben}"><u>{ngay}</u>{so}</div></div>')
    dong = "".join(f"<tr><td>{d:%d/%m/%Y}</td>" + "".join(f"<td>{o[k]}</td>" for k, _, _ in chuoi) + "</tr>"
                   for d, o in reversed(theo_ngay.items()) if tong[d])
    bang = ('<details class="tq-bang"><summary>Xem bảng số liệu</summary><table><thead><tr><th>Ngày</th>'
            + "".join(f"<th>{t}</th>" for _, t, _ in chuoi) + f"</tr></thead><tbody>{dong}</tbody></table></details>")
    return (f'{dau}<div class="tq-ve" style="height:{CAO}px">{vach}<div class="tq-cac-cot">{"".join(cot)}</div></div>'
            f"{bang}</div>")


def ve_html(s: dict) -> str:
    chua_xep = f"{s['chua_xep_phong']} người chưa xếp phòng" if s["chua_xep_phong"] else "Mọi người đã xếp phòng"
    khoang = f"{s['tu']:%d/%m} – {s['den']:%d/%m/%Y}"
    hien_tai = [
        _the_so("Tổng số nhân viên", s["nhan_vien"], f"Hôm nay: {s['hom_nay_di_lam']} đã vào ca, {s['hom_nay_nghi']} nghỉ"),
        _the_so("Phòng ban", s["phong_ban"], chua_xep),
        _the_so("Công việc đang thực hiện", s["dang_lam"], f"{s['sap_den_han']} việc đến hạn trong {SAP_DEN_HAN} ngày tới"),
        _the_so("Công việc quá hạn", s["qua_han"], "Cần xử lý" if s["qua_han"] else "Không có việc trễ hạn",
                canh_bao=s["qua_han"] > 0),
    ]
    trong_ky = [
        _the_so("Lượt đi muộn", s["di_muon"], f"Tổng {s['phut_muon']} phút"),
        _the_so("Ngày nghỉ phép", s["nghi_phep"], "Đơn đã duyệt"),
        _the_so("Ngày nghỉ không lương", s["nghi_khong_luong"], "Đơn đã duyệt"),
        _the_so("Đơn chờ duyệt", s["don_cho_duyet"], "Hiện tại, mọi loại đơn"),
    ]
    return (f'<div class="tq"><div class="muc">Hiện tại</div><div class="tq-luoi">{"".join(hien_tai)}</div>'
            f'<div class="muc">Nghỉ phép và đi muộn · {khoang}</div><div class="tq-luoi">{"".join(trong_ky)}</div>'
            f'<div class="muc">Hoạt động công ty · {khoang}</div>'
            + _bieu_do("Đi làm theo ngày", "Số nhân viên đã chấm công hoặc có đơn nghỉ được duyệt",
                       CHUOI_DI_LAM, s["theo_ngay"])
            + _bieu_do("Họp theo ngày", "Số lượt đặt phòng họp, không tính lượt đã hủy", CHUOI_HOP, s["theo_ngay"])
            + f'<div class="tq-phu">Cập nhật lúc {s["luc"]:%H:%M %d/%m/%Y}</div></div>')


CSS = """
.tq { display: flex; flex-direction: column; gap: 14px; color: #1f2d3a; }
.tq .muc { margin: 6px 0 -4px; }
.tq-luoi { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.tq-so, .tq-bd { border: 1px solid #e4ebf0; border-radius: 16px; padding: 14px 16px; background: #fff; }
.tq-ten { font-size: 13px; color: #5b6b78; }
.tq-gia-tri { font-size: 30px; font-weight: 650; line-height: 1.25; }
.tq-phu { font-size: 12.5px; color: #5b6b78; }
.tq-xau { border-color: #dc3c3d; }
.tq-canh-bao { color: #dc3c3d; font-size: 22px; }
.tq-bd-ten { font-weight: 600; font-size: 15px; }
.tq-trong { padding: 32px 0; text-align: center; color: #5b6b78; font-size: 13px; }
.tq-chu-giai { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 8px; font-size: 12.5px; color: #5b6b78; }
.tq i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; }
.tq-ve { position: relative; margin: 18px 0 30px 26px; }
.tq-vach { position: absolute; left: 0; right: 0; border-top: 1px solid #e7e7e7; }
.tq-day { border-color: #c2c2c2; }
.tq-vach span { position: absolute; left: -26px; top: -8px; width: 18px; text-align: right; font-size: 11px;
                line-height: 16px; color: #5b6b78; font-variant-numeric: tabular-nums; }
.tq-cac-cot { position: absolute; inset: 0; display: flex; }
.tq-cot { position: relative; flex: 1 1 0; min-width: 0; height: 100%; display: flex; justify-content: center;
          align-items: flex-end; border-radius: 6px; outline: none; }
.tq-cot:hover, .tq-cot:focus { background: rgba(31, 45, 58, .06); }
.tq-chong { width: 62%; max-width: 24px; display: flex; flex-direction: column-reverse; gap: 2px; }
.tq-chong b { display: block; }
.tq-chong b:last-child { border-radius: 4px 4px 0 0; }
.tq-cot em { position: absolute; top: 100%; margin-top: 6px; font-style: normal; font-size: 11px; color: #5b6b78;
             white-space: nowrap; }
.tq-chu { display: none; position: absolute; bottom: 60%; left: 50%; transform: translateX(-50%); z-index: 5;
          flex-direction: column; gap: 3px; padding: 8px 12px; background: #fff; border: 1px solid #e4ebf0;
          border-radius: 10px; box-shadow: 0 6px 20px rgba(20, 60, 80, .16); font-size: 12.5px; white-space: nowrap;
          pointer-events: none; }
.tq-chu u { text-decoration: none; font-weight: 600; }
.tq-trai { left: 0; transform: none; }
.tq-phai { left: auto; right: 0; transform: none; }
.tq-cot:hover .tq-chu, .tq-cot:focus .tq-chu { display: flex; }
.tq-bang summary { cursor: pointer; font-size: 12.5px; color: #5b6b78; }
.tq-bang table { width: 100%; margin-top: 8px; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.tq-bang th, .tq-bang td { text-align: left; padding: 6px 10px; border-bottom: 1px solid #e4ebf0; }
@media (max-width: 700px) { .tq-luoi { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
"""
