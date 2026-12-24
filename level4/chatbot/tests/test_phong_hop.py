"""Test phong_hop.py: đặt phòng, chống trùng giờ, tự chọn phòng, hủy, lịch trong ngày."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time

import pytest

import cham_cong as cc
import phong_hop as ph

BAY_GIO = datetime(2026, 12, 24, 9, 0)  # thứ Năm
MAI = "25/12/2026"


@pytest.fixture
def p(tmp_path):
    cc._sai_pin.clear()
    nv, phong = tmp_path / "nv.json", tmp_path / "phong.json"
    assert cc.luu_nhan_vien("NV001", "Nguyễn Văn A", "1234", nv)[0]
    assert cc.luu_nhan_vien("NV002", "Trần Thị B", "5678", nv)[0]
    phong.write_text(json.dumps([
        {"ma": "lon", "ten": "Phòng Lớn", "suc_chua": 20, "thiet_bi": "màn hình"},
        {"ma": "nho", "ten": "Phòng Nhỏ", "suc_chua": 4, "thiet_bi": ""}]), encoding="utf-8")
    yield {"nv_path": nv, "path": tmp_path / "dat.json", "phong_path": phong}
    cc._sai_pin.clear()


def _dat(p, bd="14:00", kt="15:00", phong="", so=3, ngay=MAI, ma="NV001", pin="1234", nd="họp dự án"):
    return ph.dat_phong(ma, pin, phong, ngay, bd, kt, so, nd, **p, bay_gio=BAY_GIO)


def test_tu_chon_phong_nho_nhat_du_cho(p):
    assert "Phòng Nhỏ" in _dat(p)[2]
    assert "Phòng Lớn" in _dat(p, so=5, ma="NV002", pin="5678")[2]
    assert [d["phong"] for d in ph.doc_dat(p["path"])] == ["nho", "lon"]


@pytest.mark.parametrize("bd, kt, duoc", [
    ("14:30", "15:30", False), ("13:00", "16:00", False), ("14:15", "14:45", False), ("14:00", "15:00", False),
    ("15:00", "16:00", True), ("13:00", "14:00", True),
])
def test_trung_gio_cung_phong(p, bd, kt, duoc):
    assert _dat(p, phong="nho")[1]
    _, ok, tb = _dat(p, bd, kt, phong="nho", ma="NV002", pin="5678")
    assert ok is duoc
    assert duoc or ("đã có người đặt" in tb and "Phòng Lớn" in tb)


def test_het_phong(p):
    _dat(p, so=10)
    _, ok, tb = _dat(p, so=10, ma="NV002", pin="5678")
    assert not ok and "Không còn phòng" in tb


def test_mot_nguoi_khong_giu_hai_phong(p):
    _dat(p)
    _, ok, tb = _dat(p, "14:30", "15:30", phong="lon")
    assert not ok and "#1" in tb


@pytest.mark.parametrize("sua, loi", [
    ({"ngay": "24-12"}, "Ngày"), ({"bd": "abc"}, "Giờ"), ({"kt": "13:00"}, "sau giờ bắt đầu"),
    ({"bd": "07:00"}, "08:00"), ({"kt": "18:30"}, "18:00"), ({"kt": "14:05"}, "15 phút"),
    ({"bd": "08:00"}, "4 tiếng"), ({"ngay": "23/12/2026"}, "đã qua"), ({"ngay": "24/12/2026", "bd": "08:00", "kt": "09:30"}, "đã qua"),
    ({"ngay": "24/02/2027"}, "tối đa"), ({"so": None}, "số người"), ({"so": 0}, "số người"), ({"so": 21}, "lớn nhất"),
    ({"so": 5, "phong": "nho"}, "chỉ chứa"), ({"phong": "la"}, "Không có phòng"), ({"nd": " "}, "nội dung"),
    ({"pin": "9999"}, "PIN"),
])
def test_du_lieu_sai(p, sua, loi):
    _, ok, tb = _dat(p, **sua)
    assert not ok and loi in tb
    assert ph.doc_dat(p["path"]) == []


def test_hai_nguoi_bam_cung_luc_chi_mot_nguoi_duoc(p):
    with ThreadPoolExecutor(2) as ex:
        kq = list(ex.map(lambda x: _dat(p, phong="lon", ma=x[0], pin=x[1])[1], [("NV001", "1234"), ("NV002", "5678")]))
    assert sorted(kq) == [False, True]


def test_huy(p):
    _dat(p, phong="nho")
    k = {**p, "bay_gio": BAY_GIO}
    assert not ph.huy_dat("NV002", "5678", 1, **k)[1]  # không hủy được của người khác
    assert ph.huy_dat("NV001", "1234", "#1", **k)[1]
    assert not ph.huy_dat("NV001", "1234", 1, **k)[1]
    assert _dat(p, phong="nho", ma="NV002", pin="5678")[1]  # phòng trống lại


def test_quan_tri_huy_phai_co_ly_do(p):
    _dat(p)
    k = {"path": p["path"], "phong_path": p["phong_path"]}
    assert not ph.huy_quan_tri(1, " ", **k, bay_gio=BAY_GIO)[0]
    assert "đã kết thúc" in ph.huy_quan_tri(1, "bảo trì", **k, bay_gio=datetime(2026, 12, 26))[1]
    assert ph.huy_quan_tri(1, "bảo trì", **k, bay_gio=BAY_GIO)[0]
    assert ph.doc_dat(p["path"])[0]["ly_do_huy"] == "bảo trì"


def test_dat_cua_toi_va_lich(p):
    _dat(p, phong="nho")
    _dat(p, "08:00", "09:00", phong="nho", ma="NV002", pin="5678")
    ds = ph.dat_cua_toi("NV001", "1234", p["nv_path"], p["path"], BAY_GIO)[2]
    assert [d["id"] for d in ds] == [1]
    assert len(ph.bang_dat(ds, p["phong_path"])[0]) == len(ph.COT_DAT)
    nho = ph.bang_lich(date(2026, 12, 25), p["path"], p["phong_path"])[0]
    assert nho[3:] == ["08:00–09:00, 14:00–15:00", "09:00–14:00, 15:00–18:00"]
    assert "Nguyễn" not in str(nho)  # lịch chung không lộ người đặt


def test_phong_trong(p):
    _dat(p, phong="nho")
    k = (p["path"], p["phong_path"])
    assert [x["ma"] for x in ph.phong_trong(date(2026, 12, 25), time(14), time(15), 1, *k)] == ["lon"]


def test_file_phong_that_hop_le():
    ds = ph.ds_phong()
    assert len({x["ma"] for x in ds}) == len(ds) and all(x["suc_chua"] > 0 and x["ten"] for x in ds)
