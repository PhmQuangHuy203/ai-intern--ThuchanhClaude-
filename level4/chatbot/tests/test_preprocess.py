"""Test cho preprocess.py."""
import unicodedata

from preprocess import normalize, preprocess, remove_accents, tokenize


def test_normalize_chu_thuong_va_bo_ky_tu_dac_biet():
    assert normalize("  Giờ LÀM việc???  thế nào!! ") == "giờ làm việc thế nào"


def test_normalize_gop_dau_to_hop_ve_nfc():
    # "ệ" gõ kiểu tổ hợp (e + dấu nặng + dấu mũ) phải thành ký tự dựng sẵn
    to_hop = unicodedata.normalize("NFD", "việc")
    assert to_hop != "việc"
    assert normalize(to_hop) == "việc"


def test_normalize_bo_dau_gach_duoi():
    assert normalize("nghỉ_phép") == "nghỉ phép"


def test_normalize_chuoi_rong():
    assert normalize("?!...") == ""


def test_remove_accents():
    assert remove_accents("Đăng ký nghỉ phép") == "Dang ky nghi phep"


def test_tokenize_noi_tu_ghep():
    tokens = tokenize("Thủ tục xin nghỉ phép")
    assert "nghỉ_phép" in tokens
    assert all(t == t.lower() for t in tokens)


def test_tokenize_chuoi_rong_tra_danh_sach_rong():
    assert tokenize("   ") == []


def test_preprocess_tra_chuoi_token():
    kq = preprocess("Mật khẩu WIFI là gì?")
    assert kq == kq.lower()
    assert "?" not in kq
    assert "wifi" in kq.split()
