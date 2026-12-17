"""Test cho teach.py: hàng chờ dạy bot, duyệt / xóa câu. Dùng file tạm, không đụng data/ thật."""
import json

import pytest

import teach


@pytest.fixture
def duong_dan(tmp_path):
    intents = {"intents": [
        {"tag": "wifi", "patterns": ["pass wifi là gì"], "responses": ["a", "b"], "followups": {}},
        {"tag": "gui_xe", "patterns": ["gửi xe ở đâu"], "responses": ["a", "b"], "followups": {}},
    ]}
    p_intents = tmp_path / "intents.json"
    p_intents.write_text(json.dumps(intents, ensure_ascii=False), encoding="utf-8")
    return p_intents, tmp_path / "logs" / "pending.json"


def _them(cau, tag, duong_dan):
    return teach.them_cho_duyet(cau, tag, *duong_dan)


def test_them_cau_hop_le_vao_hang_cho(duong_dan):
    ok, _ = _them("  mạng   wifi tên gì ", "wifi", duong_dan)
    cho = teach.doc_cho_duyet(duong_dan[1])
    assert ok
    assert [(c["id"], c["cau"], c["tag"]) for c in cho] == [(1, "mạng wifi tên gì", "wifi")]


def test_hang_cho_rong_khi_chua_co_file(tmp_path):
    assert teach.doc_cho_duyet(tmp_path / "khong_co.json") == []


@pytest.mark.parametrize("cau, tag", [
    ("", "wifi"),                 # câu rỗng
    ("   ", "wifi"),              # chỉ có khoảng trắng
    ("câu hỏi mới", "khong_co"),  # tag không tồn tại
    ("câu hỏi mới", ""),          # chưa chọn chủ đề
    ("?!...", "wifi"),            # không có chữ
    ("x" * 201, "wifi"),          # dài quá
])
def test_tu_choi_cau_khong_hop_le(duong_dan, cau, tag):
    ok, _ = _them(cau, tag, duong_dan)
    assert not ok
    assert teach.doc_cho_duyet(duong_dan[1]) == []


def test_tu_choi_cau_bot_da_biet_ke_ca_khac_hoa_thuong_dau_cau(duong_dan):
    ok, thong_bao = _them("PASS WIFI LÀ GÌ?", "gui_xe", duong_dan)
    assert not ok
    assert "wifi" in thong_bao


def test_tu_choi_cau_trung_trong_hang_cho(duong_dan):
    assert _them("mạng wifi tên gì", "wifi", duong_dan)[0]
    assert not _them("Mạng wifi tên gì?", "wifi", duong_dan)[0]
    assert len(teach.doc_cho_duyet(duong_dan[1])) == 1


def test_duyet_them_vao_patterns_va_bo_khoi_hang_cho(duong_dan):
    p_intents, p_cho = duong_dan
    _them("mạng wifi tên gì", "wifi", duong_dan)
    _them("xe máy để đâu", "gui_xe", duong_dan)

    assert teach.duyet([1], p_intents, p_cho) == 1

    data = json.loads(p_intents.read_text(encoding="utf-8"))
    theo_tag = {it["tag"]: it["patterns"] for it in data["intents"]}
    assert theo_tag["wifi"] == ["pass wifi là gì", "mạng wifi tên gì"]
    assert theo_tag["gui_xe"] == ["gửi xe ở đâu"]
    assert [c["id"] for c in teach.doc_cho_duyet(p_cho)] == [2]


def test_id_khong_bi_dung_lai_sau_khi_duyet(duong_dan):
    p_intents, p_cho = duong_dan
    _them("câu một", "wifi", duong_dan)
    _them("câu hai", "wifi", duong_dan)
    teach.duyet([1], p_intents, p_cho)
    _them("câu ba", "wifi", duong_dan)
    assert [c["id"] for c in teach.doc_cho_duyet(p_cho)] == [2, 3]


def test_duyet_cau_da_co_trong_du_lieu_thi_khong_them_lan_nua(duong_dan):
    p_intents, p_cho = duong_dan
    _them("mạng wifi tên gì", "wifi", duong_dan)
    teach.duyet([1], p_intents, p_cho)
    # Ghi tay một câu trùng vào hàng chờ (ví dụ do sửa file bằng tay)
    p_cho.write_text(json.dumps([{"id": 5, "thoi_gian": "", "cau": "Mạng wifi tên gì", "tag": "wifi"}],
                                ensure_ascii=False), encoding="utf-8")

    assert teach.duyet([5], p_intents, p_cho) == 0
    data = json.loads(p_intents.read_text(encoding="utf-8"))
    assert data["intents"][0]["patterns"].count("mạng wifi tên gì") == 1
    assert teach.doc_cho_duyet(p_cho) == []


def test_xoa_chi_bo_khoi_hang_cho_khong_sua_du_lieu(duong_dan):
    p_intents, p_cho = duong_dan
    truoc = p_intents.read_text(encoding="utf-8")
    _them("mạng wifi tên gì", "wifi", duong_dan)
    _them("xe máy để đâu", "gui_xe", duong_dan)

    assert teach.xoa([1, 99], p_cho) == 1
    assert [c["id"] for c in teach.doc_cho_duyet(p_cho)] == [2]
    assert p_intents.read_text(encoding="utf-8") == truoc


# ---- Câu trả lời kèm câu hỏi (cặp hỏi–đáp, mục "qa") ----

def _doc_intents(p_intents):
    return {it["tag"]: it for it in json.loads(p_intents.read_text(encoding="utf-8"))["intents"]}


def test_cau_bot_da_biet_van_gui_duoc_neu_kem_cau_tra_loi(duong_dan):
    ok, _ = teach.them_cho_duyet("pass wifi là gì", "wifi", *duong_dan, tra_loi="Mật khẩu là 88888888.")
    assert ok
    assert teach.doc_cho_duyet(duong_dan[1])[0]["tra_loi"] == "Mật khẩu là 88888888."


def test_tu_choi_cau_tra_loi_dai_qua(duong_dan):
    ok, _ = teach.them_cho_duyet("câu mới", "wifi", *duong_dan, tra_loi="x" * 501)
    assert not ok


def test_duyet_cau_co_tra_loi_ghi_vao_qa_va_patterns(duong_dan):
    p_intents, p_cho = duong_dan
    teach.them_cho_duyet("mật khẩu mới của công ty là gì", "wifi", *duong_dan, tra_loi="Là 88888888.")

    assert teach.duyet([1], p_intents, p_cho) == 1
    wifi = _doc_intents(p_intents)["wifi"]
    assert "mật khẩu mới của công ty là gì" in wifi["patterns"]
    assert wifi["qa"] == [{"cau": "mật khẩu mới của công ty là gì", "tra_loi": "Là 88888888."}]


def test_day_lai_cung_cau_hoi_thi_thay_cau_tra_loi_cu(duong_dan):
    p_intents, p_cho = duong_dan
    teach.them_cho_duyet("mật khẩu mới là gì", "wifi", *duong_dan, tra_loi="Là 88888888.")
    teach.duyet([1], p_intents, p_cho)
    # Gõ không dấu, khác chủ đề: vẫn là cùng câu hỏi -> cặp cũ bị thay, không bị trùng
    teach.them_cho_duyet("mat khau moi la gi", "gui_xe", *duong_dan, tra_loi="Là 77777777.")
    moi = teach.doc_cho_duyet(p_cho)[0]["id"]

    assert teach.duyet([moi], p_intents, p_cho) == 1
    intents = _doc_intents(p_intents)
    assert intents["wifi"]["qa"] == []
    assert intents["gui_xe"]["qa"] == [{"cau": "mat khau moi la gi", "tra_loi": "Là 77777777."}]


def test_duyet_cap_hoi_dap_giong_het_thi_khong_doi_du_lieu(duong_dan):
    p_intents, p_cho = duong_dan
    teach.them_cho_duyet("mật khẩu mới là gì", "wifi", *duong_dan, tra_loi="Là 88888888.")
    teach.duyet([1], p_intents, p_cho)
    teach.them_cho_duyet("Mật khẩu mới là gì?", "wifi", *duong_dan, tra_loi="Là 88888888.")

    moi = teach.doc_cho_duyet(p_cho)[0]["id"]

    assert teach.duyet([moi], p_intents, p_cho) == 0
    assert len(_doc_intents(p_intents)["wifi"]["qa"]) == 1
    assert teach.doc_cho_duyet(p_cho) == []


def test_hang_cho_cu_khong_co_truong_tra_loi_van_duyet_duoc(duong_dan):
    p_intents, p_cho = duong_dan
    p_cho.parent.mkdir(parents=True, exist_ok=True)
    p_cho.write_text(json.dumps([{"id": 1, "thoi_gian": "", "cau": "wifi chậm báo ai", "tag": "wifi"}],
                                ensure_ascii=False), encoding="utf-8")
    assert teach.duyet([1], p_intents, p_cho) == 1
    assert "qa" not in _doc_intents(p_intents)["wifi"]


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
