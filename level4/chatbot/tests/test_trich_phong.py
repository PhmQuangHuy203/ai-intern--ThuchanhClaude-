"""Test trich_phong.py: tách thông tin đặt phòng từ câu chat, hỏi lại phần thiếu, tra phòng trống."""
from datetime import datetime

import pytest

import phong_hop as ph
from dataset import load_intents, load_oos
from trich_phong import nhac_lai, thieu, tiep_nhan, tra_cuu, trich

BAY_GIO = datetime(2026, 12, 23, 9, 0)  # thứ Tư


def _t(cau):
    return trich(cau, BAY_GIO.date())


@pytest.fixture
def path(tmp_path):
    return tmp_path / "dat.json"


def _ban(path, *luot):
    """Ghi sẵn các lượt đặt (phòng, giờ bắt đầu, giờ kết thúc) ngày 24/12."""
    ph._ghi([{"id": i, "phong": p, "ma": "NV009", "ten": "X", "ngay": "2026-12-24", "gio_bd": bd, "gio_kt": kt,
              "so_nguoi": 2, "noi_dung": "x", "trang_thai": "da_dat", "ly_do_huy": "", "dat_luc": ""}
             for i, (p, bd, kt) in enumerate(luot, 1)], path)


def _chat(path, *cac_cau, ctx=None):
    ctx = {} if ctx is None else ctx
    return [tiep_nhan(c, ctx, BAY_GIO, path) for c in cac_cau], ctx


@pytest.mark.parametrize("cau, ngay, bd, kt, so, nd", [
    ("tôi muốn đăng ký phòng họp", "", "", "", 0, ""),
    ("đặt phòng họp mai 14h đến 15h30 cho 6 người để họp dự án", "24/12/2026", "14:00", "15:30", 6, "họp dự án"),
    ("dat phong hop mai 2h-3h cho 6 nguoi", "24/12/2026", "14:00", "15:00", 6, ""),
    ("book phòng họp chiều mai 2 giờ đến 4 giờ", "24/12/2026", "14:00", "16:00", 0, ""),
    ("mượn phòng họp ngày 25/12 từ 9 đến 10h, 10 người", "25/12/2026", "09:00", "10:00", 10, ""),
    ("đặt phòng họp 2 tiếng sáng mai từ 9h30", "24/12/2026", "09:30", "11:30", 0, ""),
    ("đặt phòng họp thứ 6 lúc 9 giờ rưỡi trong 45 phút", "25/12/2026", "09:30", "10:15", 0, ""),
    ("cần phòng họp chiều nay 15h, 1 tiếng rưỡi, 4 người", "23/12/2026", "15:00", "16:30", 4, ""),
    ("mai 9h tôi cần phòng họp cho 5 người", "24/12/2026", "09:00", "", 5, ""),
    ("đặt phòng họp mai 10h đến 2h chiều", "24/12/2026", "10:00", "14:00", 0, ""),
    ("đặt phòng họp mai 9 giờ 30 phút đến 11h", "24/12/2026", "09:30", "11:00", 0, ""),
    ("đặt phòng họp mai 14:00-15:15, nội dung: chốt ngân sách", "24/12/2026", "14:00", "15:15", 0, "chốt ngân sách"),
    ("đặt phòng họp mai 7h đến 8h tối", "24/12/2026", "19:00", "20:00", 0, ""),
    ("cho tôi đặt phòng họp để họp team marketing sáng mai lúc 9h", "24/12/2026", "09:00", "", 0, "họp team marketing"),
])
def test_tach(cau, ngay, bd, kt, so, nd):
    tt = _t(cau)
    assert tt is not None
    assert (tt["ngay"], tt["gio_bd"], tt["gio_kt"], tt["so_nguoi"], tt["noi_dung"]) == (ngay, bd, kt, so, nd)


@pytest.mark.parametrize("cau, phong", [
    ("đặt phòng họp Hà Nội mai", "ha_noi"), ("mượn phòng họp, lấy phòng Hà Nội nhé", "ha_noi"),
    ("đặt phòng họp 2 mai 9h", "phong_2"), ("đặt phòng họp 2 tiếng mai", ""), ("đặt phòng họp 3 người", ""),
])
def test_chon_phong(cau, phong):
    assert _t(cau)["phong"] == phong


@pytest.mark.parametrize("cau", [
    "", None, "đặt phòng họp thế nào", "mượn máy chiếu cho phòng họp", "tôi muốn hủy phòng họp", "đặt phòng tiếp khách",
    "muốn đổi giờ đặt phòng họp", "mai em xin nghỉ phép", "phòng họp ở đâu", "phòng họp tôi đặt bị chiếm rồi",
])
def test_cau_khac_thi_khong_tach(cau):
    assert _t(cau) is None


def test_khong_bat_nham_cau_mau_va_oos(path):
    cau = [c for i in load_intents() for c in i["patterns"]] + load_oos()
    assert {c for c in cau if _t(c)} == {
        "Mình cần một phòng họp chiều nay", "cần phòng meeting 10 người", "Đặt phòng họp cho 20 người",
        "Tôi cần book phòng họp sáng mai"}
    assert {c for c in cau if tra_cuu(c, BAY_GIO, path)} == {
        "Phòng họp còn trống không?", "phong hop con trong khong", "Có phòng họp nhỏ cho 4 người không?"}


def test_hoi_lan_luot_den_khi_du(path):
    kq, ctx = _chat(path, "tôi muốn đăng ký phòng họp", "mai", "2h", "90 phút", "6", "họp dự án")
    assert ["ngày nào" in kq[0][0], "mấy giờ" in kq[1][0], "đến mấy giờ" in kq[2][0],
            "bao nhiêu người" in kq[3][0], "Nội dung" in kq[4][0]] == [True] * 5
    tt = kq[5][1]
    assert (tt["phong"], tt["gio_bd"], tt["gio_kt"], tt["so_nguoi"], tt["noi_dung"]) == (
        "phong_3", "14:00", "15:30", 6, "họp dự án")
    assert "chưa được giữ" in kq[5][0] and ctx == {}


@pytest.mark.parametrize("tra_loi, bd, kt", [("9 đến 10", "09:00", "10:00"), ("9-11", "09:00", "11:00"),
                                             ("từ 2h đến 3h ạ", "14:00", "15:00"), ("9", "09:00", ""), ("tầm 3h", "15:00", "")])
def test_tra_loi_gio_gon(path, tra_loi, bd, kt):
    _, ctx = _chat(path, "đặt phòng họp mai", tra_loi)
    assert (ctx["dat_phong"]["gio_bd"], ctx["dat_phong"]["gio_kt"]) == (bd, kt)


@pytest.mark.parametrize("cau, loi, truong", [
    ("đặt phòng họp hôm qua", "đã qua", "ngay"), ("đặt phòng họp mai 19h đến 20h", "08:00–18:00", "gio_bd"),
    ("đặt phòng họp nay 8h đến 9h", "đã qua", "gio_bd"), ("đặt phòng họp mai 9h đến 10h cho 50 người", "lớn nhất", "so_nguoi"),
])
def test_gia_tri_sai_thi_giai_thich_va_hoi_lai(path, cau, loi, truong):
    kq, ctx = _chat(path, cau)
    assert loi in kq[0][0] and thieu(ctx["dat_phong"]) == truong


def test_phong_da_chon_bi_dat_thi_doi_phong(path):
    _ban(path, ("phong_2", "09:00", "11:00"))
    kq, _ = _chat(path, "đặt phòng họp 2 mai 9h đến 10h cho 5 người để phỏng vấn")
    assert "đã có người đặt" in kq[0][0] and kq[0][1]["phong"] == "phong_3"


def test_het_phong_thi_goi_y_gio_trong(path):
    _ban(path, ("ha_noi", "09:00", "11:00"))
    kq, ctx = _chat(path, "đặt phòng họp mai 9h đến 10h cho 15 người")
    assert "11:00–18:00" in kq[0][0] and thieu(ctx["dat_phong"]) == "gio_bd"


def test_hoi_chen_ngang_va_huy(path):
    kq, ctx = _chat(path, "đặt phòng họp mai", "wifi là gì?")
    assert kq[1] is None and "mấy giờ" in nhac_lai(ctx)
    kq, ctx = _chat(path, "hủy", ctx=ctx)
    assert "đã dừng" in kq[0][0] and ctx == {} and nhac_lai(ctx) == ""


def test_tra_loi_khong_ro(path):
    kq, ctx = _chat(path, "đặt phòng họp mai", "ừm")
    assert "chưa nhận ra" in kq[1][0] and kq[1][1] is None and thieu(ctx["dat_phong"]) == "gio_bd"


def test_tra_cuu_phong_trong(path):
    _ban(path, ("phong_4", "14:00", "15:00"))
    s = tra_cuu("mai 14h đến 15h còn phòng họp nào trống không", BAY_GIO, path)
    assert "Phòng họp 4" not in s and "Phòng họp 3" in s
    assert "08:00–14:00, 15:00–18:00" in tra_cuu("phòng họp mai còn trống không?", BAY_GIO, path)
    assert tra_cuu("trong phòng họp có wifi không", BAY_GIO, path) is None
