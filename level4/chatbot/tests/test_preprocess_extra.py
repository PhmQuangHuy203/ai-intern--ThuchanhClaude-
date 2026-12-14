"""Test bổ sung cho preprocess.py: các trường hợp biên chưa có trong test_preprocess.py."""
import unicodedata

import pytest

from preprocess import normalize, normalize_no_accents, preprocess, remove_accents, tokenize


# ---- normalize ----
def test_normalize_chuoi_rong_tuyet_doi():
    assert normalize("") == ""


def test_normalize_giu_chu_so():
    assert normalize("Xin nghỉ 2 ngày, wifi 5G!") == "xin nghỉ 2 ngày wifi 5g"


def test_normalize_gop_tab_va_xuong_dong():
    assert normalize("giờ\tlàm\n\nviệc\r\n") == "giờ làm việc"


def test_normalize_bo_emoji_va_ky_hieu():
    assert normalize("lương 😀 tháng này @#$%^&*() ra sao") == "lương tháng này ra sao"


def test_normalize_giu_chu_d_gach():
    # "Đ" phải thành "đ" (chữ thường), không bị coi là ký tự đặc biệt
    assert normalize("ĐĂNG KÝ") == "đăng ký"


def test_normalize_idempotent():
    lan_1 = normalize("  Mật khẩu WIFI???  là gì!! ")
    assert normalize(lan_1) == lan_1


def test_normalize_nfd_toan_cau_giong_nfc():
    cau = "Thủ tục xin nghỉ phép thế nào?"
    assert normalize(unicodedata.normalize("NFD", cau)) == normalize(cau)


# ---- remove_accents ----
def test_remove_accents_chuoi_rong():
    assert remove_accents("") == ""


def test_remove_accents_giu_nguyen_chu_hoa_thuong():
    # remove_accents chỉ bỏ dấu, không đổi chữ hoa/thường
    assert remove_accents("Giờ LÀM Việc") == "Gio LAM Viec"


def test_remove_accents_chuoi_khong_dau_khong_doi():
    assert remove_accents("wifi cong ty 123") == "wifi cong ty 123"


@pytest.mark.parametrize("dang", ["NFC", "NFD"])
def test_remove_accents_ca_hai_dang_unicode(dang):
    assert remove_accents(unicodedata.normalize(dang, "nghỉ phép đầy đủ")) == "nghi phep day du"


def test_remove_accents_khong_con_ky_tu_to_hop():
    kq = remove_accents("ưởng ợ ữ ặ")
    assert all(unicodedata.category(ch) != "Mn" for ch in kq)
    assert kq == "uong o u a"


# ---- normalize_no_accents (chưa có test nào) ----
def test_normalize_no_accents_vi_du_docstring():
    assert normalize_no_accents("Giờ LÀM việc?") == "gio lam viec"


def test_normalize_no_accents_d_gach_hoa():
    assert normalize_no_accents("ĐĂNG KÝ Đi") == "dang ky di"


def test_normalize_no_accents_chi_co_ky_tu_dac_biet():
    assert normalize_no_accents("?!...@@") == ""


def test_normalize_no_accents_nfd_va_nfc_nhu_nhau():
    cau = "Còn thứ Bảy thì sao?"
    assert normalize_no_accents(unicodedata.normalize("NFD", cau)) == normalize_no_accents(cau)


def test_normalize_no_accents_cau_khong_dau_va_co_dau_trung_nhau():
    assert normalize_no_accents("xin nghi phep the nao") == normalize_no_accents("Xin nghỉ phép thế nào?")


# ---- tokenize / preprocess ----
def test_tokenize_chi_co_ky_tu_dac_biet_tra_danh_sach_rong():
    assert tokenize("?!...###") == []


def test_tokenize_chuoi_rong_tuyet_doi():
    assert tokenize("") == []


def test_tokenize_khong_con_ky_tu_dac_biet():
    tokens = tokenize("Lương tháng 13 có không???")
    assert tokens
    assert all(t.replace("_", "").isalnum() for t in tokens)


def test_tokenize_nfd_va_nfc_cho_cung_token():
    cau = "Thủ tục xin nghỉ phép"
    assert tokenize(unicodedata.normalize("NFD", cau)) == tokenize(cau)


def test_preprocess_chuoi_chi_ky_tu_dac_biet_tra_chuoi_rong():
    assert preprocess("?!...") == ""


def test_preprocess_khong_co_khoang_trang_thua():
    kq = preprocess("   giờ   làm   việc   ")
    assert kq == kq.strip()
    assert "  " not in kq
