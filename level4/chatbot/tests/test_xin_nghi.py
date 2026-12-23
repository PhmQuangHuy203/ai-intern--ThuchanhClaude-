"""Test xin_nghi.py: gửi đơn 3 loại, kiểm tra ngày giờ, phép năm, trùng ngày, hủy, duyệt / từ chối."""
from datetime import date

import pytest

import cham_cong as cc
import config
import xin_nghi as xn

HOM_NAY = date(2026, 12, 14)  # thứ Hai


@pytest.fixture
def p(tmp_path):
    cc._sai_pin.clear()
    nv = tmp_path / "nhan_vien.json"
    assert cc.luu_nhan_vien("nv001", "Nguyễn Văn A", "1234", nv)[0]
    assert cc.luu_nhan_vien("nv002", "Trần Thị B", "5678", nv)[0]
    yield {"nv": nv, "don": tmp_path / "xin_nghi.json"}
    cc._sai_pin.clear()


def _gui(p, loai, tu, den="", gio="", ly_do="việc riêng", ma="NV001", pin="1234"):
    return xn.gui_don(ma, pin, loai, tu, den, gio, ly_do, p["nv"], p["don"], hom_nay=HOM_NAY)


# ---- ngày giờ ----
@pytest.mark.parametrize("s, mong", [
    ("24/12/2026", date(2026, 12, 24)), ("4/1/2027", date(2027, 1, 4)),
    ("24-12-2026", date(2026, 12, 24)), ("2026-12-24", date(2026, 12, 24)),
    ("31/02/2026", None), ("24/12", None), ("", None), (None, None),
])
def test_doc_ngay(s, mong):
    assert xn.doc_ngay(s) == mong


@pytest.mark.parametrize("s, mong", [("9:30", "09:30"), ("09:05", "09:05"), ("9h15", "09:15"), ("10h", "10:00"),
                                     ("25:00", None), ("9:75", None), ("chín giờ", None)])
def test_doc_gio(s, mong):
    g = xn.doc_gio(s)
    assert (f"{g:%H:%M}" if g else None) == mong


def test_so_ngay_lam_bo_cuoi_tuan():
    assert xn.so_ngay_lam(date(2026, 12, 14), date(2026, 12, 20)) == 5   # thứ Hai -> Chủ nhật
    assert xn.so_ngay_lam(date(2026, 12, 19), date(2026, 12, 20)) == 0   # thứ Bảy, Chủ nhật


# ---- gửi đơn ----
def test_gui_nghi_phep_hop_le(p):
    nv, ok, tb = _gui(p, "nghi_phep", "21/12/2026", "23/12/2026")
    assert ok and nv["ma"] == "NV001"
    assert "#1" in tb and f"còn {config.NGAY_PHEP_NAM - 3} ngày phép" in tb
    d = xn.doc_don(p["don"])[0]
    assert (d["loai"], d["tu_ngay"], d["den_ngay"], d["so_ngay"], d["trang_thai"]) == \
        ("nghi_phep", "2026-12-21", "2026-12-23", 3, "cho_duyet")


def test_de_trong_den_ngay_la_nghi_mot_ngay(p):
    assert _gui(p, "nghi_khong_luong", "22/12/2026")[1]
    d = xn.doc_don(p["don"])[0]
    assert d["tu_ngay"] == d["den_ngay"] == "2026-12-22" and d["so_ngay"] == 1


def test_gui_xin_den_muon(p):
    _, ok, tb = _gui(p, "den_muon", "15/12/2026", gio="9h45")
    assert ok and "09:45" in tb
    d = xn.doc_don(p["don"])[0]
    assert (d["gio_den"], d["so_ngay"]) == ("09:45", 1)


def test_sai_pin_khong_ghi_don(p):
    nv, ok, _ = _gui(p, "nghi_phep", "21/12/2026", pin="0000")
    assert nv is None and not ok
    assert xn.doc_don(p["don"]) == []


@pytest.mark.parametrize("loai, tu, den, gio, ly_do, tu_khoa", [
    ("abc", "21/12/2026", "", "", "x", "loại đơn"),
    ("nghi_phep", "21/13/2026", "", "", "x", "đúng dạng"),
    ("nghi_phep", "23/12/2026", "21/12/2026", "", "x", "từ \"Từ ngày\""),
    ("nghi_phep", "19/12/2026", "20/12/2026", "", "x", "cuối tuần"),
    ("nghi_khong_luong", "01/12/2026", "05/01/2027", "", "x", "tối đa"),
    ("nghi_phep", "01/10/2026", "", "", "x", "gửi bù"),
    ("nghi_phep", "21/12/2026", "", "", "   ", "lý do"),
    ("nghi_phep", "21/12/2026", "", "", "x" * 301, "dài quá"),
    ("nghi_phep", "31/12/2026", "04/01/2027", "", "x", "qua năm"),
    ("den_muon", "15/12/2026", "", "", "x", "Giờ đến"),
    ("den_muon", "15/12/2026", "", "8:00", "x", "sau 08:30"),
    ("den_muon", "15/12/2026", "", "18:00", "x", "sau 08:30"),
])
def test_tu_choi_don_khong_hop_le(p, loai, tu, den, gio, ly_do, tu_khoa):
    _, ok, tb = _gui(p, loai, tu, den, gio, ly_do)
    assert not ok and tu_khoa in tb
    assert xn.doc_don(p["don"]) == []


def test_khong_cho_vuot_phep_nam_tinh_ca_don_cho_duyet(p):
    assert _gui(p, "nghi_phep", "07/12/2026", "18/12/2026")[1]          # 10 ngày làm việc
    _, ok, tb = _gui(p, "nghi_phep", "21/12/2026", "23/12/2026")         # cần 3, còn 2
    assert not ok and "còn 2 ngày phép" in tb and "Nghỉ không lương" in tb
    assert _gui(p, "nghi_khong_luong", "21/12/2026", "23/12/2026")[1]   # không lương thì được


def test_don_bi_tu_choi_hoac_huy_tra_lai_ngay_phep(p):
    _gui(p, "nghi_phep", "07/12/2026", "18/12/2026")
    assert xn.xu_ly_don(1, False, "thiếu người", p["don"])[0]
    assert xn.phep_da_dung(xn.doc_don(p["don"]), "NV001", 2026) == 0


def test_khong_cho_hai_don_trung_ngay(p):
    assert _gui(p, "nghi_phep", "21/12/2026", "23/12/2026")[1]
    _, ok, tb = _gui(p, "den_muon", "22/12/2026", gio="9:30")
    assert not ok and "#1" in tb and "trùng ngày" in tb
    # Người khác cùng ngày thì vẫn được
    assert _gui(p, "nghi_phep", "22/12/2026", ma="NV002", pin="5678")[1]


def test_bao_truoc_it_ngay_thi_canh_bao_nhung_van_gui(p):
    _, ok, tb = _gui(p, "nghi_phep", "15/12/2026")
    assert ok and "báo trước" in tb
    _, ok, tb = _gui(p, "nghi_phep", "28/12/2026")
    assert ok and "báo trước" not in tb


# ---- xem / hủy ----
def test_don_cua_toi_chi_hien_don_cua_minh(p):
    _gui(p, "nghi_phep", "21/12/2026")
    _gui(p, "nghi_phep", "22/12/2026", ma="NV002", pin="5678")
    nv, tb, bang = xn.don_cua_toi("nv001", "1234", p["nv"], p["don"], hom_nay=HOM_NAY)
    assert nv["ma"] == "NV001" and len(bang) == 1 and bang[0][1] == "NV001"
    assert f"{config.NGAY_PHEP_NAM - 1}/{config.NGAY_PHEP_NAM}" in tb


def test_huy_don_cho_duyet(p):
    _gui(p, "nghi_phep", "21/12/2026")
    _, ok, _ = xn.huy_don("NV001", "1234", "#1", p["nv"], p["don"])
    assert ok and xn.doc_don(p["don"])[0]["trang_thai"] == "da_huy"
    # Hủy rồi thì gửi lại cùng ngày được
    assert _gui(p, "nghi_phep", "21/12/2026")[1]


def test_khong_huy_don_cua_nguoi_khac_hoac_da_duyet(p):
    _gui(p, "nghi_phep", "21/12/2026")
    assert not xn.huy_don("NV002", "5678", 1, p["nv"], p["don"])[1]
    xn.xu_ly_don(1, True, "", p["don"])
    _, ok, tb = xn.huy_don("NV001", "1234", 1, p["nv"], p["don"])
    assert not ok and "không hủy được" in tb


# ---- quản trị ----
def test_duyet_va_tu_choi(p):
    _gui(p, "nghi_phep", "21/12/2026")
    _gui(p, "den_muon", "15/12/2026", gio="9:30")
    assert xn.xu_ly_don("1", True, "  ok   nhé ", p["don"])[0]
    assert xn.xu_ly_don(2, False, "thiếu người", p["don"])[0]
    ds = {d["id"]: d for d in xn.doc_don(p["don"])}
    assert (ds[1]["trang_thai"], ds[1]["ghi_chu"]) == ("da_duyet", "ok nhé")
    assert ds[2]["trang_thai"] == "tu_choi"
    assert not xn.xu_ly_don(1, True, "", p["don"])[0]  # đã duyệt rồi


def test_tu_choi_phai_co_ly_do(p):
    _gui(p, "nghi_phep", "21/12/2026")
    ok, tb = xn.xu_ly_don(1, False, "  ", p["don"])
    assert not ok and "lý do" in tb
    assert xn.doc_don(p["don"])[0]["trang_thai"] == "cho_duyet"


def test_doi_quyet_dinh_va_luu_lich_su(p):
    _gui(p, "nghi_phep", "21/12/2026")
    xn.xu_ly_don(1, True, "bấm nhầm", p["don"])
    assert xn.xu_ly_don(1, False, "thiếu người", p["don"])[0]
    d = xn.doc_don(p["don"])[0]
    assert (d["trang_thai"], d["ghi_chu"]) == ("tu_choi", "thiếu người")
    assert [(x["trang_thai"], x["ghi_chu"]) for x in d["lich_su"]] == [("da_duyet", "bấm nhầm")]
    assert xn.xu_ly_don(1, True, "", p["don"])[0]  # đổi lại lần nữa vẫn được
    assert len(xn.doc_don(p["don"])[0]["lich_su"]) == 2


def test_khong_duyet_lai_khi_da_co_don_khac_trung_ngay(p):
    _gui(p, "nghi_phep", "21/12/2026")
    xn.xu_ly_don(1, False, "thiếu người", p["don"])
    assert _gui(p, "nghi_khong_luong", "21/12/2026")[1]
    ok, tb = xn.xu_ly_don(1, True, "", p["don"])
    assert not ok and "#2" in tb


def test_khong_duyet_lai_khi_het_phep(p):
    _gui(p, "nghi_phep", "15/12/2026")
    xn.xu_ly_don(1, False, "thiếu người", p["don"])
    assert _gui(p, "nghi_phep", "16/12/2026", "31/12/2026")[1]  # dùng hết 12 ngày
    ok, tb = xn.xu_ly_don(1, True, "", p["don"])
    assert not ok and "0 ngày phép" in tb


def test_khong_xu_ly_don_da_huy(p):
    _gui(p, "nghi_phep", "21/12/2026")
    xn.huy_don("NV001", "1234", 1, p["nv"], p["don"])
    assert not xn.xu_ly_don(1, True, "", p["don"])[0]


def test_xem_truoc_khong_ghi_va_chan_don_vua_doi(p):
    _gui(p, "nghi_phep", "21/12/2026")
    cho, tb = xn.xem_truoc_xu_ly("1", False, "thiếu người", p["don"])
    assert "TỪ CHỐI" in tb and "Nguyễn Văn A" in tb and "thiếu người" in tb
    assert xn.doc_don(p["don"])[0]["trang_thai"] == "cho_duyet"
    xn.xu_ly_don(1, True, "", p["don"])  # người khác duyệt trước khi mình xác nhận
    ok, tb = xn.xu_ly_don(cho["id"], cho["chap_nhan"], cho["ghi_chu"], p["don"], cho["dang_la"])
    assert not ok and "vừa chuyển" in tb
    assert "đổi quyết định" in xn.xem_truoc_xu_ly(1, False, "x", p["don"])[1]
    assert xn.xem_truoc_xu_ly(1, False, "", p["don"])[0] is None


def test_trung_ngay_voi_don_da_duyet_thi_nhac_lien_he_quan_ly(p):
    _gui(p, "nghi_phep", "21/12/2026")
    assert "Hủy đơn đó" in _gui(p, "den_muon", "21/12/2026", gio="9:30")[2]
    xn.xu_ly_don(1, True, "", p["don"])
    assert "liên hệ quản lý" in _gui(p, "den_muon", "21/12/2026", gio="9:30")[2]


@pytest.mark.parametrize("id_don", ["", "abc", 99])
def test_xu_ly_ma_don_khong_hop_le(p, id_don):
    assert not xn.xu_ly_don(id_don, True, "", p["don"])[0]


def test_ds_quan_tri_loc_cho_duyet_moi_nhat_truoc(p):
    _gui(p, "nghi_phep", "21/12/2026")
    _gui(p, "nghi_phep", "22/12/2026")
    _gui(p, "nghi_phep", "23/12/2026")
    xn.xu_ly_don(2, True, "", p["don"])
    assert [d[0] for d in xn.ds_quan_tri(True, p["don"])] == [3, 1]
    assert [d[0] for d in xn.ds_quan_tri(False, p["don"])] == [3, 2, 1]
    assert len(xn.ds_quan_tri(False, p["don"])[0]) == len(xn.COT_DON)
