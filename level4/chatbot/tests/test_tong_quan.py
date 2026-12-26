"""Test cong_viec.py, tong_quan.py và phòng ban của nhân viên."""
import json
from datetime import date, datetime

import pytest

import cham_cong as cc
import config
import cong_viec as cv
import tong_quan as tq

BAY_GIO = datetime(2026, 12, 18, 10, 0)  # thứ Sáu
HOM_NAY = BAY_GIO.date()


@pytest.fixture
def p(tmp_path):
    nv = tmp_path / "nv.json"
    assert cc.luu_nhan_vien("NV001", "Nguyễn Văn A", "1234", nv, "Kỹ thuật")[0]
    assert cc.luu_nhan_vien("NV002", "Trần Thị B", "1234", nv, "  kỹ  THUẬT ")[0]
    assert cc.luu_nhan_vien("NV003", "Lê Văn C", "1234", nv)[0]
    return {"nv_path": nv, "log_path": tmp_path / "cc.csv", "don_path": tmp_path / "don.json",
            "dat_path": tmp_path / "dat.json", "viec_path": tmp_path / "viec.json"}


def _so(p, so_ngay=7):
    return tq.so_lieu(so_ngay, BAY_GIO, **p)


def _cham(p, ma, luc):
    cc._ghi_luot(p["log_path"], {"ma": ma, "ten": ma}, "vao", datetime.fromisoformat(luc).replace(tzinfo=config.GIO_VN))


def _don(ma, loai, tu, den, trang_thai="da_duyet"):
    return {"ma": ma, "ten": ma, "loai": loai, "tu_ngay": tu, "den_ngay": den, "gio_den": "", "trang_thai": trang_thai}


# ---- phòng ban ----
def test_phong_ban_gop_ten_khac_hoa_thuong(p):
    assert {nv.get("phong_ban") for nv in cc.doc_nhan_vien(p["nv_path"]).values()} == {"Kỹ thuật", ""}
    s = _so(p)
    assert (s["nhan_vien"], s["phong_ban"], s["chua_xep_phong"]) == (3, 1, 1)


def test_sua_nhan_vien_de_trong_phong_ban_thi_giu(p):
    assert cc.luu_nhan_vien("NV001", "Tên mới", "", p["nv_path"])[0]
    assert cc.doc_nhan_vien(p["nv_path"])["NV001"]["phong_ban"] == "Kỹ thuật"


def test_nhan_vien_cu_chua_co_truong_phong_ban(p):
    p["nv_path"].write_text(json.dumps({"NV009": {"ten": "Cũ", "pin": "x"}}), encoding="utf-8")
    assert cc.bang_nhan_vien(p["nv_path"]) == [["NV009", "Cũ", ""]]
    assert _so(p)["chua_xep_phong"] == 1


# ---- công việc ----
def _giao(p, ten="Viết báo cáo", ma="nv001", han="20/12/2026"):
    return cv.them_viec(ten, ma, han, p["nv_path"], p["viec_path"], HOM_NAY)


@pytest.mark.parametrize("doi", [{"ten": " "}, {"ma": ""}, {"ma": "NV999"}, {"han": "mai"}, {"ten": "a" * 201}])
def test_giao_viec_tu_choi_du_lieu_sai(p, doi):
    assert not _giao(p, **doi)[0]
    assert cv.doc_viec(p["viec_path"]) == []


def test_dem_viec_dang_lam_va_qua_han(p):
    for han in ("17/12/2026", "18/12/2026", "25/12/2026", "26/12/2026"):
        assert _giao(p, han=han)[0]
    s = _so(p)  # hạn đúng hôm nay chưa phải quá hạn
    assert (s["dang_lam"], s["qua_han"], s["sap_den_han"]) == (4, 1, 2)
    assert cv.bang_viec(path=p["viec_path"], hom_nay=HOM_NAY)[0][5] == "⚠️ Quá hạn"
    assert cv.doi_trang_thai("#1", "hoan_thanh", p["viec_path"])[0]
    assert cv.doi_trang_thai(2, "da_huy", p["viec_path"])[0]
    s = _so(p)
    assert (s["dang_lam"], s["qua_han"]) == (2, 0)
    assert len(cv.bang_viec(True, p["viec_path"], HOM_NAY)) == 2
    assert len(cv.bang_viec(False, p["viec_path"], HOM_NAY)) == 4
    assert cv.doi_trang_thai(1, "dang_lam", p["viec_path"])[0]  # mở lại
    assert _so(p)["qua_han"] == 1


def test_doi_trang_thai_ma_sai(p):
    _giao(p)
    for ma in ("", "abc", 99):
        assert not cv.doi_trang_thai(ma, "hoan_thanh", p["viec_path"])[0]
    assert not cv.doi_trang_thai(1, "dang_lam", p["viec_path"])[0]


# ---- nghỉ, đi muộn ----
def test_dem_nghi_va_di_muon_trong_ky(p):
    _cham(p, "NV001", "2026-12-18T08:30")
    _cham(p, "NV002", "2026-12-18T09:00")
    _cham(p, "NV001", "2026-12-11T10:00")  # ngoài 7 ngày
    p["don_path"].write_text(json.dumps([
        _don("NV003", "nghi_phep", "2026-12-17", "2026-12-22"),       # trong kỳ chỉ có 17 và 18
        _don("NV002", "nghi_khong_luong", "2026-12-16", "2026-12-16"),
        _don("NV001", "nghi_phep", "2026-12-15", "2026-12-15", "cho_duyet"),
        _don("NV001", "nghi_phep", "2026-12-18", "2026-12-18"),       # có đơn nhưng vẫn đi làm
    ]), encoding="utf-8")
    s = _so(p)
    assert (s["di_muon"], s["phut_muon"], s["nghi_phep"], s["nghi_khong_luong"], s["don_cho_duyet"]) == (1, 30, 2, 1, 1)
    assert (s["hom_nay_di_lam"], s["hom_nay_nghi"]) == (2, 1)
    assert s["theo_ngay"][date(2026, 12, 18)] == {"dung_gio": 1, "di_muon": 1, "nghi": 1, "hop": 0}
    assert _so(p, 30)["di_muon"] == 2


def test_dem_hop_bo_luot_da_huy(p):
    p["dat_path"].write_text(json.dumps([{"ngay": "2026-12-18", "phong": "x", "gio_bd": "09:00", "gio_kt": "10:00", "trang_thai": t} for t in ("da_dat", "da_huy")]))
    assert _so(p)["theo_ngay"][HOM_NAY]["hop"] == 1


# ---- vẽ ----
def test_ve_khi_chua_co_du_lieu(tmp_path):
    s = tq.so_lieu(30, BAY_GIO, *(tmp_path / x for x in ("a.json", "b.csv", "c.json", "d.json", "e.json")))
    assert s["nhan_vien"] == 0 and len(s["theo_ngay"]) == 30
    html = tq.ve_html(s)
    assert "Chưa có dữ liệu" in html and "Chưa có nhân viên" in html


def test_ve_khong_lo_ten(p):
    _giao(p, ten="Việc bí mật", han="01/12/2026")
    _cham(p, "NV001", "2026-12-18T09:00")
    html = tq.ve_html(_so(p))
    assert "Cần xử lý" in html and "tq-cot" in html
    for kin in ("Việc bí mật", "Nguyễn Văn A", "NV001"):
        assert kin not in html


def test_ten_phong_ban_duoc_thoat_html(p):
    assert cc.luu_nhan_vien("NV003", "C", "", p["nv_path"], "<script>x</script>")[0]
    html = tq.ve_html(_so(p))
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_gop_phong_ban_khi_nhieu_hon_ba(p):
    s = {"theo_phong": {"A": 5, "B": 4, "C": 2, "D": 1}, "chua_xep_phong": 3}
    assert [(ten, so) for ten, so, _ in tq._phan_phong_ban(s)] == \
        [("A", 5), ("B", 4), ("Phòng khác", 3), ("Chưa xếp phòng", 3)]


@pytest.mark.parametrize("gio, mong", [("09:30", "hop"), ("10:00", "trong")])
def test_trang_thai_phong_hop_luc_nay(p, gio, mong):
    ma = json.loads(config.PHONG_HOP_PATH.read_text(encoding="utf-8"))[0]["ma"]
    p["dat_path"].write_text(json.dumps([{"ngay": "2026-12-18", "phong": ma, "gio_bd": "09:00", "gio_kt": "10:00",
                                          "trang_thai": "da_dat"}]))
    s = tq.so_lieu(7, datetime.fromisoformat(f"2026-12-18T{gio}"), **p)
    assert next(x["la"] for x in s["phong_hop"] if x["ma"] == ma) == mong


def test_duong_cong_khong_vuot_qua_diem():
    import re
    y = [0, 3, 3, 1, 6]
    so = [float(x) for x in re.findall(r"-?[\d.]+", tq._duong_cong(y))][1::2]
    assert min(so) >= 0 and max(so) <= 6


@pytest.mark.parametrize("n, mong", [(1, 1), (5, 1), (6, 2), (11, 5), (26, 10), (120, 50)])
def test_buoc_truc_dung(n, mong):
    assert tq._buoc(n) == mong
