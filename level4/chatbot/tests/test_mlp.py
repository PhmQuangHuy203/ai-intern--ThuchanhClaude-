"""Test cho train_mlp.py: MLP học được dữ liệu nhỏ, lặp lại theo seed, lưu/nạp đúng."""
import numpy as np
import pytest

from train_mlp import CONFIGS, MLPClassifier, MLPConfig

X = ["xin chào", "chào bạn", "chao ban nhe", "hello bạn",
     "tạm biệt", "bye nhé", "tam biet ban", "hẹn gặp lại"]
Y = ["chao"] * 4 + ["bye"] * 4
CFG = MLPConfig("thu", hidden=16, lr=1e-2, dropout=0.1, epochs=40, batch_size=4)


def test_co_it_nhat_3_cau_hinh_ten_khong_trung():
    assert len(CONFIGS) >= 3
    assert len({c.name for c in CONFIGS}) == len(CONFIGS)


def test_mlp_hoc_duoc_va_loss_giam():
    m = MLPClassifier(CFG).fit(X, Y)
    assert m.predict(["chào bạn", "tạm biệt"]) == ["chao", "bye"]
    assert m.history["train_loss"][-1] < m.history["train_loss"][0]
    assert len(m.history["train_loss"]) == CFG.epochs


def test_xac_suat_tong_bang_1_va_cot_theo_classes():
    m = MLPClassifier(CFG).fit(X, Y)
    p = m.predict_proba(["xin chào", "bye"])
    assert p.shape == (2, 2)
    assert np.allclose(p.sum(axis=1), 1.0)
    assert m.classes_ == ["bye", "chao"]


def test_cung_seed_cho_ket_qua_giong_nhau():
    a = MLPClassifier(CFG, seed=7).fit(X, Y).predict_proba(["chào nhé"])
    b = MLPClassifier(CFG, seed=7).fit(X, Y).predict_proba(["chào nhé"])
    assert np.allclose(a, b)


def test_co_validation_thi_ghi_val_loss():
    m = MLPClassifier(CFG).fit(X[:3] + X[4:7], Y[:3] + Y[4:7], [X[3], X[7]], [Y[3], Y[7]])
    assert len(m.history["val_loss"]) == CFG.epochs


def test_luu_va_nap_lai_cho_cung_xac_suat(tmp_path):
    m = MLPClassifier(CFG).fit(X, Y)
    m.save(tmp_path, prefix="mlp")
    for ten in ("mlp.pt", "mlp.json", "mlp_vectorizer.joblib"):
        assert (tmp_path / ten).exists()
    m2 = MLPClassifier.load(tmp_path, prefix="mlp")
    assert m2.classes_ == m.classes_
    assert np.allclose(m2.predict_proba(["hẹn gặp lại"]), m.predict_proba(["hẹn gặp lại"]))


def test_vectorizer_chi_fit_tren_du_lieu_train():
    m = MLPClassifier(CFG).fit(X, Y)
    m.predict(["lương tháng này"])
    assert not any("luong" in t for t in m.vectorizer.vocabulary_)


@pytest.mark.parametrize("sai", ["abc"])
def test_vectorizer_sai_bao_loi(sai):
    with pytest.raises(ValueError):
        MLPClassifier(MLPConfig("x", vectorizer=sai)).fit(X, Y)
