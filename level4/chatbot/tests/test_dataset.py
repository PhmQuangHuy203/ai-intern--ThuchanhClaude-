"""Test cho dataset.py: dữ liệu thật đạt yêu cầu đề bài và cách chia tập đúng."""
from collections import Counter

import config
from dataset import load_intents, load_oos, nhom_cau, split_data, to_xy, validate_intents
from preprocess import normalize, remove_accents


def _intent(tag, n_pat=15, n_res=2):
    return {
        "tag": tag,
        "patterns": [f"câu {tag} số {i}" for i in range(n_pat)],
        "responses": [f"trả lời {i}" for i in range(n_res)],
    }


# ---- Dữ liệu thật trong data/ ----

def test_intents_that_hop_le_theo_de_bai():
    assert validate_intents(load_intents()) == []


def test_moi_intent_co_cau_khong_dau():
    # Đề bài yêu cầu thêm câu không dấu để bot hiểu người gõ không dấu
    for it in load_intents():
        khong_dau = [p for p in it["patterns"] if remove_accents(p) == p]
        assert len(khong_dau) >= 3, it["tag"]


def test_oos_khong_trung_cau_mau():
    mau = {normalize(p) for it in load_intents() for p in it["patterns"]}
    oos = load_oos()
    assert len(oos) >= 20
    assert not mau & {normalize(c) for c in oos}


# ---- validate_intents ----

def test_validate_bao_loi_khi_thieu_intent():
    loi = validate_intents([_intent(f"t{i}") for i in range(3)])
    assert any("ít nhất" in l and "intent" in l for l in loi)


def test_validate_bao_loi_thieu_cau_mau_va_cau_tra_loi():
    ds = [_intent(f"t{i}") for i in range(config.MIN_INTENTS)]
    ds[0] = _intent("t0", n_pat=5)
    ds[1] = _intent("t1", n_res=4)
    loi = validate_intents(ds)
    assert any("'t0'" in l for l in loi)
    assert any("'t1'" in l for l in loi)


def test_validate_bao_loi_tag_trung():
    ds = [_intent(f"t{i}") for i in range(config.MIN_INTENTS)] + [_intent("t0")]
    assert any("bị lặp" in l for l in validate_intents(ds))


# ---- to_xy và split_data ----

def test_to_xy_bo_cau_trung_sau_chuan_hoa():
    ds = [{"tag": "a", "patterns": ["Xin chào!", "xin chào", "  "]},
          {"tag": "b", "patterns": ["XIN CHÀO?", "tạm biệt"]}]
    texts, labels = to_xy(ds)
    assert texts == ["Xin chào!", "tạm biệt"]
    assert labels == ["a", "b"]


def test_split_80_20_co_stratify():
    texts, labels = to_xy(load_intents())
    sp = split_data(texts, labels)
    # Chia theo nhóm nên kích thước test chỉ xấp xỉ 20% (nhóm 2 câu không bị cắt đôi)
    assert abs(len(sp.x_test) - len(texts) * 0.2) <= len(texts) * 0.03
    assert sorted(sp.x_train + sp.x_test) == sorted(texts)
    dem_test = Counter(sp.y_test)
    # Intent nào cũng có mặt trong tập test, và mỗi intent có khoảng 20% số câu ở tập test
    # (các intent có số câu khác nhau nên so tỷ lệ, không so số câu tuyệt đối)
    assert set(dem_test) == set(labels)
    dem_tong = Counter(labels)
    for tag, so_cau in dem_tong.items():
        assert abs(dem_test[tag] / so_cau - 0.2) <= 0.08, tag


def test_split_khong_tach_cau_co_dau_va_khong_dau():
    texts, labels = to_xy(load_intents())
    sp = split_data(texts, labels)
    assert not set(nhom_cau(sp.x_train)) & set(nhom_cau(sp.x_test))


def test_split_co_dinh_theo_seed():
    texts, labels = to_xy(load_intents())
    assert split_data(texts, labels, seed=1).x_test == split_data(texts, labels, seed=1).x_test
    assert split_data(texts, labels, seed=1).x_test != split_data(texts, labels, seed=2).x_test


def test_nhom_cau_gom_ban_co_dau_va_khong_dau():
    assert nhom_cau(["Tạm biệt!", "tam biet", "Bye bot"]) == ["tam biet", "tam biet", "bye bot"]


def test_split_khong_trung_cau_giua_train_va_test():
    texts, labels = to_xy(load_intents())
    sp = split_data(texts, labels)
    train = {normalize(t) for t in sp.x_train}
    assert not train & {normalize(t) for t in sp.x_test}


def test_split_cung_seed_cho_cung_ket_qua():
    texts, labels = to_xy(load_intents())
    assert split_data(texts, labels, seed=1) == split_data(texts, labels, seed=1)
    assert split_data(texts, labels, seed=1) != split_data(texts, labels, seed=2)
