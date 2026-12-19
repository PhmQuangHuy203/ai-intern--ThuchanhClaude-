"""Test hỏi lại có gợi ý chủ đề (bot.py): chọn chủ đề gợi ý, chọn bằng số / tên / "đúng", gợi ý hết hạn."""
import numpy as np
import pytest

from bot import CLARIFY, GOI_Y_MIN, IntentBot, cau_goi_y, ten_chu_de

INTENTS = [
    {"tag": "luong_thuong", "patterns": [], "responses": ["Lương trả ngày 5."],
     "followups": {"tháng 13": "Thưởng tháng 13 bằng một tháng lương."}},
    {"tag": "tang_ca", "patterns": [], "responses": ["OT ngày thường 150%."], "followups": {}},
    {"tag": "wifi", "patterns": [], "responses": ["Wifi là LongDoid."], "followups": {}},
    {"tag": "chao_hoi", "patterns": [], "responses": ["Xin chào!"], "followups": {}},
    {"tag": "hoi_tham", "chi_theo_tu_khoa": True, "patterns": [], "responses": ["Mình khỏe."],
     "followups": {"mấy giờ": "Bây giờ là {gio}."}},
]


class ModelGia:
    """Model giả: câu -> xác suất từng lớp (dict); lớp không ghi thì chia đều phần còn lại."""

    classes_ = ["luong_thuong", "tang_ca", "wifi", "chao_hoi", "hoi_tham"]

    def __init__(self, bang):
        self.bang = bang

    def predict_proba(self, x):
        xs = self.bang.get(x[0], {"wifi": 0.95})
        con_lai = [c for c in self.classes_ if c not in xs]
        phan_con = (1 - sum(xs.values())) / len(con_lai) if con_lai else 0
        return np.array([[xs.get(c, phan_con) for c in self.classes_]])


@pytest.fixture
def tao_bot(tmp_path):
    def _tao(bang, threshold=0.7):
        return IntentBot(ModelGia(bang), INTENTS, threshold, log_path=tmp_path / "unknown.csv")
    return _tao


CAU_MO_HO = "thuong tang ca thang 13 tinh sao"  # model phân vân giữa lương thưởng và tăng ca
BANG_2 = {CAU_MO_HO: {"luong_thuong": 0.45, "tang_ca": 0.40}}


def test_duoi_nguong_co_hai_chu_de_kha_nang_thi_goi_y_ca_hai(tao_bot, tmp_path):
    b, ctx = tao_bot(BANG_2), {}
    tl = b.reply(CAU_MO_HO, ctx)
    assert tl == cau_goi_y(["luong_thuong", "tang_ca"])
    assert "1. lương thưởng" in tl and "2. làm thêm giờ" in tl
    assert ctx["goi_y"]["tags"] == ["luong_thuong", "tang_ca"]
    # Vẫn ghi log câu chưa hiểu để bổ sung dữ liệu
    assert CAU_MO_HO in (tmp_path / "unknown.csv").read_text(encoding="utf-8")


def test_go_so_chon_goi_y_va_tra_loi_theo_cau_goc(tao_bot):
    b, ctx = tao_bot(BANG_2), {}
    b.reply(CAU_MO_HO, ctx)
    # Câu gốc có "tháng 13" -> dùng followups của chủ đề được chọn, không phải câu mẫu chung
    assert b.reply("1", ctx) == "Thưởng tháng 13 bằng một tháng lương."
    assert ctx["last_intent"] == "luong_thuong"
    assert "goi_y" not in ctx


@pytest.mark.parametrize("chon", ["2", "số 2", "cái 2", "làm thêm giờ", "lam them gio", "Làm thêm giờ"])
def test_chon_goi_y_bang_so_hoac_ten_chu_de(tao_bot, chon):
    b, ctx = tao_bot(BANG_2), {}
    b.reply(CAU_MO_HO, ctx)
    assert b.reply(chon, ctx) == "OT ngày thường 150%."
    assert ctx["last_intent"] == "tang_ca"


def test_bam_nut_gui_ten_chu_de_dai_co_ngoac(tao_bot):
    """Nút trong app gửi đúng nhãn (tên chủ đề), kể cả tên có dấu ngoặc, dấu phẩy."""
    bang = {"loi may": {"wifi": 0.5, "tang_ca": 0.3}}
    b, ctx = tao_bot(bang), {}
    b.reply("loi may", ctx)
    assert b.reply(ten_chu_de("wifi"), ctx) == "Wifi là LongDoid."


def test_so_ngoai_danh_sach_thi_xu_ly_nhu_cau_moi(tao_bot):
    b, ctx = tao_bot({**BANG_2, "3": {"chao_hoi": 0.9}}), {}
    b.reply(CAU_MO_HO, ctx)
    assert b.reply("3", ctx) == "Xin chào!"
    assert "goi_y" not in ctx


def test_goi_y_chi_co_hieu_luc_cho_cau_ke_tiep(tao_bot):
    b, ctx = tao_bot(BANG_2), {}
    b.reply(CAU_MO_HO, ctx)
    assert b.reply("pass wifi", ctx) == "Wifi là LongDoid."  # hỏi câu khác -> bỏ gợi ý
    assert "goi_y" not in ctx
    # "1" lúc này không còn là chọn gợi ý: model giả coi là wifi chắc chắn
    assert b.reply("1", ctx) == "Wifi là LongDoid."


def test_mot_goi_y_thi_hoi_co_phai_va_nhan_dong_y(tao_bot):
    bang = {"ot sao": {"tang_ca": 0.5}}  # 4 lớp còn lại mỗi lớp 0.125 < GOI_Y_MIN
    b, ctx = tao_bot(bang), {}
    tl = b.reply("ot sao", ctx)
    assert tl == cau_goi_y(["tang_ca"]) and "Có phải bạn hỏi về **làm thêm giờ**" in tl
    assert b.reply("đúng rồi", ctx) == "OT ngày thường 150%."


def test_dong_y_khong_dung_khi_co_hai_goi_y(tao_bot):
    b, ctx = tao_bot({**BANG_2, "đúng": {"chao_hoi": 0.9}}), {}
    b.reply(CAU_MO_HO, ctx)
    assert b.reply("đúng", ctx) == "Xin chào!"  # không biết đúng cái nào -> xử lý như câu mới


def test_khong_chu_de_nao_du_kha_nang_thi_hoi_lai_chung(tao_bot):
    bang = {"ai viet truyen kieu": {c: 0.2 for c in ModelGia.classes_}}
    assert max(bang["ai viet truyen kieu"].values()) < GOI_Y_MIN
    b, ctx = tao_bot(bang), {}
    assert b.reply("ai viet truyen kieu", ctx) == CLARIFY
    assert "goi_y" not in ctx


def test_khong_goi_y_chu_de_chao_hoi_va_chu_de_chi_theo_tu_khoa(tao_bot):
    bang = {"hmm": {"chao_hoi": 0.4, "hoi_tham": 0.35, "wifi": 0.25}}
    b, ctx = tao_bot(bang), {}
    assert b.reply("hmm", ctx) == cau_goi_y(["wifi"])
    assert ctx["goi_y"]["tags"] == ["wifi"]


def test_cau_chi_co_so_ma_khong_co_goi_y_dang_cho_thi_hoi_lai_chung(tao_bot):
    b, ctx = tao_bot({"1": {"tang_ca": 0.5}}), {}
    assert b.reply("1", ctx) == CLARIFY
    assert "goi_y" not in ctx


def test_tren_nguong_khong_goi_y(tao_bot):
    b, ctx = tao_bot({"luong": {"luong_thuong": 0.9}}), {}
    assert b.reply("luong", ctx) == "Lương trả ngày 5."
    assert "goi_y" not in ctx


def test_xep_hang_giam_dan_va_predict_lay_dau_bang(tao_bot):
    b = tao_bot(BANG_2)
    xh = b.xep_hang(CAU_MO_HO)
    assert [t for t, _ in xh[:2]] == ["luong_thuong", "tang_ca"]
    assert all(xh[i][1] >= xh[i + 1][1] for i in range(len(xh) - 1))
    assert b.predict(CAU_MO_HO) == xh[0]
