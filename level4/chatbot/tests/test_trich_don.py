"""Test trich_don.py: tách loại đơn, ngày, giờ, lý do từ câu chat; câu hỏi quy định thì không bắt nhầm."""
from datetime import date

import pytest

import xin_nghi as xn
from dataset import load_intents, load_oos
from trich_don import tom_tat, trich

HOM_NAY = date(2026, 12, 23)  # thứ Tư


def _t(cau, hom_nay=HOM_NAY):
    return trich(cau, hom_nay)


@pytest.mark.parametrize("cau, loai, tu, den, ly_do", [
    ("tôi xin nghỉ phép từ 25/12 đến 26/12 vì ốm", "nghi_phep", "25/12/2026", "26/12/2026", "ốm"),
    ("toi xin nghi phep tu 25/12 den 26/12 vi om", "nghi_phep", "25/12/2026", "26/12/2026", "om"),
    ("Em xin nghỉ không lương 28-30/12 để về quê ạ", "nghi_khong_luong", "28/12/2026", "30/12/2026", "về quê"),
    ("xin nghỉ phép từ 28 đến 30 tháng 12, lý do: việc gia đình", "nghi_phep", "28/12/2026", "30/12/2026", "việc gia đình"),
    ("mai em xin nghỉ phép 2 ngày vì con ốm", "nghi_phep", "24/12/2026", "25/12/2026", "con ốm"),
    ("xin nghỉ phép 3 ngày từ 25/12", "nghi_phep", "25/12/2026", "29/12/2026", ""),  # bỏ qua cuối tuần
    ("cho em nghỉ phép thứ 2 tuần sau", "nghi_phep", "28/12/2026", "", ""),
    ("xin nghỉ phép từ thứ hai đến thứ tư tuần sau", "nghi_phep", "28/12/2026", "30/12/2026", ""),
    ("xin nghỉ phép từ thứ 6 đến thứ 2 tuần sau", "nghi_phep", "25/12/2026", "28/12/2026", ""),
    ("xin nghỉ phép thứ Sáu ngày 25/12", "nghi_phep", "25/12/2026", "", ""),
    ("xin nghỉ phép ngày mai (24/12) nhé", "nghi_phep", "24/12/2026", "", ""),
    ("em xin nghỉ phép mai và mốt", "nghi_phep", "24/12/2026", "25/12/2026", ""),
    ("em xin nghỉ phép một ngày vào ngày 28", "nghi_phep", "28/12/2026", "", ""),
    ("xin nghỉ phép ngày 5", "nghi_phep", "05/01/2027", "", ""),
    ("xin nghỉ không lương từ 30/12 đến 4/1", "nghi_khong_luong", "30/12/2026", "04/01/2027", ""),
    ("Do con ốm nên em xin nghỉ phép ngày mai", "nghi_phep", "24/12/2026", "", "con ốm"),
    ("xin nghỉ phép vì con ốm từ 24/12 đến 25/12 được không ạ?", "nghi_phep", "24/12/2026", "25/12/2026", "con ốm"),
    ("Tôi muốn nghỉ phép 3 ngày bắt đầu từ thứ hai", "nghi_phep", "28/12/2026", "30/12/2026", ""),
    ("toi muon nghi phep ngay mai vi con om", "nghi_phep", "24/12/2026", "", "con om"),
    ("mai xin nghỉ phép về quê", "nghi_phep", "24/12/2026", "", "về quê"),
    ("để em nghỉ phép mai nhé", "nghi_phep", "24/12/2026", "", ""),
])
def test_tach_don_nghi(cau, loai, tu, den, ly_do):
    tt = _t(cau)
    assert tt is not None
    assert (tt["loai"], tt["tu_ngay"], tt["den_ngay"], tt["ly_do"]) == (loai, tu, den, ly_do)


@pytest.mark.parametrize("cau, tu, gio", [
    ("mai em xin đến muộn lúc 9h30 vì đi khám", "24/12/2026", "09:30"),
    ("mai em den muon 30 phut", "24/12/2026", "09:00"),
    ("mai tôi đến muộn 1 tiếng được không", "24/12/2026", "09:30"),
    ("xin đi muộn 1 tiếng rưỡi ngày 25/12", "25/12/2026", "10:00"),
    ("mai xin đến muộn, 9 giờ rưỡi em tới", "24/12/2026", "09:30"),
    ("thứ 6 xin đến trễ, 2h chiều có mặt", "25/12/2026", "14:00"),
    ("mai em xin tới muộn 15 phút", "24/12/2026", "08:45"),
    ("sáng mai em có việc phải đến muộn", "24/12/2026", ""),
])
def test_tach_den_muon(cau, tu, gio):
    tt = _t(cau)
    assert tt is not None
    assert (tt["loai"], tt["tu_ngay"], tt["den_ngay"], tt["gio_den"]) == ("den_muon", tu, "", gio)


@pytest.mark.parametrize("cau", [
    "", None, "xin nghỉ phép thế nào", "tôi muốn xin nghỉ 2 ngày", "Em muốn xin nghỉ 2 ngày tuần sau",
    "mai công ty có nghỉ không", "thứ bảy có được nghỉ không", "tôi muốn nghỉ việc từ 1/1",
    "hôm nay tôi lỡ đi muộn", "hôm nay đi muộn 10 phút có bị phạt không", "tôi muốn hủy đơn nghỉ ngày 25/12",
    "đơn xin nghỉ ngày 25/12 được duyệt chưa", "mai em không nghỉ nữa", "xin nghỉ phép ngày 31/2",
    "mai tôi muốn đặt phòng họp", "hôm qua em nghỉ có phải làm đơn không",
])
def test_cau_khac_thi_khong_tach(cau):
    assert _t(cau) is None


def test_khong_bat_nham_cau_mau_va_oos():
    """Trong mọi câu mẫu và câu ngoài phạm vi, chỉ các câu thật sự xin nghỉ có ngày mới được tách."""
    bat = {c for i in load_intents() for c in i["patterns"] if _t(c)} | {c for c in load_oos() if _t(c)}
    assert bat == {
        "con em ốm, em xin nghỉ hôm nay được không", "mai cho e nghỉ 1 buổi chiều nhé",
        "mai tôi đến muộn được không", "sáng mai em có việc phải đến muộn",
    }


def test_luu_y():
    assert any("Nghỉ phép" in x for x in _t("mai em xin nghỉ")["luu_y"])
    assert _t("mai em xin nghỉ phép")["luu_y"] == []
    assert any("nửa buổi" in x for x in _t("xin nghỉ phép 1/2 ngày 25/12")["luu_y"])
    tt = _t("xin nghỉ phép 24/12 và 30/12")
    assert (tt["tu_ngay"], tt["den_ngay"]) == ("24/12/2026", "")
    assert any("không liền nhau" in x for x in tt["luu_y"])


def test_dau_nam_xin_bu_ngay_nam_truoc():
    assert _t("xin nghỉ phép bù ngày 30/12", date(2027, 1, 5))["tu_ngay"] == "30/12/2026"


def test_ma_nv_va_khong_lay_pin():
    tt = _t("nv001 pin 1234 xin nghỉ phép 25/12")
    assert tt["ma"] == "NV001"
    assert "1234" not in str(tt)


def test_ket_qua_doc_duoc_boi_xin_nghi():
    tt = _t("mai em xin đến muộn 30 phút")
    assert xn.doc_ngay(tt["tu_ngay"]) == date(2026, 12, 24)
    assert xn.doc_gio(tt["gio_den"]) is not None


def test_tom_tat():
    s = tom_tat(_t("xin nghỉ phép từ 25/12 đến 28/12"))
    assert "thứ Sáu, 25/12/2026" in s and "thứ Hai, 28/12/2026" in s
    assert "chưa có" in s and "chưa được gửi" in s
