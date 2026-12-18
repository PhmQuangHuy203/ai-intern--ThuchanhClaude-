"""Test cho các điểm sửa theo REPORT.md mục 6.1 (#7, #8) và 6.3 (#1, #2)."""
import json

import joblib
import pytest

from bot import CLARIFY, EMPTY, IntentBot, load_classifier
from dataset import validate_intents
from test_bot import INTENTS, ModelGia
from train_baseline import save_baseline


class ModelDem(ModelGia):
    """ModelGia có đếm số lần được gọi."""

    def __init__(self, bang):
        super().__init__(bang)
        self.so_lan = 0

    def predict_proba(self, x):
        self.so_lan += 1
        return super().predict_proba(x)


# ---- bot.py: câu chỉ có ký tự đặc biệt ----
@pytest.mark.parametrize("cau", ["???", "👍👍", "!!! ...", "@#$%"])
def test_cau_chi_co_ky_tu_dac_biet_khong_goi_model_khong_ghi_log(tmp_path, cau):
    model = ModelDem({})
    b = IntentBot(model, INTENTS, 0.6, log_path=tmp_path / "unknown.csv")
    ctx = {"last_intent": "wifi"}
    assert b.reply(cau, ctx) == EMPTY
    assert model.so_lan == 0
    assert ctx == {"last_intent": "wifi"}
    assert not (tmp_path / "unknown.csv").exists()


# ---- bot.py: model trả intent không còn trong intents.json ----
def test_intent_khong_con_trong_du_lieu_thi_hoi_lai_khong_loi(tmp_path):
    b = IntentBot(ModelGia({"câu lạ": ("khac_1", 0.95)}), INTENTS, 0.6, log_path=tmp_path / "unknown.csv")
    ctx = {}
    assert b.reply("câu lạ", ctx) == CLARIFY
    assert "last_intent" not in ctx
    assert "khac_1" in (tmp_path / "unknown.csv").read_text(encoding="utf-8")


# ---- bot.load_classifier: đối chiếu tên model với best.json ----
def _ghi_best(thu_muc, name, kieu="baseline"):
    (thu_muc / "best.json").write_text(json.dumps({"name": name, "type": kieu}), encoding="utf-8")


def test_baseline_bi_ghi_de_bang_model_khac_thi_bao_loi(tmp_path):
    _ghi_best(tmp_path, "baseline_char_noaccent")
    save_baseline({"gia": True}, "baseline_word", tmp_path)
    with pytest.raises(ValueError, match="baseline_word"):
        load_classifier(tmp_path)


def test_baseline_dung_ten_thi_nap_binh_thuong(tmp_path):
    _ghi_best(tmp_path, "baseline_char")
    save_baseline({"gia": True}, "baseline_char", tmp_path)
    clf, best = load_classifier(tmp_path)
    assert clf == {"gia": True}
    assert best["name"] == "baseline_char"


def test_model_cu_chua_co_baseline_json_van_nap_duoc(tmp_path):
    _ghi_best(tmp_path, "baseline_char")
    joblib.dump({"cu": 1}, tmp_path / "baseline.joblib")
    clf, _ = load_classifier(tmp_path)
    assert clf == {"cu": 1}


def test_save_baseline_ghi_ca_ten_model(tmp_path):
    save_baseline({"gia": True}, "baseline_char", tmp_path / "con")
    assert json.loads((tmp_path / "con" / "baseline.json").read_text(encoding="utf-8")) == {
        "name": "baseline_char"
    }
    assert (tmp_path / "con" / "baseline.joblib").exists()


# ---- dataset.validate_intents: câu trùng ở hai intent ----
def test_cau_trung_o_hai_intent_bi_bao_loi():
    ds = [
        {"tag": "a", "patterns": ["Giờ làm việc?"], "responses": ["x"]},
        {"tag": "b", "patterns": ["giờ   làm việc"], "responses": ["y"]},
    ]
    assert any("'a'" in l and "'b'" in l for l in validate_intents(ds))


def test_cau_trung_trong_cung_intent_khong_bao_loi_trung_lap():
    ds = [{"tag": "a", "patterns": ["wifi", "Wifi!"], "responses": ["x"]}]
    assert not any("nằm ở cả" in l for l in validate_intents(ds))
