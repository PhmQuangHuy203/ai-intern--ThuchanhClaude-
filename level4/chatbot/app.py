"""Giao diện chat Gradio cho IntentBot, cổng 7860.

Mỗi tab trình duyệt có một `gr.State` riêng (dict ngữ cảnh), nên câu nối tiếp như
"còn thứ Bảy thì sao?" chỉ dựa vào câu trước của chính người đó.

- Tab "Chat": hỏi đáp. Câu xin nghỉ thì tách thông tin, hỏi phần còn thiếu (`trich_don`) và điền sẵn vào tab "Xin nghỉ".
- Tab "Tổng quan": số nhân viên, phòng ban, công việc, nghỉ phép, đi muộn và biểu đồ hoạt động (`tong_quan`).
  Ai mở app cũng xem được nên chỉ có số tổng, không có tên người.
- Tab "Chấm công": nhân viên nhập mã NV + mã PIN để vào ca / tan ca, xem bảng công tháng này của mình.
  Sau đó hỏi trong Chat "hôm nay tôi chấm công chưa?" thì bot trả lời theo dữ liệu chấm công (nhớ 15 phút).
- Tab "Xin nghỉ": nhân viên gửi đơn nghỉ phép / nghỉ không lương / xin đến muộn, xem và hủy đơn của mình.
- Tab "Phòng họp": xem phòng trống, đặt phòng, hủy lượt đặt của mình. Nhắn "đặt phòng họp mai 14h đến 15h" ở Chat
  thì bot hỏi phần còn thiếu (`trich_phong`), chọn phòng trống và điền sẵn tab này.
- Tab "Quản trị" (mật khẩu ADMIN_PASSWORD): train lại và nạp model mới, sửa câu trả lời đang có;
  quản lý nhân viên chấm công, xem bảng công và xuất Excel, duyệt / từ chối đơn xin nghỉ, xem và hủy lượt đặt phòng, giao việc.

Chạy: docker compose up app  ->  http://localhost:7860
"""
from __future__ import annotations

import base64
import hmac
import tempfile
import time
from pathlib import Path

import gradio as gr

import cham_cong as cc
import config
import cong_viec as cv
import phong_hop as ph
import teach
import tong_quan
import trich_don
import trich_phong
import xin_nghi as xn
from bot import IntentBot, ten_chu_de
from dataset import load_intents
from preprocess import normalize_no_accents

BOT = IntentBot.from_models()

ASSETS = config.BASE_DIR / "assets"
# Avatar dạng data URI (nhúng thẳng vào trang, không phụ thuộc đường dẫn file của Gradio)
AVATAR_NGUOI = "data:image/svg+xml;base64," + base64.b64encode((ASSETS / "user.svg").read_bytes()).decode()
AVATAR_BOT = "data:image/svg+xml;base64," + base64.b64encode((ASSETS / "bot.svg").read_bytes()).decode()
VI_DU = [
    "Mỗi năm được nghỉ phép bao nhiêu ngày?",
    "giờ làm việc thế nào?",
    "còn thứ Bảy thì sao?",
    "pass wifi cty la gi",
    "tôi muốn xin việc",
    "mai em xin nghỉ phép 2 ngày vì con ốm",
    "đặt phòng họp mai 14h đến 15h cho 6 người",
    "chiều nay còn phòng họp nào trống không?",
    "Thời tiết hôm nay thế nào?",
    "hôm nay tôi chấm công chưa?",
    "tháng này tôi đi muộn mấy lần?",
]
KHONG_GIOI_THIEU = {"chao_hoi", "tam_biet", "hoi_tham", "phan_nan"}  # chủ đề không cần kể trong lời chào


def loi_chao() -> list[dict]:
    """Tin nhắn đầu tiên của bot, liệt kê các chủ đề đang có (tự cập nhật khi thêm chủ đề)."""
    chu_de = [ten_chu_de(t) for t in BOT.intents if t not in KHONG_GIOI_THIEU]
    return [{"role": "assistant", "content": (
        "Xin chào! Mình là trợ lý nội bộ của công ty. Mình có thể giúp bạn về "
        f"{', '.join(chu_de)}. Bạn cần hỏi gì? (Gõ không dấu cũng được.)"
    )}]


def thong_tin_model() -> str:
    return f"Model `{BOT.model_name}` · ngưỡng hỏi lại {BOT.threshold:.2f}"


# ---- Tab Chat ----

def tra_cuu_cham_cong(khong_dau: str, nv_phien: dict | None) -> str | None:
    """Câu hỏi chấm công của chính mình ("hôm nay tôi chấm công chưa", "tháng này tôi đi muộn mấy lần")
    -> trả lời theo nhân viên phiên này vừa xác thực ở tab Chấm công. Câu khác -> None (để model trả lời).
    """
    thong_ke = cc.la_cau_thong_ke(khong_dau)
    if not thong_ke and not cc.la_cau_tra_cuu(khong_dau):
        return None
    if not nv_phien or time.monotonic() - nv_phien["luc"] > cc.NHO_PHIEN_GIAY:
        return cc.CHUA_BIET_AI
    if thong_ke:
        return cc.thong_ke_thang(nv_phien["ma"], khong_dau)
    return cc.trang_thai_hom_nay(nv_phien["ma"])


SO_NUT_GOI_Y = 2  # bằng bot.SO_GOI_Y
# Các ô ở tab Xin nghỉ được điền từ câu chat (khớp thứ tự `o_don` ở phần giao diện). Không có PIN.
O_DON = ("ma", "loai", "tu_ngay", "den_ngay", "gio_den", "ly_do")
# Tương tự cho tab Phòng họp (khớp thứ tự `o_phong`)
O_PHONG = ("ma", "phong", "ngay", "gio_bd", "gio_kt", "so_nguoi", "noi_dung")


def nut_goi_y(ctx: dict) -> list:
    """Cập nhật các nút gợi ý: tên chủ đề bot vừa gợi ý, hoặc loại nghỉ khi đang hỏi loại đơn; ẩn nút thừa."""
    don = ctx.get("don")
    if ctx.get("dat_phong"):
        nhan = ()
    elif don:  # đang làm đơn: nút chỉ dùng để chọn loại nghỉ
        nhan = trich_don.LUA_CHON_LOAI if trich_don.thieu(don) == "loai" else ()
    else:
        nhan = [ten_chu_de(t) for t in (ctx.get("goi_y") or {}).get("tags", [])]
    return [gr.update(value=nhan[i], visible=True) if i < len(nhan) else gr.update(visible=False)
            for i in range(SO_NUT_GOI_Y)]


def dien_don(tt: dict | None) -> list:
    """Cập nhật các ô ở tab Xin nghỉ theo `O_DON`. Trường câu chat không nói tới thì để trống, tránh lẫn với
    lần điền trước; riêng mã nhân viên thì giữ nguyên. Không có thông tin (None) thì không đổi ô nào."""
    if tt is None:
        return [gr.update()] * len(O_DON)
    return [gr.update() if o == "ma" and not tt["ma"] else gr.update(value=tt[o]) for o in O_DON]


def dien_phong(tt: dict | None) -> list:
    """Cập nhật các ô ở tab Phòng họp theo `O_PHONG`, cùng cách với `dien_don`."""
    if tt is None:
        return [gr.update()] * len(O_PHONG)
    return [gr.update() if o == "ma" and not tt["ma"] else gr.update(value=tt[o] or (None if o == "so_nguoi" else ""))
            for o in O_PHONG]


def _lam_viec(tin_nhan: str, ctx: dict) -> tuple[str, dict | None, dict | None] | None:
    """Câu xin nghỉ hoặc đặt phòng -> (câu trả lời, điền tab Xin nghỉ, điền tab Phòng họp). Câu khác -> None.

    Mỗi lúc chỉ làm dở một việc: đang làm việc này mà nhắn yêu cầu việc kia thì chuyển sang việc mới và báo lại.
    """
    bao = ""
    if ctx.get("dat_phong") and trich_don.trich(tin_nhan):
        ctx.pop("dat_phong")
        bao = "(Mình dừng phần đặt phòng đang dở.)\n\n"
    elif ctx.get("don") and trich_phong.trich(tin_nhan) and not trich_don.trich(tin_nhan):
        ctx.pop("don")
        bao = "(Mình dừng đơn nghỉ đang dở, chưa có đơn nào được gửi.)\n\n"
    if not ctx.get("dat_phong") and (kq := trich_don.tiep_nhan(tin_nhan, ctx)):
        if kq[1]:
            ctx["last_intent"] = "gio_lam_viec" if kq[1]["loai"] == "den_muon" else "nghi_phep"
        return bao + kq[0], kq[1], None
    if not ctx.get("don") and (kq := trich_phong.tiep_nhan(tin_nhan, ctx)):
        ctx["last_intent"] = "phong_hop"
        return bao + kq[0], None, kq[1]
    return None


def tra_loi(tin_nhan: str, lich_su: list[dict], ctx: dict, nv_phien: dict | None = None):
    """Nhận câu hỏi, thêm cặp (người dùng, bot) vào lịch sử, xóa ô nhập, cập nhật nút gợi ý.

    Câu hỏi trạng thái chấm công của chính mình được trả lời từ dữ liệu chấm công, không qua model.
    Câu xin nghỉ: tách thông tin, hỏi lại từng thông tin còn thiếu, điền sẵn tab Xin nghỉ (không gửi đơn).
    Câu đặt phòng họp cũng vậy với tab Phòng họp; câu hỏi phòng trống trả lời theo lịch đặt thật.
    Bấm nút gợi ý cũng đi qua hàm này với tin nhắn là tên chủ đề (bot nhận ra tên chủ đề vừa gợi ý).
    """
    tin_nhan = (tin_nhan or "").strip()
    if not tin_nhan:
        return "", lich_su, ctx, *nut_goi_y(ctx), *dien_don(None), *dien_phong(None)
    tra_cuu = tra_cuu_cham_cong(normalize_no_accents(tin_nhan), nv_phien)
    viec = None if tra_cuu else _lam_viec(tin_nhan, ctx)
    if not tra_cuu and not viec:
        tra_cuu = trich_phong.tra_cuu(tin_nhan)
        if tra_cuu:
            ctx["last_intent"] = "phong_hop"
    if tra_cuu or viec:
        ctx.pop("goi_y", None)  # câu tra cứu / làm đơn / đặt phòng là câu mới: bỏ gợi ý cũ
    tt = tt_phong = None
    if viec:
        cau_tra_loi, tt, tt_phong = viec
    else:
        # Đang làm dở mà hỏi chuyện khác: trả lời rồi nhắc lại câu hỏi còn dở
        cau_tra_loi = ((tra_cuu or BOT.reply(tin_nhan, ctx)) + trich_don.nhac_lai(ctx) + trich_phong.nhac_lai(ctx))
    lich_su = lich_su + [
        {"role": "user", "content": tin_nhan},
        {"role": "assistant", "content": cau_tra_loi},
    ]
    return "", lich_su, ctx, *nut_goi_y(ctx), *dien_don(tt), *dien_phong(tt_phong)


def xoa():
    return loi_chao(), {}, *nut_goi_y({})


# ---- Tab Tổng quan ----

def xem_tong_quan(so_ngay: int):
    """Tính lại từ dữ liệu hiện tại và vẽ; giá trị lạ thì dùng kỳ dài nhất."""
    return tong_quan.ve_html(tong_quan.so_lieu(so_ngay if so_ngay in tong_quan.KY else tong_quan.KY[-1]))


# ---- Tab Quản trị ----
# Trạng thái đăng nhập nằm ở máy chủ (gr.State): app khởi động lại thì mất, dù trang vẫn hiện khu Quản trị.
CHUA_DANG_NHAP = ("⚠️ Phiên quản trị đã hết (app vừa khởi động lại hoặc chưa đăng nhập). "
                  "Bấm F5, nhập mật khẩu và bấm **Đăng nhập** lại rồi thao tác lại.")

def dang_nhap(mat_khau: str):
    if not config.ADMIN_PASSWORD:
        return False, "Tab Quản trị đang khóa: đặt biến ADMIN_PASSWORD trong compose.yaml.", gr.update(visible=False)
    if not hmac.compare_digest((mat_khau or "").encode(), config.ADMIN_PASSWORD.encode()):
        return False, "Sai mật khẩu.", gr.update(visible=False)
    return True, "Đã đăng nhập.", gr.update(visible=True)


def train_lai(da_dang_nhap: bool):
    """Train lại bằng train.py rồi nạp model mới cho mọi phiên chat."""
    global BOT
    if not da_dang_nhap:
        return CHUA_DANG_NHAP, gr.update()
    ok, log = teach.train_lai()
    if not ok:
        return f"Train thất bại, bot vẫn dùng model cũ.\n\n{log}", gr.update()
    BOT = IntentBot.from_models()
    return log, thong_tin_model()


# ---- Quản trị: sửa câu trả lời ----

def _lua_chon_muc(tag: str | None) -> list[tuple[str, str]]:
    """(nhãn, mã mục) cho dropdown. Nhãn không kèm câu trả lời, để sau khi lưu không còn hiện nội dung cũ."""
    return [(mo_ta, muc) for muc, mo_ta, _ in teach.ds_cau_tra_loi(tag or "")]


def _ds_chu_de() -> list[tuple[str, str]]:
    return [(ten_chu_de(t), t) for t in BOT.intents]


def mo_sua():
    """Sau khi đăng nhập: nạp danh sách chủ đề, xóa phần đang sửa của lần trước."""
    return gr.update(choices=_ds_chu_de(), value=None), gr.update(choices=[], value=None), "", "", ""


def chon_chu_de_sua(da_dang_nhap: bool, tag: str | None):
    if not da_dang_nhap:
        return gr.update(choices=[], value=None), "", "", CHUA_DANG_NHAP
    return gr.update(choices=_lua_chon_muc(tag), value=None), "", "", ""


def chon_muc_sua(da_dang_nhap: bool, tag: str | None, muc: str | None):
    """Đưa câu trả lời hiện tại vào ô sửa, và nhớ lại để lúc lưu biết có ai sửa trước không."""
    if not da_dang_nhap:
        return "", "", CHUA_DANG_NHAP
    cau = {m: c for m, _, c in teach.ds_cau_tra_loi(tag or "")}.get(muc)
    if cau is None:
        return "", "", "Hãy chọn một câu trả lời trong danh sách."
    return cau, cau, ""


def luu_cau_tra_loi(da_dang_nhap: bool, tag: str | None, muc: str | None, cu: str, moi: str):
    """Lưu câu trả lời rồi cho bot dùng ngay (giữ nguyên model)."""
    global BOT
    if not da_dang_nhap:
        return cu, CHUA_DANG_NHAP
    ok, tb = teach.sua_cau_tra_loi(tag or "", muc or "", cu, moi)
    if not ok:
        return cu, tb
    BOT = BOT.voi_du_lieu(load_intents())
    return moi.strip(), tb


# ---- Tab Chấm công ----
# Sau mỗi lần bấm, ô PIN được xóa để người sau dùng chung máy không thấy / dùng lại PIN.
# Nhập đúng mã + PIN thì phiên nhớ mã nhân viên (cc.NHO_PHIEN_GIAY) để hỏi "hôm nay tôi chấm công chưa" ở tab Chat.

def _nho(ma: str) -> dict:
    return {"ma": cc.chuan_hoa_ma(ma), "luc": time.monotonic()}


def cham_vao(ma: str, pin: str, nv_phien):
    nv, _, tb = cc.cham_nhan_dien(ma, pin, "vao")
    return tb, "", gr.update(visible=False), (_nho(ma) if nv else nv_phien)


def cham_ra(ma: str, pin: str, nv_phien):
    nv, _, tb = cc.cham_nhan_dien(ma, pin, "ra")
    return tb, "", gr.update(visible=False), (_nho(ma) if nv else nv_phien)


def xem_lich_su(ma: str, pin: str, nv_phien):
    ok, tb, bang = cc.lich_su(ma, pin)
    return tb, "", gr.update(value=bang, visible=bool(bang)), (_nho(ma) if ok else nv_phien)


# ---- Tab Xin nghỉ ----
# Giống tab Chấm công: mỗi lần bấm xong thì xóa ô PIN; nhập đúng PIN thì phiên nhớ mã nhân viên.

def doi_loai_don(loai: str):
    """Nghỉ phép / nghỉ không lương cần "Đến ngày"; xin đến muộn cần "Giờ đến dự kiến"."""
    den_muon = loai == "den_muon"
    return gr.update(visible=not den_muon), gr.update(visible=den_muon)


def _bang_cua_toi(nv: dict | None):
    """Sau khi gửi / hủy: hiện lại các đơn của người đó (không cần nhập PIN lần nữa)."""
    if nv is None:
        return gr.update()
    ds = [d for d in xn.doc_don() if d["ma"] == nv["ma"]]
    return gr.update(value=xn.bang_don(ds), visible=bool(ds))


def gui_don(ma, pin, loai, tu_ngay, den_ngay, gio_den, ly_do, nv_phien):
    nv, ok, tb = xn.gui_don(ma, pin, loai, tu_ngay, den_ngay, gio_den, ly_do)
    # Gửi được thì xóa phần đơn vừa nhập để khỏi gửi trùng
    xoa_o = "" if ok else gr.update()
    return (tb, "", _bang_cua_toi(nv), (_nho(ma) if nv else nv_phien), xoa_o, xoa_o, xoa_o, xoa_o)


def xem_don_cua_toi(ma, pin, nv_phien):
    nv, tb, bang = xn.don_cua_toi(ma, pin)
    return tb, "", gr.update(value=bang, visible=bool(bang)), (_nho(ma) if nv else nv_phien)


def huy_don(ma, pin, id_don, nv_phien):
    nv, ok, tb = xn.huy_don(ma, pin, id_don)
    return tb, "", _bang_cua_toi(nv), (_nho(ma) if nv else nv_phien), ("" if ok else gr.update())


# ---- Tab Phòng họp ----

def _ngay_xem(ngay: str):
    """Ngày đang xem lịch; để trống là hôm nay, sai dạng là None."""
    return ph.doc_ngay(ngay) if (ngay or "").strip() else ph.bay_gio_vn().date()


def xem_lich_phong(ngay: str):
    d = _ngay_xem(ngay)
    if d is None:
        return gr.update(), "Ngày chưa đúng dạng, hãy nhập kiểu 24/12/2026."
    return ph.bang_lich(d), f"Lịch phòng họp {config.THU[d.weekday()]}, {d:%d/%m/%Y}."


def _bang_dat_cua(nv: dict | None):
    """Sau khi đặt / hủy: hiện lại các lượt đặt sắp tới của người đó."""
    if nv is None:
        return gr.update()
    ds = ph.sap_toi(ma=nv["ma"])
    return gr.update(value=ph.bang_dat(ds), visible=bool(ds))


def _lich_moi(ngay: str):
    d = _ngay_xem(ngay)
    return ph.bang_lich(d) if d else gr.update()


def dat_phong(ma, pin, phong, ngay, gio_bd, gio_kt, so_nguoi, noi_dung, ngay_xem, nv_phien):
    nv, ok, tb = ph.dat_phong(ma, pin, phong, ngay, gio_bd, gio_kt, so_nguoi, noi_dung)
    xoa_o = "" if ok else gr.update()
    if ok:
        ngay_xem = ngay  # chuyển lịch sang ngày vừa đặt để thấy lượt đặt
    return (tb, "", _bang_dat_cua(nv), (_nho(ma) if nv else nv_phien), ngay_xem, _lich_moi(ngay_xem),
            xoa_o, xoa_o, xoa_o, (None if ok else gr.update()), xoa_o)


def xem_dat_cua_toi(ma, pin, nv_phien):
    nv, tb, ds = ph.dat_cua_toi(ma, pin)
    return tb, "", gr.update(value=ph.bang_dat(ds), visible=bool(ds)), (_nho(ma) if nv else nv_phien)


def huy_dat(ma, pin, id_dat, ngay_xem, nv_phien):
    nv, ok, tb = ph.huy_dat(ma, pin, id_dat)
    return tb, "", _bang_dat_cua(nv), (_nho(ma) if nv else nv_phien), _lich_moi(ngay_xem), ("" if ok else gr.update())


# ---- Quản trị: đặt phòng ----

def xem_dat_qt(da_dang_nhap: bool):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP
    ds = ph.sap_toi()
    return ph.bang_dat(ds), ("" if ds else "Không có lượt đặt nào sắp tới.")


def huy_dat_qt(da_dang_nhap: bool, id_dat, ly_do: str):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP, gr.update(), gr.update()
    ok, tb = ph.huy_quan_tri(id_dat, ly_do)
    xoa_o = "" if ok else gr.update()
    return ph.bang_dat(ph.sap_toi()), tb, xoa_o, xoa_o


# ---- Quản trị: công việc ----

def xem_viec(da_dang_nhap: bool, chi_dang_lam: bool):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP
    bang = cv.bang_viec(chi_dang_lam)
    return bang, ("" if bang else "Không có công việc nào.")


def giao_viec(da_dang_nhap: bool, chi_dang_lam: bool, ten: str, ma: str, han: str):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP, gr.update(), gr.update(), gr.update()
    ok, tb = cv.them_viec(ten, ma, han)
    xoa_o = "" if ok else gr.update()
    return cv.bang_viec(chi_dang_lam), tb, xoa_o, xoa_o, xoa_o


def _doi_viec(trang_thai: str):
    """Hàm xử lý cho một nút đổi trạng thái công việc."""
    def doi(da_dang_nhap: bool, chi_dang_lam: bool, id_viec):
        if not da_dang_nhap:
            return [], CHUA_DANG_NHAP, gr.update()
        ok, tb = cv.doi_trang_thai(id_viec, trang_thai)
        return cv.bang_viec(chi_dang_lam), tb, ("" if ok else gr.update())
    return doi


# ---- Quản trị: đơn xin nghỉ ----

def xem_don_qt(da_dang_nhap: bool, chi_cho_duyet: bool):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP
    bang = xn.ds_quan_tri(chi_cho_duyet)
    return bang, ("" if bang else ("Không có đơn nào đang chờ duyệt." if chi_cho_duyet else "Chưa có đơn nào."))


def hoi_xac_nhan(da_dang_nhap: bool, id_don, ghi_chu: str, chap_nhan: bool):
    """Bấm Duyệt / Từ chối: chỉ hiện khung xác nhận, chưa ghi gì.
    Trả về (quyết định chờ xác nhận, khung xác nhận, nội dung, nút xác nhận, thông báo)."""
    if not da_dang_nhap:
        return None, gr.update(visible=False), "", gr.update(), CHUA_DANG_NHAP
    cho, tb = xn.xem_truoc_xu_ly(id_don, chap_nhan, ghi_chu)
    if cho is None:
        return None, gr.update(visible=False), "", gr.update(), tb
    nut = gr.update(value="Xác nhận DUYỆT" if chap_nhan else "Xác nhận TỪ CHỐI",
                    variant="primary" if chap_nhan else "stop")
    return cho, gr.update(visible=True), tb, nut, ""


def hoi_duyet(da_dang_nhap, id_don, ghi_chu):
    return hoi_xac_nhan(da_dang_nhap, id_don, ghi_chu, True)


def hoi_tu_choi(da_dang_nhap, id_don, ghi_chu):
    return hoi_xac_nhan(da_dang_nhap, id_don, ghi_chu, False)


def bo_xac_nhan():
    return None, gr.update(visible=False)


def xac_nhan_don(da_dang_nhap: bool, chi_cho_duyet: bool, cho: dict | None):
    """Ghi đúng quyết định đã hiện ở khung xác nhận (không đọc lại ô nhập, vì có thể đã bị sửa)."""
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP, gr.update(), gr.update(), *bo_xac_nhan()
    if not cho:
        return gr.update(), "Chưa có đơn nào chờ xác nhận.", gr.update(), gr.update(), *bo_xac_nhan()
    ok, tb = xn.xu_ly_don(cho["id"], cho["chap_nhan"], cho["ghi_chu"], dang_la=cho["dang_la"])
    xoa_o = "" if ok else gr.update()
    return xn.ds_quan_tri(chi_cho_duyet), tb, xoa_o, xoa_o, *bo_xac_nhan()


# ---- Quản trị: nhân viên và bảng công ----

def ds_nhan_vien(da_dang_nhap: bool):
    return cc.bang_nhan_vien() if da_dang_nhap else []


def luu_nv(da_dang_nhap: bool, ma: str, ten: str, phong_ban: str, pin: str):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP, gr.update()
    ok, tb = cc.luu_nhan_vien(ma, ten, pin, phong_ban=phong_ban)
    return cc.bang_nhan_vien(), tb, ("" if ok else gr.update())


def xoa_nv(da_dang_nhap: bool, ma: str):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP
    _, tb = cc.xoa_nhan_vien(ma)
    return cc.bang_nhan_vien(), tb


def _tinh_bang(thang: str, ma: str):
    thang = (thang or "").strip() or cc.thang_nay()
    if not cc.THANG_HOP_LE.match(thang):
        return None, None, "Tháng phải có dạng YYYY-MM, ví dụ 2026-12."
    bang = cc.bang_cong(cc.doc_luot(), thang, (ma or "").strip() or None, cc.don_da_duyet())
    return bang, cc.tong_hop(bang), f"Tháng {thang}: {len(bang)} dòng chấm công."


def xem_bang_cong(da_dang_nhap: bool, thang: str, ma: str):
    if not da_dang_nhap:
        return [], [], CHUA_DANG_NHAP, gr.update(visible=False)
    bang, tong, tb = _tinh_bang(thang, ma)
    if bang is None:
        return [], [], tb, gr.update(visible=False)
    return tong, bang, tb, gr.update(visible=False)


def xuat_bang_cong(da_dang_nhap: bool, thang: str, ma: str):
    if not da_dang_nhap:
        return [], [], CHUA_DANG_NHAP, gr.update(visible=False)
    bang, tong, tb = _tinh_bang(thang, ma)
    if bang is None:
        return [], [], tb, gr.update(visible=False)
    ten_file = f"cham_cong_{(thang or '').strip() or cc.thang_nay()}.xlsx"
    duong_dan = cc.xuat_excel(bang, tong, Path(tempfile.mkdtemp()) / ten_file)
    return tong, bang, tb + " Bấm vào file bên dưới để tải.", gr.update(value=str(duong_dan), visible=True)


# ---- Giao diện ----
# Phong cách bảng điều khiển: nền xám xanh, menu dọc bên trái, thẻ trắng bo góc, màu chủ đạo tím.
# Mọi tab dùng chung kiểu thẻ (.the).
MAU = "#7c5ce6"        # màu chủ đạo (tím)
CHU = "#1b1d2a"        # chữ chính
CHU_PHU = "#5f6675"    # chữ phụ
VIEN = "#e3e7ee"       # viền mảnh
# Menu bên trái: (tên, id của tab, nét vẽ biểu tượng 24x24)
MENU = (
    ("Tổng quan", "tong_quan", "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"),
    ("Trò chuyện", "chat", "M4 5h16v11H10l-5 4v-4H4z"),
    ("Chấm công", "cham_cong", "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2"),
    ("Xin nghỉ", "xin_nghi", "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6"),
    ("Phòng họp", "phong_hop", "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4"),
    ("Quản trị", "quan_tri", "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4"),
)


def _bieu_tuong(net: str) -> str:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="1.7" '
           f'stroke-linecap="round" stroke-linejoin="round"><path d="{net}"/></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


CSS_BIEU_TUONG = "\n".join(f'#menu label:nth-of-type({i}) {{ --hinh: url("{_bieu_tuong(net)}"); }}'
                           for i, (_, _, net) in enumerate(MENU, start=1))
CSS = f"""
.gradio-container {{ max-width: 1380px !important; width: 100% !important; margin: 0 auto !important; padding: 0 !important; }}
html, body, gradio-app {{ background: #d5dde9 !important; min-height: 100%; color: {CHU}; }}
.gradio-container, .main {{ background: transparent !important; }}
footer {{ opacity: .55; }}
.gradio-container main, .gradio-container .wrap, .gradio-container .contain, .gradio-container .tabs {{ width: 100% !important; }}
.tabitem > .column {{ width: 100% !important; flex: 1 1 auto !important; }}

/* Khung chính: menu dọc bên trái, nội dung bên phải */
.gradio-container main {{ background: #eceff4 !important; max-width: none !important; box-sizing: border-box; }}
#thanh-ben, #noi-dung {{ min-width: 0 !important; }}
@media (min-width: 861px) {{
  .column:has(> #thanh-ben) {{ display: grid !important; grid-template-columns: 200px minmax(0, 1fr);
                                 gap: 24px !important; align-items: start; }}
  #thanh-ben {{ gap: 24px !important; position: sticky; top: 20px; }}
}}
#noi-dung > .tab-wrapper {{ display: none !important; }}  /* chuyển tab bằng menu bên trái (#menu) */

#thuong-hieu {{ display: flex; align-items: center; gap: 10px; padding: 0 8px; }}
#thuong-hieu img {{ width: 34px; height: 34px; border-radius: 10px; background: #fff; padding: 3px; }}
#thuong-hieu .ten {{ font-size: 18px; font-weight: 700; color: {CHU}; line-height: 1.2; }}
#loi-chao {{ padding: 20px 8px 0; }}
#loi-chao img {{ width: 52px; height: 52px; border-radius: 50%; }}
#loi-chao .ten {{ font-size: 18px; font-weight: 600; margin-top: 8px; color: {CHU}; }}
#loi-chao .phu {{ font-size: 12.5px; color: {CHU_PHU}; }}

/* Menu: một gr.Radio vẽ thành danh sách; biểu tượng theo thứ tự mục trong MENU */
#menu {{ border: none !important; background: transparent !important; padding: 0 !important; }}
#menu .wrap {{ display: flex !important; flex-direction: column; flex-wrap: nowrap; gap: 4px !important; }}
#menu label {{ display: flex; align-items: center; gap: 12px; width: 100%; padding: 11px 12px !important; cursor: pointer;
               border: none !important; border-radius: 14px !important; background: transparent !important;
               box-shadow: none !important; color: {CHU} !important; font-size: 14px; }}
#menu label:hover {{ background: rgba(255, 255, 255, .6) !important; }}
#menu label:has(input:checked) {{ background: #fff !important; color: {MAU} !important; font-weight: 600; }}
#menu label:has(input:focus-visible) {{ outline: 2px solid {MAU}; }}
#menu input {{ position: absolute; opacity: 0; width: 1px; height: 1px; }}
#menu label span {{ margin: 0 !important; white-space: nowrap; }}
#menu label::before {{ content: ""; width: 20px; height: 20px; flex: none; background: currentColor;
                       -webkit-mask: var(--hinh) center / contain no-repeat; mask: var(--hinh) center / contain no-repeat; }}
{CSS_BIEU_TUONG}
.tabitem {{ border: none !important; background: transparent !important; padding: 0 !important; }}

/* Thẻ dùng chung */
.the {{ background: #fff !important; border: 1px solid {VIEN} !important; border-radius: 22px !important;
        box-shadow: none !important;
        overflow: hidden; padding: 0 0 20px !important; gap: 14px !important; margin: 0 auto !important; }}
.the > *:not(.khoi-dau):not(#khung-chat):not(#thanh-nhap):not(#goi-y):not(#chan-chat) {{
        margin-left: 20px !important; margin-right: 20px !important; width: auto !important; }}
.khoi-dau {{ padding: 0 !important; margin: 0 !important; border: none !important; }}
.khoi-dau > div, .khoi-dau .prose {{ padding: 0 !important; margin: 0 !important; max-width: none !important; }}
.the-hep {{ max-width: 760px !important; width: 100% !important; }}
.the-rong {{ max-width: none !important; width: 100% !important; }}
#the-chat {{ padding-bottom: 0 !important; gap: 0 !important; }}

/* Đầu thẻ */
.khoi-dau .dau-the {{ padding: 20px 20px 4px !important; }}
.dau-the .ten {{ font-weight: 600; font-size: 19px; color: {CHU}; }}
.dau-the .phu {{ font-size: 13px; color: {CHU_PHU}; margin-top: 2px; }}
.dau-the .cham {{ display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #0aac23;
                  margin-right: 6px; vertical-align: 1px; }}

/* Ô nhập: bỏ khối nền xám Gradio vẽ quanh nhóm ô */
.the .form {{ background: transparent !important; border: none !important; box-shadow: none !important; gap: 12px !important; }}
.the .block {{ background: transparent !important; padding: 0 !important; }}

/* Tiêu đề nhóm trong thẻ */
.muc {{ font-size: 11.5px; font-weight: 650; letter-spacing: .08em; text-transform: uppercase; color: #9aa9b5;
        margin: 6px 0 -4px; }}
.ghi-chu, .ghi-chu p {{ font-size: 13px !important; color: {CHU_PHU} !important; }}

/* Bong bóng tin nhắn: bot nền sáng bên trái, người dùng màu chủ đạo bên phải */
#khung-chat {{ background: #fff !important; border: none !important; padding: 6px 8px 0 !important; }}
#khung-chat .message.bot {{ background: #f2f6f9 !important; border: none !important; color: {CHU} !important;
                           border-radius: 18px 18px 18px 6px !important; text-align: left !important;
                           box-shadow: none !important; }}
#khung-chat .message.bot * {{ color: {CHU} !important; }}
#khung-chat .message.user {{ background: {MAU} !important; border: none !important; color: #fff !important;
                            border-radius: 18px 18px 6px 18px !important; box-shadow: 0 4px 12px rgba(124,92,230,.18) !important; }}
#khung-chat .message.user * {{ color: #fff !important; }}
#khung-chat .avatar-container img {{ border-radius: 50%; }}
/* Avatar người dùng nhúng thẳng (data URI): không phụ thuộc đường dẫn file của Gradio, trình duyệt nào cũng hiện */
#khung-chat .user-row .avatar-container {{ background: url("{AVATAR_NGUOI}") center / cover no-repeat;
                                          border-radius: 50%; overflow: hidden; }}
#khung-chat .user-row .avatar-container img {{ opacity: 0; }}
#khung-chat .bot-row .avatar-container {{ background: url("{AVATAR_BOT}") center / cover no-repeat;
                                         border-radius: 50%; overflow: hidden; }}
#khung-chat .bot-row .avatar-container img {{ opacity: 0; }}
#khung-chat .message .prose, #khung-chat .message p {{ font-size: 15px !important; line-height: 1.55 !important; }}
#khung-chat .message-buttons, #khung-chat .icon-button-wrapper {{ opacity: .5; }}

/* Thanh nhập */
#thanh-nhap {{ border-top: 1px solid {VIEN}; padding: 12px 16px !important; align-items: center !important;
              gap: 10px !important; background: #fff; }}
#o-nhap textarea {{ border-radius: 999px !important; background: #f3f6f9 !important; border: 1px solid transparent !important;
                   padding: 11px 18px !important; color: {CHU} !important; box-shadow: none !important; }}
#o-nhap textarea:focus {{ border-color: {MAU} !important; background: #fff !important; }}
#nut-gui {{ min-width: 44px !important; max-width: 44px !important; height: 44px; border-radius: 50% !important;
           background: {MAU} !important; color: #fff !important; font-size: 17px; padding: 0 !important;
           border: none !important; box-shadow: 0 4px 12px rgba(124,92,230,.25) !important; }}

/* Gợi ý và chân thẻ chat */
#goi-y {{ padding: 2px 16px 0 !important; background: #fff; }}
#goi-y .label, #goi-y label span {{ font-size: 12px !important; color: #9aa9b5 !important; }}
#goi-y button {{ border-radius: 999px !important; font-size: 12.5px !important; background: #fff !important;
                border: 1px solid {VIEN} !important; color: {CHU} !important; padding: 5px 12px !important; }}
#goi-y button:hover {{ border-color: {MAU} !important; color: {MAU} !important; }}
#chan-chat {{ padding: 8px 18px 14px !important; align-items: center !important; background: #fff;
             justify-content: space-between; }}
#chan-chat .prose, #chan-chat p {{ font-size: 11px !important; color: #9aa9b5 !important; margin: 0; }}
#nut-xoa {{ max-width: 150px; font-size: 12px !important; background: transparent !important; box-shadow: none !important;
           color: {CHU_PHU} !important; border: 1px solid {VIEN} !important; border-radius: 999px !important; }}

/* Nút */
button.lg, button.md {{ font-weight: 600 !important; }}
#nut-vao, #nut-ra {{ height: 52px; font-size: 15px !important; border: none !important; color: #fff !important; }}
#nut-vao {{ background: linear-gradient(135deg, #22c55e, #16a34a) !important; box-shadow: 0 6px 16px rgba(22,163,74,.22) !important; }}
#nut-ra {{ background: linear-gradient(135deg, #fb7185, #ef4444) !important; box-shadow: 0 6px 16px rgba(239,68,68,.20) !important; }}

/* Loại đơn: các viên chọn */
#loai-don {{ border: none !important; background: transparent !important; padding-top: 0 !important; }}
#loai-don .wrap {{ gap: 8px !important; }}
#loai-don label {{ border-radius: 999px !important; padding: 8px 16px !important; }}
#loai-don input[type="radio"] {{ display: none; }}

/* Hàng có nút đặt cạnh ô nhập: căn đáy */
.hang-day {{ align-items: flex-end !important; }}

/* Accordion trong tab Quản trị */
.the .block:has(> button.label-wrap) {{ border: 1px solid {VIEN} !important; border-radius: 16px !important;
        background: #fbfcfd !important; padding: 2px 16px !important; }}
.the .block:has(> button.label-wrap.open) {{ background: #fff !important; padding-bottom: 14px !important; }}
.the button.label-wrap {{ font-weight: 600 !important; padding: 12px 0 !important; color: {CHU} !important; }}

/* Ô nhập một dòng: ẩn thanh cuộn */
.the textarea[rows="1"] {{ scrollbar-width: none; }}

/* Bảng */
.the .table-wrap * {{ font-family: inherit !important; }}
.the table {{ font-size: 13px; }}
.the thead th {{ background: #f3f7fa !important; color: {CHU_PHU} !important; font-weight: 600 !important; }}

@media (max-width: 600px) {{
  #chan-chat {{ flex-wrap: wrap; gap: 6px !important; }}
  .the {{ border-radius: 18px !important; }}
}}
/* Màn hình hẹp: menu thành một hàng cuộn ngang ở trên nội dung */
@media (max-width: 860px) {{
  #thanh-ben {{ gap: 12px !important; }}
  #loi-chao {{ display: none; }}
  #menu .wrap {{ flex-direction: row; overflow-x: auto; scrollbar-width: none; }}
  #menu label {{ width: auto; flex: none; padding: 9px 12px !important; }}
}}
""" + tong_quan.CSS
# Gradio thêm tiền tố ".gradio-container .contain" vào luật trong @media của `css`, nên luật @media cho phần nằm ngoài
# .contain (khung main) phải đặt ở đây
DAU_TRANG = """<style>
@media (min-width: 861px) { .gradio-container main.app { margin: 20px 16px !important; width: calc(100% - 32px) !important;
  padding: 24px !important; border-radius: 28px; box-shadow: 0 20px 50px rgba(60, 80, 120, .18); } }
@media (max-width: 860px) { .gradio-container main.app { padding: 14px !important; } }
</style>"""
# Ép giao diện sáng để khớp màu thiết kế (trình duyệt đang chế độ tối thì Gradio tự chuyển sang tối)
EP_GIAO_DIEN_SANG = """
() => {
  const url = new URL(window.location);
  if (url.searchParams.get('__theme') !== 'light') {
    url.searchParams.set('__theme', 'light');
    window.location.replace(url.href);
  }
}
"""
THUONG_HIEU = f"""
<div id="thuong-hieu"><img src="{AVATAR_BOT}" alt=""><div class="ten">Trợ lý nội bộ</div></div>
<div id="loi-chao"><img src="{AVATAR_NGUOI}" alt=""><div class="ten">Xin chào!</div>
<div class="phu">Chúc bạn một ngày hiệu quả</div></div>
"""


def dau_the(ten: str, phu: str) -> str:
    """Phần đầu (tên và mô tả) của một thẻ."""
    return f'<div class="dau-the"><div class="ten">{ten}</div><div class="phu">{phu}</div></div>'


def muc(ten: str) -> gr.HTML:
    """Tiêu đề nhỏ cho một nhóm trong thẻ."""
    return gr.HTML(f'<div class="muc">{ten}</div>', padding=False)


DAU_CHAT = dau_the("Trợ lý nội bộ", '<span class="cham"></span>Đang trực tuyến · trả lời ngay')
DAU_TONG_QUAN = dau_the("Tổng quan", "Nhân sự, công việc, nghỉ phép, đi muộn và hoạt động công ty")
DAU_CHAM_CONG = dau_the("Chấm công", f"Giờ chuẩn {config.GIO_VAO_CA:%H:%M} – {config.GIO_TAN_CA:%H:%M} · "
                                     f"nghỉ trưa {config.NGHI_TRUA[0]:%H:%M} – {config.NGHI_TRUA[1]:%H:%M}")
DAU_XIN_NGHI = dau_the("Xin nghỉ", f"{config.NGAY_PHEP_NAM} ngày phép mỗi năm · "
                                   f"nghỉ phép báo trước {config.BAO_TRUOC_NGAY} ngày làm việc")
DAU_PHONG_HOP = dau_the("Phòng họp", f"Đặt trong khung {config.GIO_PHONG_HOP[0]:%H:%M} – {config.GIO_PHONG_HOP[1]:%H:%M} · "
                                     f"mỗi lượt tối đa {config.HOP_PHUT[1] // 60} tiếng")
DAU_QUAN_TRI = dau_the("Quản trị", "Model, câu trả lời, nhân viên, bảng công, đơn xin nghỉ, phòng họp và công việc")

theme = gr.themes.Soft(
    primary_hue="violet", neutral_hue="slate", radius_size="lg",
    font=["Segoe UI", "Inter", "Roboto", "Helvetica Neue", "Arial", "sans-serif"],
).set(
    body_text_color=CHU,
    block_border_width="0px", block_shadow="none", block_background_fill="transparent",
    block_label_text_color=CHU_PHU, block_label_text_weight="500", block_title_text_color=CHU_PHU,
    block_label_background_fill="transparent", block_title_background_fill="transparent",
    block_title_padding="0 0 2px", block_label_padding="0 0 2px", block_label_border_width="0px",
    block_title_text_weight="500",
    input_background_fill="#f4f6f9", input_background_fill_focus="#ffffff",
    input_border_color=VIEN, input_border_color_focus=MAU, input_shadow="none", input_shadow_focus=f"0 0 0 3px {MAU}22",
    button_primary_background_fill=MAU, button_primary_background_fill_hover=MAU,
    button_primary_text_color="#ffffff", button_primary_border_color="transparent",
    button_primary_shadow="0 6px 16px rgba(124, 92, 230, .22)",
    button_secondary_background_fill="#ffffff", button_secondary_background_fill_hover="#f3f7fa",
    button_secondary_text_color=CHU, button_secondary_border_color=VIEN,
    button_cancel_background_fill="#fff1f2", button_cancel_background_fill_hover="#ffe4e6",
    button_cancel_text_color="#e11d48", button_cancel_border_color="#fecdd3",
    checkbox_label_background_fill="#ffffff", checkbox_label_background_fill_hover="#f3f7fa",
    checkbox_label_background_fill_selected=f"{MAU}14", checkbox_label_border_color=VIEN,
    checkbox_label_border_color_selected=MAU, checkbox_label_text_color_selected=MAU,
    checkbox_label_border_width="1px", checkbox_label_shadow="none",
)

with gr.Blocks(title="Trợ lý nội bộ", theme=theme, css=CSS, head=DAU_TRANG, js=EP_GIAO_DIEN_SANG) as demo:
    ctx = gr.State({})  # ngữ cảnh riêng từng phiên (last_intent)
    da_dang_nhap = gr.State(False)  # đăng nhập Quản trị, riêng từng phiên
    nv_phien = gr.State(None)  # nhân viên vừa nhập đúng mã + PIN ở tab Chấm công / Xin nghỉ (để hỏi trong Chat)

    with gr.Column(elem_id="thanh-ben"):
        gr.HTML(THUONG_HIEU, padding=False)
        menu = gr.Radio([(ten, ma) for ten, ma, _ in MENU], value=MENU[0][1], show_label=False, container=False,
                        elem_id="menu")

    with gr.Tabs(selected=MENU[0][1], elem_id="noi-dung") as cac_tab:
        with gr.Tab("💬 Chat", id="chat"):
            with gr.Column(elem_id="the-chat", elem_classes=["the", "the-hep"]):
                gr.HTML(DAU_CHAT, elem_classes=["khoi-dau"], padding=False)
                chat = gr.Chatbot(
                    value=loi_chao(), type="messages", height=440, show_label=False, container=False,
                    elem_id="khung-chat", layout="bubble",
                    avatar_images=(str(ASSETS / "user.svg"), str(ASSETS / "bot.svg")),
                )
                with gr.Row(elem_id="thanh-nhap"):
                    o_nhap = gr.Textbox(placeholder="Nhập câu hỏi…", show_label=False, container=False, scale=8,
                                        autofocus=True, elem_id="o-nhap")
                    nut_gui = gr.Button("➤", scale=0, elem_id="nut-gui")
                # Nút chọn chủ đề khi bot hỏi lại có gợi ý (ẩn khi không có gợi ý)
                with gr.Row(elem_id="nut-goi-y"):
                    nut_gy = [gr.Button(visible=False, size="sm", variant="secondary", scale=0)
                              for _ in range(SO_NUT_GOI_Y)]
                with gr.Column(elem_id="goi-y"):
                    gr.Examples(VI_DU, inputs=o_nhap, label="Gợi ý câu hỏi")
                with gr.Row(elem_id="chan-chat"):
                    o_model = gr.Markdown(thong_tin_model())
                    nut_xoa = gr.Button("Xóa hội thoại", size="sm", scale=0, elem_id="nut-xoa")

        with gr.Tab("📊 Tổng quan", id="tong_quan"):
            with gr.Column(elem_id="the-tong-quan"):
                with gr.Row(elem_id="tq-loc"):
                    gr.HTML(DAU_TONG_QUAN, padding=False)
                    tq_ky = gr.Radio([(f"{n} ngày qua", n) for n in tong_quan.KY], value=tong_quan.KY[-1],
                                     show_label=False, container=False, scale=0, min_width=260, elem_id="tq-ky")
                    nut_tq = gr.Button("Cập nhật", variant="secondary", size="sm", scale=0, min_width=100, elem_id="tq-moi")
                tq_html = gr.HTML(padding=False)

        with gr.Tab("🕘 Chấm công", id="cham_cong"):
            with gr.Column(elem_id="the-cham-cong", elem_classes=["the", "the-hep"]):
                gr.HTML(DAU_CHAM_CONG, elem_classes=["khoi-dau"], padding=False)
                muc("Nhân viên")
                with gr.Row():
                    cc_ma = gr.Textbox(label="Mã nhân viên", placeholder="VD: NV001")
                    cc_pin = gr.Textbox(label="Mã PIN", type="password", placeholder="4–6 chữ số", max_length=6)
                with gr.Row():
                    nut_vao = gr.Button("Vào ca", elem_id="nut-vao")
                    nut_ra = gr.Button("Tan ca", elem_id="nut-ra")
                nut_ls = gr.Button("📅 Xem bảng công tháng này", variant="secondary")
                cc_kq = gr.Markdown()
                cc_bang = gr.Dataframe(headers=cc.COT_BANG, interactive=False, visible=False, wrap=True)

        with gr.Tab("📝 Xin nghỉ", id="xin_nghi"):
            with gr.Column(elem_id="the-xin-nghi", elem_classes=["the", "the-hep"]):
                gr.HTML(DAU_XIN_NGHI, elem_classes=["khoi-dau"], padding=False)
                muc("Nhân viên")
                with gr.Row():
                    xn_ma = gr.Textbox(label="Mã nhân viên", placeholder="VD: NV001")
                    xn_pin = gr.Textbox(label="Mã PIN", type="password", placeholder="4–6 chữ số", max_length=6)
                muc("Nội dung đơn")
                xn_loai = gr.Radio([(ten, ma) for ma, ten in xn.LOAI.items()], value="nghi_phep", show_label=False,
                                   container=False, elem_id="loai-don")
                with gr.Row():
                    xn_tu = gr.Textbox(label="Ngày", placeholder="VD: 24/12/2026")
                    xn_den = gr.Textbox(label="Đến ngày", placeholder="Trống nếu nghỉ 1 ngày")
                    xn_gio = gr.Textbox(label="Giờ đến dự kiến", placeholder="VD: 9:30", visible=False)
                xn_ly_do = gr.Textbox(label="Lý do", lines=2, max_length=xn.MAX_LY_DO, placeholder="Ngắn gọn, VD: về quê")
                nut_gui_don = gr.Button("Gửi đơn", variant="primary")
                muc("Đơn đã gửi")
                nut_don_toi = gr.Button("📋 Xem đơn của tôi và số ngày phép còn lại", variant="secondary")
                with gr.Row(elem_classes=["hang-day"]):
                    xn_id_huy = gr.Textbox(label="Hủy đơn đang chờ duyệt", placeholder="Mã đơn, VD: 3", scale=3)
                    nut_huy_don = gr.Button("Hủy đơn", variant="stop", scale=1, min_width=110)
                xn_kq = gr.Markdown()
                xn_bang = gr.Dataframe(headers=xn.COT_DON, interactive=False, visible=False, wrap=True)

        with gr.Tab("📅 Phòng họp", id="phong_hop") as tab_phong:
            with gr.Column(elem_id="the-phong-hop", elem_classes=["the", "the-rong"]):
                gr.HTML(DAU_PHONG_HOP, elem_classes=["khoi-dau"], padding=False)
                muc("Lịch phòng")
                with gr.Row(elem_classes=["hang-day"]):
                    ph_ngay_xem = gr.Textbox(label="Ngày cần xem", placeholder="Trống là hôm nay, VD: 24/12/2026", scale=3)
                    nut_lich = gr.Button("🔍 Xem phòng trống", variant="secondary", scale=1)
                ph_lich_kq = gr.Markdown()
                ph_lich = gr.Dataframe(headers=ph.COT_LICH, interactive=False, wrap=True)
                muc("Đặt phòng")
                with gr.Row():
                    ph_ma = gr.Textbox(label="Mã nhân viên", placeholder="VD: NV001")
                    ph_pin = gr.Textbox(label="Mã PIN", type="password", placeholder="4–6 chữ số", max_length=6)
                    ph_phong = gr.Dropdown([("Tự chọn phòng vừa đủ chỗ", "")] + [(ph.nhan_phong(p), p["ma"])
                                           for p in ph.ds_phong()], value="", label="Phòng")
                with gr.Row():
                    ph_ngay = gr.Textbox(label="Ngày", placeholder="VD: 24/12/2026")
                    ph_bd = gr.Textbox(label="Từ giờ", placeholder="VD: 14:00")
                    ph_kt = gr.Textbox(label="Đến giờ", placeholder="VD: 15:30")
                    ph_so = gr.Number(label="Số người", value=None, precision=0, minimum=0)
                ph_nd = gr.Textbox(label="Nội dung họp", max_length=ph.MAX_NOI_DUNG, placeholder="VD: họp dự án")
                nut_dat = gr.Button("Đặt phòng", variant="primary")
                muc("Lượt đặt của tôi")
                nut_dat_toi = gr.Button("📋 Xem các lượt đặt sắp tới của tôi", variant="secondary")
                with gr.Row(elem_classes=["hang-day"]):
                    ph_id_huy = gr.Textbox(label="Hủy lượt đặt (cần mã nhân viên + PIN ở trên)", placeholder="Mã đặt, VD: 3", scale=3)
                    nut_huy_dat = gr.Button("Hủy lượt đặt", variant="stop", scale=1, min_width=110)
                ph_kq = gr.Markdown()
                ph_bang = gr.Dataframe(headers=ph.COT_DAT, interactive=False, visible=False, wrap=True)

        with gr.Tab("⚙️ Quản trị", id="quan_tri"):
            with gr.Column(elem_id="the-quan-tri", elem_classes=["the", "the-rong"]):
                gr.HTML(DAU_QUAN_TRI, elem_classes=["khoi-dau"], padding=False)
                with gr.Row(elem_classes=["hang-day"]):
                    o_mat_khau = gr.Textbox(label="Mật khẩu quản trị", type="password", scale=4)
                    nut_dang_nhap = gr.Button("Đăng nhập", variant="primary", scale=1)
                qt_kq = gr.Markdown()
                with gr.Column(visible=False) as khu_qt:
                    with gr.Accordion("🤖 Model", open=False):
                        gr.Markdown("Train lại mất khoảng 2–3 phút. Trong lúc train, bot vẫn trả lời bằng model cũ.",
                                    elem_classes=["ghi-chu"])
                        nut_train = gr.Button("Train lại và nạp model mới", variant="primary")
                        log_train = gr.Textbox(label="Kết quả train", lines=14, interactive=False)

                    with gr.Accordion("✏️ Sửa câu trả lời", open=False):
                        gr.Markdown("Chọn chủ đề, chọn câu trả lời, sửa rồi bấm Lưu. Bot dùng câu mới ngay, không cần "
                                    "train lại. Có thể dùng `{gio}`, `{thu}`, `{ngay}` để bot tự điền giờ, thứ, ngày hiện tại.",
                                    elem_classes=["ghi-chu"])
                        with gr.Row():
                            sua_tag = gr.Dropdown(label="Chủ đề", choices=_ds_chu_de(), value=None)
                            # allow_custom_value: app khởi động lại thì máy chủ quên danh sách đã nạp; không có cờ này
                            # Gradio báo lỗi "not in the list of choices" thay vì CHUA_DANG_NHAP.
                            # Giá trị lạ bị teach.sua_cau_tra_loi từ chối.
                            sua_muc = gr.Dropdown(label="Câu trả lời cần sửa", choices=[], value=None,
                                                  allow_custom_value=True)
                        sua_noi_dung = gr.Textbox(label="Nội dung", lines=4, max_length=teach.MAX_TRA_LOI)
                        sua_cu = gr.State("")  # nội dung lúc mở ra sửa
                        nut_luu_tl = gr.Button("Lưu câu trả lời", variant="primary")
                        sua_kq = gr.Markdown()

                    with gr.Accordion("👥 Nhân viên chấm công", open=False):
                        gr.Markdown("Thêm mới cần đủ mã, họ tên, PIN. Sửa nhân viên cũ: nhập mã + tên mới; "
                                    "để trống PIN, phòng ban nếu giữ như cũ. PIN được băm trước khi lưu.", elem_classes=["ghi-chu"])
                        bang_nv = gr.Dataframe(headers=cc.COT_NHAN_VIEN, interactive=False, label="Danh sách nhân viên")
                        with gr.Row():
                            nv_ma = gr.Textbox(label="Mã NV", placeholder="NV001")
                            nv_ten = gr.Textbox(label="Họ tên")
                            nv_phong = gr.Textbox(label="Phòng ban", placeholder="VD: Kỹ thuật", max_length=60)
                            nv_pin = gr.Textbox(label="Mã PIN (4–6 số)", type="password", max_length=6,
                                                placeholder="4–6 chữ số")
                        with gr.Row():
                            nut_luu_nv = gr.Button("Lưu nhân viên", variant="primary")
                            nut_xoa_nv = gr.Button("Xóa nhân viên (theo mã)", variant="stop")
                        nv_kq = gr.Markdown()

                    with gr.Accordion("📊 Bảng chấm công", open=False):
                        with gr.Row():
                            bc_thang = gr.Textbox(label="Tháng (YYYY-MM)", value=cc.thang_nay)
                            bc_ma = gr.Textbox(label="Mã NV (để trống: tất cả)")
                        with gr.Row():
                            nut_xem_bc = gr.Button("Xem bảng công", variant="secondary")
                            nut_xuat_bc = gr.Button("Xuất Excel", variant="primary")
                        bc_kq = gr.Markdown()
                        bc_tong = gr.Dataframe(headers=cc.COT_TONG_HOP, interactive=False, label="Tổng hợp theo nhân viên")
                        bc_chi_tiet = gr.Dataframe(headers=cc.COT_BANG, interactive=False, label="Chi tiết theo ngày",
                                                   wrap=True)
                        bc_file = gr.File(label="File Excel", visible=False)

                    with gr.Accordion("📝 Đơn xin nghỉ", open=False):
                        gr.Markdown("Bấm Duyệt hoặc Từ chối rồi xác nhận. Muốn đổi quyết định của đơn đã xử lý: bỏ chọn "
                                    "\"Chỉ hiện đơn chờ duyệt\" để xem mã đơn, nhập mã rồi bấm quyết định mới.",
                                    elem_classes=["ghi-chu"])
                        with gr.Row(elem_classes=["hang-day"]):
                            dn_chi_cho = gr.Checkbox(label="Chỉ hiện đơn chờ duyệt", value=True)
                            nut_xem_dn = gr.Button("Xem đơn", variant="secondary")
                        dn_bang = gr.Dataframe(headers=xn.COT_DON, interactive=False, wrap=True, label="Đơn xin nghỉ")
                        with gr.Row():
                            dn_id = gr.Textbox(label="Mã đơn", placeholder="VD: 3", scale=1)
                            dn_ghi_chu = gr.Textbox(label="Ghi chú (bắt buộc khi từ chối)", scale=3)
                        with gr.Row():
                            nut_duyet_dn = gr.Button("Duyệt", variant="primary")
                            nut_tu_choi_dn = gr.Button("Từ chối", variant="stop")
                        dn_cho = gr.State(None)  # quyết định đang chờ xác nhận
                        with gr.Column(visible=False) as dn_khung:
                            dn_hoi = gr.Markdown()
                            with gr.Row():
                                nut_bo_dn = gr.Button("Quay lại", variant="secondary")
                                nut_xn_dn = gr.Button("Xác nhận", variant="primary")
                        dn_kq = gr.Markdown()

                    with gr.Accordion("📅 Đặt phòng họp", open=False):
                        gr.Markdown("Các lượt đặt sắp tới. Hủy thì phải ghi lý do; hãy báo cho người đặt vì app chưa gửi thông báo.",
                                    elem_classes=["ghi-chu"])
                        nut_xem_dp = gr.Button("Xem lượt đặt", variant="secondary")
                        dp_bang = gr.Dataframe(headers=ph.COT_DAT, interactive=False, wrap=True, label="Lượt đặt sắp tới")
                        with gr.Row(elem_classes=["hang-day"]):
                            dp_id = gr.Textbox(label="Mã đặt", placeholder="VD: 3", scale=1)
                            dp_ly_do = gr.Textbox(label="Lý do hủy (bắt buộc)", scale=3)
                            nut_huy_dp = gr.Button("Hủy lượt đặt", variant="stop", scale=1)
                        dp_kq = gr.Markdown()

                    with gr.Accordion("📌 Công việc", open=False):
                        gr.Markdown("Giao việc cho nhân viên và cập nhật trạng thái. Tab Tổng quan chỉ hiện số lượng việc.",
                                    elem_classes=["ghi-chu"])
                        with gr.Row():
                            cv_ten = gr.Textbox(label="Công việc", max_length=cv.MAX_TEN_VIEC, scale=3)
                            cv_ma = gr.Textbox(label="Mã NV", placeholder="NV001", scale=1)
                            cv_han = gr.Textbox(label="Hạn", placeholder="VD: 24/12/2026", scale=1)
                        nut_giao = gr.Button("Giao việc", variant="primary")
                        with gr.Row(elem_classes=["hang-day"]):
                            cv_chi = gr.Checkbox(label="Chỉ hiện việc đang thực hiện", value=True)
                            nut_xem_cv = gr.Button("Xem công việc", variant="secondary")
                        cv_bang = gr.Dataframe(headers=cv.COT_VIEC, interactive=False, wrap=True, label="Công việc")
                        with gr.Row(elem_classes=["hang-day"]):
                            cv_id = gr.Textbox(label="Mã việc", placeholder="VD: 3")
                            nut_xong = gr.Button("Hoàn thành", variant="primary", min_width=110)
                            nut_mo_lai = gr.Button("Mở lại", variant="secondary", min_width=110)
                            nut_huy_cv = gr.Button("Hủy việc", variant="stop", min_width=110)
                        cv_kq = gr.Markdown()

    # Chat
    vao = [o_nhap, chat, ctx, nv_phien]
    o_don = [xn_ma, xn_loai, xn_tu, xn_den, xn_gio, xn_ly_do]  # khớp thứ tự O_DON
    o_phong = [ph_ma, ph_phong, ph_ngay, ph_bd, ph_kt, ph_so, ph_nd]  # khớp thứ tự O_PHONG
    ra = [o_nhap, chat, ctx, *nut_gy, *o_don, *o_phong]
    o_nhap.submit(tra_loi, vao, ra)
    nut_gui.click(tra_loi, vao, ra)
    for nut in nut_gy:  # nút gợi ý gửi tên chủ đề (nhãn của nút) như một tin nhắn
        nut.click(tra_loi, [nut, chat, ctx, nv_phien], ra)
    nut_xoa.click(xoa, None, [chat, ctx, *nut_gy])
    chat.clear(xoa, None, [chat, ctx, *nut_gy])  # nút thùng rác có sẵn của Chatbot cũng xóa luôn ngữ cảnh

    # Menu bên trái chuyển tab ngay trên trình duyệt, không gọi máy chủ
    menu.change(None, menu, cac_tab, js="(tab) => ({selected: tab, __type__: 'update'})")

    # Tổng quan: tính lại khi mở trang, mở tab, đổi khoảng thời gian hoặc bấm Cập nhật
    for su_kien in (demo.load, menu.change, tq_ky.change, nut_tq.click):
        su_kien(xem_tong_quan, tq_ky, tq_html, show_progress="hidden")

    # Chấm công
    cc_vao = [cc_ma, cc_pin, nv_phien]
    cc_ra = [cc_kq, cc_pin, cc_bang, nv_phien]
    nut_vao.click(cham_vao, cc_vao, cc_ra)
    nut_ra.click(cham_ra, cc_vao, cc_ra)
    nut_ls.click(xem_lich_su, cc_vao, cc_ra)

    # Xin nghỉ
    xn_loai.change(doi_loai_don, xn_loai, [xn_den, xn_gio])
    nut_gui_don.click(gui_don, [xn_ma, xn_pin, xn_loai, xn_tu, xn_den, xn_gio, xn_ly_do, nv_phien],
                      [xn_kq, xn_pin, xn_bang, nv_phien, xn_tu, xn_den, xn_gio, xn_ly_do])
    nut_don_toi.click(xem_don_cua_toi, [xn_ma, xn_pin, nv_phien], [xn_kq, xn_pin, xn_bang, nv_phien])
    nut_huy_don.click(huy_don, [xn_ma, xn_pin, xn_id_huy, nv_phien],
                      [xn_kq, xn_pin, xn_bang, nv_phien, xn_id_huy])

    # Phòng họp
    for su_kien in (tab_phong.select, demo.load, nut_lich.click, ph_ngay_xem.submit):
        su_kien(xem_lich_phong, ph_ngay_xem, [ph_lich, ph_lich_kq])
    nut_dat.click(dat_phong, [ph_ma, ph_pin, *o_phong[1:], ph_ngay_xem, nv_phien],
                  [ph_kq, ph_pin, ph_bang, nv_phien, ph_ngay_xem, ph_lich, ph_ngay, ph_bd, ph_kt, ph_so, ph_nd])
    nut_dat_toi.click(xem_dat_cua_toi, [ph_ma, ph_pin, nv_phien], [ph_kq, ph_pin, ph_bang, nv_phien])
    nut_huy_dat.click(huy_dat, [ph_ma, ph_pin, ph_id_huy, ph_ngay_xem, nv_phien],
                      [ph_kq, ph_pin, ph_bang, nv_phien, ph_lich, ph_id_huy])

    # Quản trị
    for su_kien in (nut_xem_cv.click, cv_chi.input):
        su_kien(xem_viec, [da_dang_nhap, cv_chi], [cv_bang, cv_kq])
    nut_giao.click(giao_viec, [da_dang_nhap, cv_chi, cv_ten, cv_ma, cv_han], [cv_bang, cv_kq, cv_ten, cv_ma, cv_han])
    for nut, trang_thai, api in ((nut_xong, "hoan_thanh", "xong_viec"), (nut_mo_lai, "dang_lam", "mo_lai_viec"),
                                 (nut_huy_cv, "da_huy", "huy_viec")):
        nut.click(_doi_viec(trang_thai), [da_dang_nhap, cv_chi, cv_id], [cv_bang, cv_kq, cv_id], api_name=api)
    nut_xem_dp.click(xem_dat_qt, da_dang_nhap, [dp_bang, dp_kq])
    nut_huy_dp.click(huy_dat_qt, [da_dang_nhap, dp_id, dp_ly_do], [dp_bang, dp_kq, dp_id, dp_ly_do])
    dang_nhap_ra = [da_dang_nhap, qt_kq, khu_qt]
    mo_sua_ra = [sua_tag, sua_muc, sua_noi_dung, sua_cu, sua_kq]
    for su_kien in (nut_dang_nhap.click, o_mat_khau.submit):
        su_kien(dang_nhap, o_mat_khau, dang_nhap_ra).then(ds_nhan_vien, da_dang_nhap, bang_nv).then(
            mo_sua, None, mo_sua_ra)
    # .input: chỉ chạy khi người dùng chọn, không chạy khi code đặt lại danh sách
    sua_tag.input(chon_chu_de_sua, [da_dang_nhap, sua_tag], [sua_muc, sua_noi_dung, sua_cu, sua_kq])
    sua_muc.input(chon_muc_sua, [da_dang_nhap, sua_tag, sua_muc], [sua_noi_dung, sua_cu, sua_kq])
    nut_luu_tl.click(luu_cau_tra_loi, [da_dang_nhap, sua_tag, sua_muc, sua_cu, sua_noi_dung],
                     [sua_cu, sua_kq])
    nut_luu_nv.click(luu_nv, [da_dang_nhap, nv_ma, nv_ten, nv_phong, nv_pin], [bang_nv, nv_kq, nv_pin])
    nut_xoa_nv.click(xoa_nv, [da_dang_nhap, nv_ma], [bang_nv, nv_kq])
    bc_ra = [bc_tong, bc_chi_tiet, bc_kq, bc_file]
    nut_xem_bc.click(xem_bang_cong, [da_dang_nhap, bc_thang, bc_ma], bc_ra)
    nut_xuat_bc.click(xuat_bang_cong, [da_dang_nhap, bc_thang, bc_ma], bc_ra)
    nut_train.click(train_lai, da_dang_nhap, [log_train, o_model])
    dn_ra = [dn_bang, dn_kq, dn_id, dn_ghi_chu, dn_cho, dn_khung]
    nut_xem_dn.click(xem_don_qt, [da_dang_nhap, dn_chi_cho], [dn_bang, dn_kq])
    dn_chi_cho.input(xem_don_qt, [da_dang_nhap, dn_chi_cho], [dn_bang, dn_kq])
    dn_hoi_ra = [dn_cho, dn_khung, dn_hoi, nut_xn_dn, dn_kq]
    nut_duyet_dn.click(hoi_duyet, [da_dang_nhap, dn_id, dn_ghi_chu], dn_hoi_ra)
    nut_tu_choi_dn.click(hoi_tu_choi, [da_dang_nhap, dn_id, dn_ghi_chu], dn_hoi_ra)
    nut_xn_dn.click(xac_nhan_don, [da_dang_nhap, dn_chi_cho, dn_cho], dn_ra)
    nut_bo_dn.click(bo_xac_nhan, None, [dn_cho, dn_khung])
    for o in (dn_id, dn_ghi_chu):  # sửa ô nhập thì khung xác nhận cũ không còn đúng
        o.input(bo_xac_nhan, None, [dn_cho, dn_khung])


if __name__ == "__main__":
    # 0.0.0.0 để truy cập được từ ngoài container
    # allowed_paths: cho trình duyệt tải ảnh avatar trong assets/ (dùng ở thanh tiêu đề)
    demo.launch(server_name="0.0.0.0", server_port=7860, allowed_paths=[str(ASSETS)])
