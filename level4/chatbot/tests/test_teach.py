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
