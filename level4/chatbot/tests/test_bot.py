"""Test cho bot.py dùng model giả (không cần train): ngưỡng, ngữ cảnh, followups, log unknown.csv."""
import csv
import json

import numpy as np
import pytest

import bot as bot_mod
from bot import CLARIFY, EMPTY, IntentBot

INTENTS = [
    {"tag": "gio_lam_viec", "patterns": [], "responses": ["Làm từ 8:30 đến 17:30."],
     "followups": {"thứ bảy": "Thứ Bảy nghỉ.", "trưa": "Nghỉ trưa 12:00–13:00."}},
    {"tag": "wifi", "patterns": [], "responses": ["Wifi là CTY-Staff."],
     "followups": {"khách": "Khách dùng CTY-Guest."}},
]


class ModelGia:
    """Model giả: trả xác suất theo bảng câu -> (intent, prob); câu lạ thì (wifi, 0.3)."""

    # Thêm 2 lớp phụ để phần xác suất còn lại chia nhỏ, `p` luôn là xác suất cao nhất
    classes_ = ["gio_lam_viec", "wifi", "khac_1", "khac_2"]

    def __init__(self, bang):
        self.bang = bang

    def predict_proba(self, x):
        intent, p = self.bang.get(x[0], ("wifi", 0.3))
        out = np.full(4, (1 - p) / 3)
        out[self.classes_.index(intent)] = p
        return out[None, :]


@pytest.fixture(autouse=True)
def tat_goi_y(monkeypatch):
    """Tắt hỏi lại có gợi ý: file này kiểm tra hỏi lại chung (CLARIFY); gợi ý chủ đề test ở test_goi_y.py."""
    monkeypatch.setattr(bot_mod, "GOI_Y_MIN", 1.01)


@pytest.fixture
def tao_bot(tmp_path):
    def _tao(bang, threshold=0.6):
        return IntentBot(ModelGia(bang), INTENTS, threshold, log_path=tmp_path / "unknown.csv")
    return _tao


def test_tu_tin_cao_tra_cau_mau_va_nho_intent(tao_bot):
    b = tao_bot({"giờ làm việc?": ("gio_lam_viec", 0.95)})
    ctx = {}
    assert b.reply("giờ làm việc?", ctx) == "Làm từ 8:30 đến 17:30."
    assert ctx["last_intent"] == "gio_lam_viec"


def test_duoi_nguong_thi_hoi_lai_va_ghi_log(tao_bot, tmp_path):
    b = tao_bot({})
    ctx = {}
    assert b.reply("thời tiết hôm nay?", ctx) == CLARIFY
    assert "last_intent" not in ctx
    with open(tmp_path / "unknown.csv", encoding="utf-8") as f:
        dong = list(csv.reader(f))
    assert dong[0] == ["thoi_gian", "cau", "intent_du_doan", "prob"]
    assert dong[1][1:] == ["thời tiết hôm nay?", "wifi", "0.3000"]


def test_header_chi_ghi_mot_lan(tao_bot, tmp_path):
    b = tao_bot({})
    b.reply("abc", {})
    b.reply("xyz", {})
    with open(tmp_path / "unknown.csv", encoding="utf-8") as f:
        assert len(list(csv.reader(f))) == 3


def test_cau_noi_tiep_dung_followups_cua_intent_truoc(tao_bot):
    b = tao_bot({"giờ làm việc?": ("gio_lam_viec", 0.95), "còn thứ Bảy thì sao?": ("wifi", 0.9)})
    ctx = {}
    b.reply("giờ làm việc?", ctx)
    # Có dấu hiệu nối tiếp ("còn", "thì sao") nên ưu tiên ngữ cảnh dù model đoán wifi
    assert b.reply("còn thứ Bảy thì sao?", ctx) == "Thứ Bảy nghỉ."


def test_cau_noi_tiep_go_khong_dau(tao_bot):
    b = tao_bot({"gio lam?": ("gio_lam_viec", 0.95)})
    ctx = {}
    b.reply("gio lam?", ctx)
    assert b.reply("con thu bay thi sao", ctx) == "Thứ Bảy nghỉ."


def test_khong_co_ngu_canh_thi_khong_dung_followups(tao_bot, tmp_path):
    b = tao_bot({})
    assert b.reply("còn thứ Bảy thì sao?", {}) == CLARIFY


def test_followups_khong_khop_nua_tu(tao_bot):
    # "trưa" không được khớp với "trưang" (tránh khớp nhầm nửa từ)
    b = tao_bot({"giờ làm?": ("gio_lam_viec", 0.95)})
    ctx = {}
    b.reply("giờ làm?", ctx)
    assert b.reply("còn trưang", ctx) == CLARIFY


def test_tu_tin_cao_va_co_tu_khoa_thi_tra_followup_cu_the(tao_bot):
    b = tao_bot({"wifi cho khách là gì": ("wifi", 0.9)})
    assert b.reply("wifi cho khách là gì", {}) == "Khách dùng CTY-Guest."


def test_cau_rong(tao_bot):
    assert tao_bot({}).reply("   ", {}) == EMPTY


def test_from_models_doc_best_json_va_nguong(tmp_path, monkeypatch):
    # Dùng model baseline thật nhưng nhỏ, lưu vào thư mục tạm
    import joblib
    from train_baseline import build_pipeline

    pipe = build_pipeline("char_noaccent").fit(["giờ làm", "gio lam viec", "wifi", "mang wifi"],
                                               ["gio_lam_viec", "gio_lam_viec", "wifi", "wifi"])
    joblib.dump(pipe, tmp_path / "baseline.joblib")
    (tmp_path / "best.json").write_text(json.dumps({"name": "baseline_x", "type": "baseline",
                                                    "threshold": 0.42}), encoding="utf-8")
    monkeypatch.setattr(bot_mod, "load_intents", lambda: INTENTS)
    monkeypatch.setattr(bot_mod.config, "THRESHOLD_OVERRIDE", None)
    b = IntentBot.from_models(tmp_path, log_path=None)
    assert b.threshold == 0.42 and b.model_name == "baseline_x"
    assert b.predict("wifi")[0] == "wifi"

    monkeypatch.setattr(bot_mod.config, "THRESHOLD_OVERRIDE", "0.7")
    assert IntentBot.from_models(tmp_path, log_path=None).threshold == 0.7


def test_chua_train_thi_bao_loi_ro_rang(tmp_path):
    with pytest.raises(FileNotFoundError, match="train"):
        IntentBot.from_models(tmp_path)
