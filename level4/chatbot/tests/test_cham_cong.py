"""Test cham_cong.py: nhân viên, PIN, vào ca / tan ca, khóa khi sai PIN, bảng công, xuất Excel."""
import json
from datetime import datetime

import pytest

import cham_cong as cc
from config import GIO_VN


def _luc(ngay: int, gio: int, phut: int = 0) -> datetime:
    return datetime(2026, 12, ngay, gio, phut, tzinfo=GIO_VN)  # 14/12/2026 là thứ Hai


@pytest.fixture(autouse=True)
def don_tam(tmp_path, monkeypatch):
    """Không đọc logs/xin_nghi.json thật: đơn xin nghỉ của test nằm ở file tạm."""
    p = tmp_path / "xin_nghi.json"
    goc = cc.don_da_duyet
    monkeypatch.setattr(cc, "don_da_duyet", lambda path=None: goc(p))
    return p


def _ghi_don(p, *don):
    """Ghi các đơn (loai, tu, den, gio_den, trang_thai[, ma]) vào file đơn tạm."""
    ds = [{"id": i, "ma": (d[5] if len(d) > 5 else "NV001"), "ten": "Nguyễn Văn A", "loai": d[0],
           "tu_ngay": d[1], "den_ngay": d[2], "so_ngay": 1, "gio_den": d[3], "ly_do": "x",
           "trang_thai": d[4], "ghi_chu": "", "gui_luc": "2026-12-01T08:00:00"} for i, d in enumerate(don, 1)]
    p.write_text(json.dumps(ds, ensure_ascii=False), encoding="utf-8")
    return ds


@pytest.fixture
def duong_dan(tmp_path):
    cc._sai_pin.clear()
    nv, log = tmp_path / "nhan_vien.json", tmp_path / "cham_cong.csv"
    assert cc.luu_nhan_vien("nv001", "Nguyễn Văn A", "1234", nv)[0]
    yield nv, log
    cc._sai_pin.clear()


def _cham(duong_dan, loai, luc, ma="NV001", pin="1234"):
    nv, log = duong_dan
    _, ok, tb = cc.cham_nhan_dien(ma, pin, loai, nv, log, luc=luc)
    return ok, tb


# ---- nhân viên và PIN ----
def test_pin_duoc_bam_khong_luu_pin_goc(duong_dan):
    noi_dung = duong_dan[0].read_text(encoding="utf-8")
    assert "1234" not in noi_dung
    assert json.loads(noi_dung)["NV001"]["pin"].startswith("pbkdf2$")


def test_ma_nhan_vien_khong_phan_biet_hoa_thuong(duong_dan):
    assert cc.xac_thuc("Nv001", "1234", duong_dan[0])[0] == {"ma": "NV001", "ten": "Nguyễn Văn A"}


@pytest.mark.parametrize("ma, ten, pin", [
    ("NV 01", "A", "1234"),     # mã có dấu cách
    ("NV002", "", "1234"),      # thiếu tên
    ("NV002", "B", "12a4"),     # PIN có chữ
    ("NV002", "B", "123"),      # PIN quá ngắn
    ("NV002", "B", ""),         # nhân viên mới thiếu PIN
])
def test_luu_nhan_vien_tu_choi_du_lieu_sai(duong_dan, ma, ten, pin):
    assert not cc.luu_nhan_vien(ma, ten, pin, duong_dan[0])[0]


def test_sua_ten_de_trong_pin_thi_giu_pin_cu(duong_dan):
    assert cc.luu_nhan_vien("NV001", "Nguyễn Văn B", "", duong_dan[0])[0]
    assert cc.xac_thuc("NV001", "1234", duong_dan[0])[0]["ten"] == "Nguyễn Văn B"


def test_xoa_nhan_vien_thi_khong_cham_duoc_nua(duong_dan):
    assert cc.xoa_nhan_vien("NV001", duong_dan[0])[0]
    assert cc.bang_nhan_vien(duong_dan[0]) == []
    assert not _cham(duong_dan, "vao", _luc(14, 8))[0]


def test_sai_pin_nhieu_lan_thi_bi_khoa_roi_mo_lai(duong_dan):
    nv = duong_dan[0]
    t = [1000.0]
    for _ in range(cc.SAI_TOI_DA):
        assert cc.xac_thuc("NV001", "0000", nv, bay_gio=lambda: t[0])[0] is None
    nv_dung, loi = cc.xac_thuc("NV001", "1234", nv, bay_gio=lambda: t[0])
    assert nv_dung is None and "tạm khóa" in loi  # đúng PIN cũng bị chặn khi đang khóa
    t[0] += cc.KHOA_GIAY + 1
    assert cc.xac_thuc("NV001", "1234", nv, bay_gio=lambda: t[0])[0] is not None


def test_sai_ma_va_sai_pin_cung_mot_thong_bao(duong_dan):
    assert cc.xac_thuc("KHONGCO", "1234", duong_dan[0])[1] == cc.xac_thuc("NV001", "9999", duong_dan[0])[1]


# ---- vào ca / tan ca ----
def test_vao_ca_dung_gio_khong_bao_muon(duong_dan):
    ok, tb = _cham(duong_dan, "vao", _luc(14, 8, 20))
    assert ok and "08:20" in tb and "muộn" not in tb


def test_vao_ca_muon_bao_so_phut(duong_dan):
    ok, tb = _cham(duong_dan, "vao", _luc(14, 8, 45))
    assert ok and "đi muộn 15 phút" in tb


def test_vao_ca_hai_lan_trong_ngay_bi_tu_choi(duong_dan):
    assert _cham(duong_dan, "vao", _luc(14, 8))[0]
    ok, tb = _cham(duong_dan, "vao", _luc(14, 9))
    assert not ok and "08:00" in tb
    assert _cham(duong_dan, "vao", _luc(15, 8))[0]  # sang ngày mới thì vào được


def test_tan_ca_khi_chua_vao_ca_bi_tu_choi(duong_dan):
    ok, tb = _cham(duong_dan, "ra", _luc(14, 17, 30))
    assert not ok and "chưa vào ca" in tb


def test_tan_ca_tinh_gio_lam_tru_nghi_trua(duong_dan):
    _cham(duong_dan, "vao", _luc(14, 8, 30))
    ok, tb = _cham(duong_dan, "ra", _luc(14, 17, 30))
    assert ok and "8 giờ 00 phút" in tb and "sớm" not in tb


def test_tan_ca_som_va_cap_nhat_lan_hai(duong_dan):
    _cham(duong_dan, "vao", _luc(14, 8, 30))
    ok, tb = _cham(duong_dan, "ra", _luc(14, 17))
    assert ok and "Về sớm 30 phút" in tb
    ok, tb = _cham(duong_dan, "ra", _luc(14, 18))
    assert ok and "lần trước 17:00" in tb


def test_sai_pin_khong_ghi_luot_cham(duong_dan):
    assert not _cham(duong_dan, "vao", _luc(14, 8), pin="9999")[0]
    assert cc.doc_luot(duong_dan[1]) == []


# ---- bảng công ----
def test_bang_cong_va_tong_hop(duong_dan):
    nv, log = duong_dan
    cc.luu_nhan_vien("NV002", "Trần Thị B", "5678", nv)
    _cham(duong_dan, "vao", _luc(14, 8, 40))           # muộn 10 phút
    _cham(duong_dan, "ra", _luc(14, 17, 30))
    _cham(duong_dan, "vao", _luc(15, 8, 0))
    _cham(duong_dan, "ra", _luc(15, 11, 0))            # về sớm, không trùng nghỉ trưa
    _cham(duong_dan, "vao", _luc(16, 8, 0), "NV002", "5678")  # chưa tan ca
    _cham(duong_dan, "vao", _luc(19, 9, 0))            # thứ Bảy
    _cham(duong_dan, "ra", _luc(19, 12, 30))           # trùng 30 phút nghỉ trưa

    bang = cc.bang_cong(cc.doc_luot(log), "2026-12")
    assert [d[:2] for d in bang] == [["14/12/2026", "NV001"], ["15/12/2026", "NV001"],
                                     ["16/12/2026", "NV002"], ["19/12/2026", "NV001"]]
    assert bang[0][3:8] == ["08:40", "17:30", 7.83, 10, 0]
    assert bang[1][5:8] == [3.0, 0, 390]
    assert bang[2][4:] == ["", "", 0, "", "Chưa tan ca"]
    assert bang[3][5] == 3.0 and "Cuối tuần" in bang[3][8]

    tong = cc.tong_hop(bang)
    assert tong == [["NV001", "Nguyễn Văn A", 3, 13.83, 2, 2, 0, 0, 0],
                    ["NV002", "Trần Thị B", 1, 0, 0, 0, 1, 0, 0]]
    assert cc.bang_cong(cc.doc_luot(log), "2026-11") == []
    assert [d[1] for d in cc.bang_cong(cc.doc_luot(log), "2026-12", "nv002")] == ["NV002"]


def test_lich_su_can_dung_pin(duong_dan):
    nv, log = duong_dan
    _cham(duong_dan, "vao", _luc(14, 8, 30))
    assert cc.lich_su("NV001", "0000", "2026-12", nv, log)[0] is False
    ok, tb, bang = cc.lich_su("NV001", "1234", "2026-12", nv, log)
    assert ok and len(bang) == 1 and "1 ngày công" in tb


def test_xuat_excel_hai_sheet(duong_dan, tmp_path):
    from openpyxl import load_workbook

    _cham(duong_dan, "vao", _luc(14, 8, 30))
    _cham(duong_dan, "ra", _luc(14, 17, 30))
    bang = cc.bang_cong(cc.doc_luot(duong_dan[1]), "2026-12")
    duong = cc.xuat_excel(bang, cc.tong_hop(bang), tmp_path / "out" / "cc.xlsx")
    wb = load_workbook(duong)
    assert wb.sheetnames == ["Tổng hợp", "Chi tiết"]
    assert [o.value for o in wb["Chi tiết"][1]] == cc.COT_BANG
    assert wb["Chi tiết"]["B2"].value == "NV001" and wb["Tổng hợp"]["D2"].value == 8.0


# ---- hỏi trong chat: "hôm nay tôi chấm công chưa?" ----
from preprocess import normalize_no_accents  # noqa: E402


@pytest.mark.parametrize("cau", [
    "hôm nay tôi chấm công chưa?", "Tôi đã chấm công chưa", "hom nay toi cham cong roi chua",
    "nay em check in chưa nhỉ", "sáng nay tôi vào ca lúc mấy giờ?", "mình tan ca chưa",
    "em checkin chua", "tôi quẹt thẻ chưa",
])
def test_nhan_ra_cau_tra_cuu(cau):
    assert cc.la_cau_tra_cuu(normalize_no_accents(cau))


@pytest.mark.parametrize("cau", [
    "Quên chấm công thì phải làm sao?", "Chưa chấm công thì bị gì?", "chấm công bằng gì",
    "giờ làm việc thế nào", "Chấm công ở đâu?", "đi muộn có bị trừ lương không",
])
def test_khong_nham_cau_hoi_quy_dinh(cau):
    assert not cc.la_cau_tra_cuu(normalize_no_accents(cau))


def test_trang_thai_chua_vao_ca(duong_dan):
    nv, log = duong_dan
    tb = cc.trang_thai_hom_nay("nv001", log, _luc(14, 9), nv)
    assert "Nguyễn Văn A" in tb and "chưa chấm công" in tb and "thứ Hai 14/12/2026" in tb


def test_trang_thai_da_vao_chua_ra_va_da_ra(duong_dan):
    nv, log = duong_dan
    _cham(duong_dan, "vao", _luc(14, 8, 40))
    tb = cc.trang_thai_hom_nay("NV001", log, _luc(14, 10), nv)
    assert "08:40" in tb and "muộn 10 phút" in tb and "chưa tan ca" in tb
    _cham(duong_dan, "ra", _luc(14, 17, 30))
    tb = cc.trang_thai_hom_nay("NV001", log, _luc(14, 18), nv)
    assert "tan ca lúc **17:30**" in tb and "7 giờ 50 phút" in tb
    # Hôm sau chưa chấm thì báo chưa chấm, không lấy dữ liệu hôm trước
    assert "chưa chấm công" in cc.trang_thai_hom_nay("NV001", log, _luc(15, 9), nv)


def test_cham_nhan_dien_tra_ve_nhan_vien_ca_khi_bi_tu_choi(duong_dan):
    nv, log = duong_dan
    assert cc.cham_nhan_dien("NV001", "9999", "vao", nv, log, _luc(14, 8))[0] is None
    nv_dung, ok, _ = cc.cham_nhan_dien("NV001", "1234", "ra", nv, log, _luc(14, 8))  # chưa vào ca
    assert nv_dung["ma"] == "NV001" and not ok


# ---- hỏi trong chat: "tháng này tôi đi muộn mấy lần?" ----
@pytest.mark.parametrize("cau", [
    "tháng này tôi đi muộn mấy lần", "Tháng này mình đi trễ bao nhiêu lần?", "thang nay toi di muon may lan",
    "em về sớm mấy lần rồi", "tháng trước tôi đi muộn mấy lần", "tháng này tôi được bao nhiêu ngày công",
    "tháng này tôi làm bao nhiêu giờ", "tôi đến muộn bn lần",
])
def test_nhan_ra_cau_thong_ke(cau):
    assert cc.la_cau_thong_ke(normalize_no_accents(cau))


@pytest.mark.parametrize("cau", [
    "Đi muộn mấy lần thì bị phạt?", "tháng này đi muộn 3 lần có bị trừ lương không",
    "đi muộn bao nhiêu phút thì sao", "tôi muốn hỏi bao nhiêu ngày phép",  # "muốn" không phải "muộn"
    "giờ làm việc của tôi là mấy giờ", "hôm nay tôi chấm công chưa",
])
def test_khong_nham_cau_thong_ke(cau):
    assert not cc.la_cau_thong_ke(normalize_no_accents(cau))


def _du_lieu_thang(duong_dan):
    _cham(duong_dan, "vao", _luc(14, 8, 40))   # muộn 10 phút
    _cham(duong_dan, "ra", _luc(14, 17, 30))
    _cham(duong_dan, "vao", _luc(15, 8, 20))
    _cham(duong_dan, "ra", _luc(15, 17, 0))    # về sớm 30 phút
    _cham(duong_dan, "vao", _luc(16, 8, 45))   # muộn 15 phút
    _cham(duong_dan, "ra", _luc(16, 17, 30))


def test_thong_ke_di_muon(duong_dan):
    nv, log = duong_dan
    _du_lieu_thang(duong_dan)
    tb = cc.thong_ke_thang("nv001", "thang nay toi di muon may lan", log, _luc(17, 9), nv)
    assert "Tháng này (12/2026)" in tb and "đi muộn **2 lần**, tổng 25 phút" in tb
    assert "14/12 (10 phút), 16/12 (15 phút)" in tb and "3 ngày công" in tb


def test_thong_ke_ve_som_va_tong_quat(duong_dan):
    nv, log = duong_dan
    _du_lieu_thang(duong_dan)
    assert "về sớm **1 lần**, tổng 30 phút: 15/12 (30 phút)" in cc.thong_ke_thang(
        "NV001", "em ve som may lan", log, _luc(17, 9), nv)
    tb = cc.thong_ke_thang("NV001", "thang nay toi bao nhieu ngay cong", log, _luc(17, 9), nv)
    assert "3 ngày công" in tb and "đi muộn 2 lần" in tb


def test_thong_ke_khong_muon_lan_nao_va_thang_truoc(duong_dan):
    nv, log = duong_dan
    _cham(duong_dan, "vao", _luc(14, 8, 0))
    assert "không đi muộn lần nào" in cc.thong_ke_thang("NV001", "toi di muon may lan", log, _luc(17, 9), nv)
    # 17/01/2027 hỏi "tháng trước" -> tháng 12/2026
    tb = cc.thong_ke_thang("NV001", "thang truoc toi di muon may lan", log,
                           datetime(2027, 1, 17, 9, tzinfo=GIO_VN), nv)
    assert "Tháng trước (12/2026)" in tb and "không đi muộn" in tb
    assert "chưa có lượt chấm công" in cc.thong_ke_thang(
        "NV001", "toi di muon may lan", log, datetime(2027, 1, 17, 9, tzinfo=GIO_VN), nv)


# ---- Đơn xin nghỉ đã duyệt trong bảng công ----
def test_xin_den_muon_da_duyet_tinh_muon_tu_gio_da_xin(duong_dan, don_tam):
    _cham(duong_dan, "vao", _luc(15, 9, 40))
    _cham(duong_dan, "vao", _luc(16, 9, 20))
    don = _ghi_don(don_tam, ("den_muon", "2026-12-15", "2026-12-15", "09:30", "da_duyet"),
                   ("den_muon", "2026-12-16", "2026-12-16", "09:30", "da_duyet"))
    bang = cc.bang_cong(cc.doc_luot(duong_dan[1]), "2026-12", don=don)
    assert [d[6] for d in bang] == [10, 0]
    assert all("Xin đến muộn đến 09:30 (đã duyệt)" in d[8] for d in bang)
    assert cc.tong_hop(bang)[0][4] == 1


@pytest.mark.parametrize("trang_thai", ["cho_duyet", "tu_choi", "da_huy"])
def test_don_chua_duyet_khong_tinh(duong_dan, trang_thai):
    _cham(duong_dan, "vao", _luc(15, 9, 40))
    don = [{"ma": "NV001", "ten": "A", "loai": "den_muon", "tu_ngay": "2026-12-15", "den_ngay": "2026-12-15",
            "gio_den": "09:30", "trang_thai": trang_thai}]
    d = cc.bang_cong(cc.doc_luot(duong_dan[1]), "2026-12", don=don)[0]
    assert d[6] == 70 and "Xin đến muộn" not in d[8]


def test_ngay_nghi_da_duyet_co_dong_rieng_va_duoc_dem(duong_dan, don_tam):
    _cham(duong_dan, "vao", _luc(16, 8, 30))
    _cham(duong_dan, "ra", _luc(16, 17, 30))
    # 17/12 (thứ Năm) – 21/12 (thứ Hai): bỏ thứ Bảy, Chủ nhật; 30/12 – 05/01: chỉ tính phần tháng 12
    don = _ghi_don(don_tam, ("nghi_phep", "2026-12-17", "2026-12-21", "", "da_duyet"),
                   ("nghi_khong_luong", "2026-12-30", "2027-01-05", "", "da_duyet"))
    bang = cc.bang_cong(cc.doc_luot(duong_dan[1]), "2026-12", don=don)
    assert [(d[0], d[8]) for d in bang] == [
        ("16/12/2026", ""), ("17/12/2026", "Nghỉ phép (đã duyệt)"), ("18/12/2026", "Nghỉ phép (đã duyệt)"),
        ("21/12/2026", "Nghỉ phép (đã duyệt)"), ("30/12/2026", "Nghỉ không lương (đã duyệt)"),
        ("31/12/2026", "Nghỉ không lương (đã duyệt)")]
    assert bang[1][2] == "Nguyễn Văn A" and bang[1][3:8] == ["", "", "", "", ""]
    assert cc.tong_hop(bang) == [["NV001", "Nguyễn Văn A", 1, 8.0, 0, 0, 0, 3, 2]]
    # Lọc theo mã: người khác không thấy ngày nghỉ của NV001
    assert cc.bang_cong(cc.doc_luot(duong_dan[1]), "2026-12", "NV002", don) == []


def test_lich_su_va_thong_ke_nhac_ngay_nghi(duong_dan, don_tam):
    nv, log = duong_dan
    _cham(duong_dan, "vao", _luc(15, 9, 40))
    _ghi_don(don_tam, ("den_muon", "2026-12-15", "2026-12-15", "09:30", "da_duyet"),
             ("nghi_phep", "2026-12-17", "2026-12-18", "", "da_duyet"))
    ok, tb, _ = cc.lich_su("NV001", "1234", "2026-12", nv, log)
    assert ok and "đi muộn 1 lần" in tb and "nghỉ phép 2 ngày" in tb
    tl = cc.thong_ke_thang("NV001", "thang nay toi di muon may lan", log, _luc(20, 9), nv)
    assert "1 lần" in tl and "10 phút" in tl and "nghỉ phép 2 ngày" in tl


def test_trang_thai_hom_nay_khi_nghi_hoac_xin_den_muon(duong_dan, don_tam):
    nv, log = duong_dan
    _ghi_don(don_tam, ("nghi_phep", "2026-12-17", "2026-12-17", "", "da_duyet"),
             ("den_muon", "2026-12-18", "2026-12-18", "09:30", "da_duyet"))
    tl = cc.trang_thai_hom_nay("NV001", log, _luc(17, 10), nv)
    assert "nghỉ phép" in tl and "không cần chấm công" in tl
    _cham(duong_dan, "vao", _luc(18, 9, 25))
    tl = cc.trang_thai_hom_nay("NV001", log, _luc(18, 10), nv)
    assert "09:25" in tl and "muộn" not in tl.split("đã có đơn")[0] and "xin đến muộn" in tl
