"""Tiền xử lý câu tiếng Việt: chuẩn hóa, bỏ ký tự đặc biệt, tách từ bằng pyvi."""
from __future__ import annotations

import re
import unicodedata

from pyvi import ViTokenizer

# Ký tự không phải chữ/số/khoảng trắng (\w của Python đã gồm chữ có dấu tiếng Việt)
_KY_TU_DAC_BIET = re.compile(r"[^\w\s]|_")
_NHIEU_KHOANG_TRANG = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Chuẩn hóa Unicode NFC, chữ thường, bỏ ký tự đặc biệt, gộp khoảng trắng.

    NFC giúp chữ "ệ" gõ kiểu tổ hợp (e + dấu) và kiểu dựng sẵn thành cùng một ký tự.
    """
    text = unicodedata.normalize("NFC", text).lower()
    text = _KY_TU_DAC_BIET.sub(" ", text)
    return _NHIEU_KHOANG_TRANG.sub(" ", text).strip()


def remove_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt: "giờ làm việc" -> "gio lam viec"."""
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.replace("đ", "d").replace("Đ", "D")


def tokenize(text: str) -> list[str]:
    """Chuẩn hóa rồi tách từ; từ ghép được nối bằng "_" (ví dụ "nghỉ_phép")."""
    text = normalize(text)
    if not text:
        return []
    return ViTokenizer.tokenize(text).split()


def preprocess(text: str) -> str:
    """Trả về chuỗi token cách nhau bởi khoảng trắng, dùng làm đầu vào cho TfidfVectorizer."""
    return " ".join(tokenize(text))


def normalize_no_accents(text: str) -> str:
    """Chuẩn hóa rồi bỏ dấu: "Giờ LÀM việc?" -> "gio lam viec". Dùng cho vectorizer char_noaccent."""
    return remove_accents(normalize(text))
