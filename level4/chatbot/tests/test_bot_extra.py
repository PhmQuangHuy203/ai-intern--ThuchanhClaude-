"""Test bổ sung cho bot.py (model giả, không cần train): các trường hợp chưa có trong test_bot.py."""
import csv
import unicodedata

import numpy as np
import pytest

from bot import CLARIFY, EMPTY, UNKNOWN_HEADER, IntentBot

INTENTS = [
    {"tag": "gio_lam_viec", "patterns": [], "responses": ["Làm từ 8:30 đến 17:30."],
     "followups": {"Thứ Bảy": "Thứ Bảy nghỉ.", "trưa": "Nghỉ trưa 12:00–13:00."}},
    {"tag": "wifi", "patterns": [], "responses": ["Wifi là CTY-Staff."],
     "followups": {"khách": "Khách dùng CTY-Guest."}},
    # Intent không có khóa `followups`
    {"tag": "chao_hoi", "patterns": [], "responses": ["Chào bạn!", "Xin chào!", "Hello!"]},
]


class ModelGia:
    """Model giả: tra bảng câu -> (intent, prob); câu lạ thì (wifi, 0.3)."""

    classes_ = np.array(["gio_lam_viec", "wifi", "chao_hoi", "khac"])

    def __init__(self, bang):
        self.bang = bang
        self.da_goi = []

    def predict_proba(self, x):
        self.da_goi.append(x[0])
        intent, p = self.bang.get(x[0], ("wifi", 0.3))
        out = np.full(4, (1 - p) / 3)
        out[list(self.classes_).index(intent)] = p
        return out[None, :]


@pytest.fixture(autouse=True)
def tat_goi_y(monkeypatch):
    """Tắt hỏi lại có gợi ý: file này kiểm tra hỏi lại chung (CLARIFY); gợi ý chủ đề test ở test_goi_y.py."""
    monkeypatch.setattr("bot.GOI_Y_MIN", 1.01)


@pytest.fixture
def tao_bot(tmp_path):
    def _tao(bang, threshold=0.6, log_path=tmp_path / "unknown.csv", seed=42):
        return IntentBot(ModelGia(bang), INTENTS, threshold, log_path=log_path, seed=seed)
    return _tao


def _doc_log(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


# ---- predict ----
def test_predict_tra_kieu_str_va_float(tao_bot):
    intent, p = tao_bot({"wifi?": ("wifi", 0.8)}).predict("wifi?")
    assert type(intent) is str and type(p) is float
    assert (intent, p) == ("wifi", pytest.approx(0.8))


# ---- câu rỗng ----
@pytest.mark.parametrize("cau", ["", "   ", "\t\n", None])
def test_cau_rong_tra_empty_khong_goi_model_khong_doi_ctx(tao_bot, tmp_path, cau):
    b = tao_bot({})
    ctx = {"last_intent": "wifi"}
    assert b.reply(cau, ctx) == EMPTY
    assert ctx == {"last_intent": "wifi"}
    assert b.classifier.da_goi == []
    assert not (tmp_path / "unknown.csv").exists()


def test_cau_chi_ky_tu_dac_biet_nhac_hoi_va_khong_ghi_log(tao_bot, tmp_path):
    # Trước đây "???" đi qua model và bị ghi vào unknown.csv (REPORT.md 6.3 #2), nay coi như câu rỗng
    b = tao_bot({})
    assert b.reply("???", {}) == EMPTY
    assert b.classifier.da_goi == []
    assert not (tmp_path / "unknown.csv").exists()


# ---- ctx ----
def test_ctx_none_khong_loi(tao_bot):
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95)})
    assert b.reply("giờ làm?") == "Làm từ 8:30 đến 17:30."
    assert b.reply("giờ làm?", None) == "Làm từ 8:30 đến 17:30."


def test_hai_phien_ctx_doc_lap(tao_bot):
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95), "còn thứ bảy thì sao": ("wifi", 0.2)})
    ctx_a, ctx_b = {}, {}
    b.reply("giờ làm?", ctx_a)
    assert ctx_b == {}
    # Phiên B không có ngữ cảnh nên không dùng followups của phiên A
    assert b.reply("còn thứ bảy thì sao", ctx_b) == CLARIFY
    assert b.reply("còn thứ bảy thì sao", ctx_a) == "Thứ Bảy nghỉ."


def test_hoi_lai_khong_xoa_ngu_canh_cu(tao_bot):
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply("thời tiết hôm nay ra sao vậy bạn", ctx) == CLARIFY
    assert ctx["last_intent"] == "gio_lam_viec"


def test_tra_loi_followup_theo_ngu_canh_khong_doi_last_intent(tao_bot):
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95), "còn trưa": ("wifi", 0.9)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply("còn trưa", ctx) == "Nghỉ trưa 12:00–13:00."
    assert ctx["last_intent"] == "gio_lam_viec"


def test_cau_dai_khong_dau_hieu_noi_tiep_thi_doi_chu_de(tao_bot):
    cau = "mật khẩu wifi của công ty là gì vậy ạ"
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95), cau: ("wifi", 0.9)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    # "công" bỏ dấu là "cong", không được khớp nhầm với dấu hiệu "con"
    assert b.reply(cau, ctx) == "Wifi là CTY-Staff."
    assert ctx["last_intent"] == "wifi"


def test_cau_ngan_khong_dau_hieu_van_dung_followups_truoc(tao_bot):
    # <= 4 từ được coi là câu nối tiếp, kể cả khi model tự tin đoán intent khác
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95), "thứ bảy?": ("wifi", 0.9)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply("thứ bảy?", ctx) == "Thứ Bảy nghỉ."


def test_dau_hieu_neu_kich_hoat_followups(tao_bot):
    cau = "nếu mình muốn làm việc vào thứ bảy được không"
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95), cau: ("wifi", 0.9)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply(cau, ctx) == "Thứ Bảy nghỉ."


def test_duoi_nguong_co_ngu_canh_nhung_khong_khop_tu_khoa_thi_hoi_lai_va_ghi_log(tao_bot, tmp_path):
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply("còn chủ nhật", ctx) == CLARIFY
    assert _doc_log(tmp_path / "unknown.csv")[1][1] == "còn chủ nhật"


def test_followups_khop_khi_nguoi_dung_go_nfd(tao_bot):
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply(unicodedata.normalize("NFD", "còn thứ bảy thì sao"), ctx) == "Thứ Bảy nghỉ."


def test_khoa_followups_viet_hoa_van_khop_cau_viet_thuong(tao_bot):
    # Khóa "Thứ Bảy" trong dữ liệu được chuẩn hóa sẵn nên khớp "THU BAY"
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply("con THU BAY", ctx) == "Thứ Bảy nghỉ."


# ---- intent không có followups ----
def test_intent_khong_co_followups_tra_cau_mau(tao_bot):
    b = tao_bot({"xin chào": ("chao_hoi", 0.9)})
    ctx = {}
    assert b.reply("xin chào", ctx) in INTENTS[2]["responses"]
    assert ctx["last_intent"] == "chao_hoi"
    assert b._followups["chao_hoi"] == []


def test_ngu_canh_la_intent_khong_co_followups_thi_khong_loi(tao_bot):
    b = tao_bot({"xin chào": ("chao_hoi", 0.9)})
    ctx = {}
    b.reply("xin chào", ctx)
    assert b.reply("còn thứ bảy thì sao", ctx) == CLARIFY


def test_ngu_canh_la_tag_khong_ton_tai_thi_khong_loi(tao_bot):
    b = tao_bot({})
    assert b.reply("còn thứ bảy", {"last_intent": "tag_la"}) == CLARIFY


# ---- ngưỡng ----
def test_xac_suat_bang_nguong_thi_tra_loi(tao_bot):
    b = tao_bot({"wifi": ("wifi", 0.6)}, threshold=0.6)
    assert b.reply("wifi", {}) == "Wifi là CTY-Staff."


def test_nguong_0_khong_bao_gio_hoi_lai(tao_bot, tmp_path):
    b = tao_bot({}, threshold=0.0)
    assert b.reply("câu gì đó rất lạ", {}) == "Wifi là CTY-Staff."
    assert not (tmp_path / "unknown.csv").exists()


# ---- random seed ----
def test_cung_seed_thi_cung_chuoi_cau_tra_loi(tao_bot):
    bang = {"xin chào": ("chao_hoi", 0.9)}
    b1, b2 = tao_bot(bang, seed=7), tao_bot(bang, seed=7)
    kq1 = [b1.reply("xin chào", {}) for _ in range(10)]
    kq2 = [b2.reply("xin chào", {}) for _ in range(10)]
    assert kq1 == kq2
    assert set(kq1) <= set(INTENTS[2]["responses"])


# ---- log unknown.csv ----
def test_log_path_none_khong_ghi_file(tao_bot, tmp_path):
    b = tao_bot({}, log_path=None)
    assert b.log_path is None
    assert b.reply("câu lạ", {}) == CLARIFY
    assert list(tmp_path.iterdir()) == []


def test_log_tao_thu_muc_cha_neu_chua_co(tao_bot, tmp_path):
    duong_dan = tmp_path / "a" / "b" / "unknown.csv"
    tao_bot({}, log_path=duong_dan).reply("câu lạ", {})
    assert _doc_log(duong_dan)[0] == UNKNOWN_HEADER


def test_log_file_rong_san_thi_van_ghi_header(tao_bot, tmp_path):
    duong_dan = tmp_path / "unknown.csv"
    duong_dan.write_text("", encoding="utf-8")
    tao_bot({}, log_path=duong_dan).reply("câu lạ", {})
    dong = _doc_log(duong_dan)
    assert dong[0] == UNKNOWN_HEADER and len(dong) == 2


def test_log_file_da_co_du_lieu_thi_khong_ghi_lai_header(tao_bot, tmp_path):
    duong_dan = tmp_path / "unknown.csv"
    tao_bot({}, log_path=duong_dan).reply("câu 1", {})
    # Bot mới (giống khởi động lại app) ghi tiếp vào file cũ
    tao_bot({}, log_path=duong_dan).reply("câu 2", {})
    dong = _doc_log(duong_dan)
    assert [d[1] for d in dong] == ["cau", "câu 1", "câu 2"]


def test_log_cau_co_dau_phay_ngoac_kep_xuong_dong_doc_lai_dung(tao_bot, tmp_path):
    cau = 'lương, thưởng "tết"\nra sao'
    tao_bot({}).reply(cau, {})
    dong = _doc_log(tmp_path / "unknown.csv")
    assert len(dong) == 2
    assert dong[1][1:] == [cau, "wifi", "0.3000"]


def test_log_nhan_str_cho_log_path(tmp_path):
    b = IntentBot(ModelGia({}), INTENTS, 0.6, log_path=str(tmp_path / "u.csv"))
    b.reply("câu lạ", {})
    assert (tmp_path / "u.csv").exists()


# ---- hàm phụ ----
@pytest.mark.parametrize("cau, ky_vong", [
    ("con thu bay thi sao", True),
    ("thu bay", True),
    ("", True),
    ("mat khau wifi cua cong ty la gi vay", False),
    ("cho minh hoi ve che do bao hiem cua nhan vien", False),
    ("neu minh di muon thi bi tru luong khong", True),
])
def test_la_cau_noi_tiep(cau, ky_vong):
    assert IntentBot._la_cau_noi_tiep(cau) is ky_vong


# ---- Cặp hỏi–đáp đã dạy (mục "qa") ----

def _bot_qa(tmp_path, bang=None):
    intents = [dict(it) for it in INTENTS]
    intents[1] = {**intents[1], "qa": [{"cau": "mật khẩu mới của công ty là gì",
                                         "tra_loi": "Mật khẩu mới là 88888888."}]}
    return IntentBot(ModelGia(bang or {}), intents, 0.6, log_path=tmp_path / "unknown.csv")


@pytest.mark.parametrize("cau", [
    "mật khẩu mới của công ty là gì",
    "Mật khẩu mới của công ty là gì?",   # khác hoa thường, dấu câu
    "mat khau moi cua cong ty la gi",    # không dấu
    "mật khẩu mới công ty là gì",        # thiếu một từ, vẫn đủ giống
])
def test_cau_gan_giong_cap_hoi_dap_tra_dung_cau_da_day(tmp_path, cau):
    ctx = {}
    assert _bot_qa(tmp_path).reply(cau, ctx) == "Mật khẩu mới là 88888888."
    assert ctx["last_intent"] == "wifi"


def test_cau_khac_xa_cap_hoi_dap_van_di_qua_model(tmp_path):
    bot = _bot_qa(tmp_path, {"wifi dành cho khách": ("wifi", 0.9)})
    assert bot.reply("wifi dành cho khách", {}) == "Khách dùng CTY-Guest."


def test_cap_hoi_dap_khong_ghi_unknown_du_model_khong_chac(tmp_path):
    # ModelGia trả (wifi, 0.3) cho câu lạ: dưới ngưỡng, nhưng câu khớp cặp hỏi–đáp nên không hỏi lại
    bot = _bot_qa(tmp_path)
    assert bot.reply("mat khau moi cua cong ty la gi", {}) != CLARIFY
    assert not (tmp_path / "unknown.csv").exists()


def test_cau_ngan_hon_van_khop_cap_hoi_dap_dai_theo_tu_khoa(tmp_path):
    # Câu đã dạy dài, người dùng hỏi ngắn hơn: so theo từ khóa (TF-IDF) chứ không đòi giống cả câu
    intents = [dict(it) for it in INTENTS]
    # Nhiều câu mẫu có từ chung chung để IDF của chúng thấp, giống dữ liệu thật
    intents[0] = {**intents[0], "patterns": [
        "giờ làm việc thế nào", "mấy giờ được về", "tôi muốn hỏi giờ làm", "tôi muốn về sớm thì sao",
        "tôi muốn đổi ca như thế nào", "liên hệ quản lý như thế nào", "chấm công thì tới đâu",
        "tôi muốn biết lịch làm", "đăng ký làm thêm như thế nào", "tôi muốn nghỉ trưa lâu hơn",
    ],
                  "qa": [{"cau": "Tôi muốn xin việc thì tới đâu và phương thức liên hệ như thế nào?",
                          "tra_loi": "Liên hệ phòng Nhân sự."}]}
    bot = IntentBot(ModelGia({}), intents, 0.6, log_path=None)
    assert bot.reply("tôi muốn xin việc", {}) == "Liên hệ phòng Nhân sự."
    # Chỉ trùng từ chung chung ("tôi muốn") thì không được coi là khớp
    assert bot.reply("tôi muốn hỏi giờ làm", {}) != "Liên hệ phòng Nhân sự."


def test_khong_co_cap_hoi_dap_thi_bo_qua_buoc_so_khop(tmp_path):
    bot = IntentBot(ModelGia({"wifi tên gì": ("wifi", 0.9)}), INTENTS, 0.6, log_path=None)
    assert bot._hoi_dap("wifi ten gi") is None
    assert bot.reply("wifi tên gì", {}) == "Wifi là CTY-Staff."


# ---- điền thời gian vào câu trả lời (chủ đề hoi_tham) ----
def test_dien_thoi_gian_thay_gio_thu_ngay():
    from datetime import datetime

    from bot import GIO_VN, dien_thoi_gian

    luc = datetime(2026, 12, 16, 9, 5, tzinfo=GIO_VN)  # thứ Tư
    assert dien_thoi_gian("Bây giờ là {gio}, {thu} ngày {ngay}.", luc) == \
        "Bây giờ là 09:05, thứ Tư ngày 16/12/2026."


def test_dien_thoi_gian_giu_nguyen_cau_khong_co_cho_trong():
    from bot import dien_thoi_gian

    assert dien_thoi_gian("Giờ làm 8:00 – 17:30 {khác}") == "Giờ làm 8:00 – 17:30 {khác}"


# ---- intent "chi_theo_tu_khoa" (hoi_tham): không có từ khóa thì hỏi lại ----
def _bot_tu_khoa(tmp_path, bang):
    intents = [dict(it) for it in INTENTS]
    intents[1] = {**intents[1], "chi_theo_tu_khoa": True}  # wifi chỉ trả lời theo từ khóa
    return IntentBot(ModelGia(bang), intents, 0.6, log_path=tmp_path / "unknown.csv")


def test_chi_theo_tu_khoa_co_tu_khoa_thi_tra_loi_followup(tmp_path):
    bot = _bot_tu_khoa(tmp_path, {"wifi cho khách": ("wifi", 0.9)})
    ctx = {}
    assert bot.reply("wifi cho khách", ctx) == "Khách dùng CTY-Guest."
    assert ctx["last_intent"] == "wifi"


def test_chi_theo_tu_khoa_khong_co_tu_khoa_thi_hoi_lai_va_ghi_log(tmp_path):
    bot = _bot_tu_khoa(tmp_path, {"giá vàng hôm nay": ("wifi", 0.9)})
    ctx = {}
    assert bot.reply("giá vàng hôm nay", ctx) == CLARIFY
    assert "last_intent" not in ctx
    assert _doc_log(tmp_path / "unknown.csv")[-1][1] == "giá vàng hôm nay"
