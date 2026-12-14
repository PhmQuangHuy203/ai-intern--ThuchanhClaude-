"""Test cho train_baseline.py và evaluate.py (dữ liệu nhỏ tự tạo, chạy nhanh)."""
import json

import numpy as np
import pytest

import evaluate as ev
from train_baseline import KINDS, build_pipeline

X = ["xin chào", "chào bạn", "chao ban nhe", "hello bạn",
     "tạm biệt", "bye nhé", "tam biet ban", "hẹn gặp lại"]
Y = ["chao"] * 4 + ["bye"] * 4


# ---- evaluate ----

def test_evaluate_dung_het():
    m = ev.evaluate(["a", "b", "b"], ["a", "b", "b"], ["a", "b"])
    assert m["accuracy"] == 1.0
    assert m["macro_f1"] == 1.0
    assert m["confusion_matrix"] == [[1, 0], [0, 2]]


def test_evaluate_confusion_theo_thu_tu_labels():
    # Hàng = nhãn thật, cột = nhãn dự đoán, theo thứ tự `labels` truyền vào
    m = ev.evaluate(["a", "b"], ["b", "b"], ["b", "a"])
    assert m["confusion_matrix"] == [[1, 0], [1, 0]]
    assert m["per_intent"]["a"]["recall"] == 0.0
    assert m["per_intent"]["b"]["support"] == 1


def test_reject_rate():
    assert ev.reject_rate([0.9, 0.5, 0.3, 0.7], 0.6) == 0.5
    assert ev.reject_rate([], 0.6) == 0.0


def test_luu_confusion_matrix_va_json(tmp_path):
    png = ev.save_confusion_matrix(["a", "b"], ["a", "a"], ["a", "b"], tmp_path / "cm.png", "thử")
    assert png.stat().st_size > 0
    p = ev.save_json({"intent": "nghỉ_phép"}, tmp_path / "m.json")
    assert json.loads(p.read_text(encoding="utf-8")) == {"intent": "nghỉ_phép"}


# ---- build_pipeline ----

@pytest.mark.parametrize("kind", KINDS)
def test_pipeline_hoc_duoc_va_tra_xac_suat(kind):
    pipe = build_pipeline(kind).fit(X, Y)
    assert list(pipe.predict(["chào bạn"])) == ["chao"]
    proba = pipe.predict_proba(["tạm biệt nhé"])
    assert proba.shape == (1, 2)
    assert np.isclose(proba.sum(), 1.0)


def test_vectorizer_chi_hoc_tu_vung_tren_train():
    # Từ chỉ có ở câu đưa vào predict không được lọt vào từ vựng (không rò rỉ dữ liệu)
    pipe = build_pipeline("word").fit(X, Y)
    pipe.predict(["lương_thưởng tháng này"])
    assert not any("lương" in t for t in pipe.named_steps["tfidf"].vocabulary_)


def test_kieu_vectorizer_sai_bao_loi():
    with pytest.raises(ValueError):
        build_pipeline("abc")


# ---- chọn ngưỡng (evaluate.threshold_table / choose_threshold) ----

def test_bang_nguong_tinh_dung_ty_le():
    labels = ["a", "b"]
    proba = np.array([[0.9, 0.1], [0.4, 0.6], [0.55, 0.45]])
    bang = ev.threshold_table(proba, ["a", "b", "b"], labels, [0.3, 0.7], grid=[0.5])
    r = bang[0]
    assert r["valid_answered_correct"] == pytest.approx(2 / 3)  # câu 3 đoán sai
    assert r["valid_rejected"] == 0.0
    assert r["oos_rejected"] == 0.5
    assert r["score"] == pytest.approx((2 / 3 + 0.5) / 2)


def test_chon_nguong_nho_nhat_gan_diem_cao_nhat():
    bang = [{"threshold": 0.5, "score": 0.70}, {"threshold": 0.6, "score": 0.795},
            {"threshold": 0.7, "score": 0.80}, {"threshold": 0.8, "score": 0.81}]
    assert ev.choose_threshold(bang, tolerance=0.02) == 0.6
    assert ev.choose_threshold(bang, tolerance=0.0) == 0.8


def test_cross_val_proba_khong_du_doan_cau_da_hoc():
    labels = ["chao", "bye"]
    oof = ev.cross_val_proba(lambda: build_pipeline("char"), X, Y, labels, folds=4, seed=0)
    assert oof.shape == (len(X), 2)
    assert np.allclose(oof.sum(axis=1), 1.0)  # mọi câu đều được dự đoán đúng một lần
