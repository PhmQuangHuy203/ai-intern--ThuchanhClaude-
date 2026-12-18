"""Test cho teach.py: xem và sửa câu trả lời. Dùng file tạm, không đụng data/ thật."""
import json

import pytest

import teach


# ---- Sửa câu trả lời ----

@pytest.fixture
def p_sua(tmp_path):
    intents = {"intents": [
        {"tag": "wifi", "patterns": ["pass wifi là gì"], "responses": ["chung 1", "chung 2"],
         "followups": {"khách": "wifi khách", "tên": "tên mạng"},
         "qa": [{"cau": "mk: wifi?", "tra_loi": "88"}, {"cau": "mật khẩu mạng", "tra_loi": "88"}]},
        {"tag": "hoi_tham", "patterns": ["mấy giờ"], "responses": ["x", "y"], "chi_theo_tu_khoa": True},
    ]}
    p = tmp_path / "intents.json"
    p.write_text(json.dumps(intents, ensure_ascii=False), encoding="utf-8")
    return p


def test_ds_cau_tra_loi_du_ba_loai(p_sua):
    assert [(m, c) for m, _, c in teach.ds_cau_tra_loi("wifi", p_sua)] == [
        ("responses:0", "chung 1"), ("responses:1", "chung 2"),
        ("followups:khách", "wifi khách"), ("followups:tên", "tên mạng"),
        ("qa:mk: wifi?", "88"), ("qa:mật khẩu mạng", "88"),
    ]
    assert teach.ds_cau_tra_loi("khong_co", p_sua) == []
    assert "không dùng" in teach.ds_cau_tra_loi("hoi_tham", p_sua)[0][1]


@pytest.mark.parametrize("vi_tri", range(6))
def test_sua_chi_doi_dung_mot_muc(p_sua, vi_tri):
    truoc = teach.ds_cau_tra_loi("wifi", p_sua)
    ok, _ = teach.sua_cau_tra_loi("wifi", truoc[vi_tri][0], truoc[vi_tri][2], "  câu mới ", p_sua)
    sau = teach.ds_cau_tra_loi("wifi", p_sua)
    assert ok
    assert [i for i in range(6) if truoc[i] != sau[i]] == [vi_tri]
    assert sau[vi_tri][2] == "câu mới"


def test_sua_nhac_muc_con_cau_tra_loi_cu(p_sua):
    _, tb = teach.sua_cau_tra_loi("wifi", "qa:mk: wifi?", "88", "99", p_sua)
    assert "mật khẩu mạng" in tb
    _, tb = teach.sua_cau_tra_loi("wifi", "qa:mật khẩu mạng", "88", "99", p_sua)
    assert "vẫn còn" not in tb


@pytest.mark.parametrize("tag, muc, cu, moi", [
    ("", "responses:0", "chung 1", "mới"),
    ("wifi", "", "", "mới"),
    ("khong_co", "responses:0", "chung 1", "mới"),
    ("wifi", "responses:9", "chung 1", "mới"),
    ("wifi", "responses:0", "bản cũ người khác đã sửa", "mới"),
    ("wifi", "responses:0", "chung 1", "   "),
    ("wifi", "responses:0", "chung 1", "chung 1"),
    ("wifi", "responses:0", "chung 1", "x" * (teach.MAX_TRA_LOI + 1)),
])
def test_sua_khong_hop_le_thi_giu_nguyen_file(p_sua, tag, muc, cu, moi):
    truoc = p_sua.read_bytes()
    ok, _ = teach.sua_cau_tra_loi(tag, muc, cu, moi, p_sua)
    assert not ok
    assert p_sua.read_bytes() == truoc


def test_bot_dung_cau_moi_va_giu_model(p_sua):
    from bot import IntentBot
    from dataset import load_intents

    cu = IntentBot(object(), load_intents(p_sua), 0.35, log_path=None)
    cu.model_name = "m"
    teach.sua_cau_tra_loi("wifi", "qa:mật khẩu mạng", "88", "99", p_sua)
    moi = cu.voi_du_lieu(load_intents(p_sua))
    assert moi.reply("mật khẩu mạng", {}) == "99"
    assert (moi.classifier, moi.threshold, moi.model_name) == (cu.classifier, 0.35, "m")
