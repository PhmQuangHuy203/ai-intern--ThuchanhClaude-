"""Giao diện chat Gradio cho IntentBot, cổng 7860.

Mỗi tab trình duyệt có một `gr.State` riêng (dict ngữ cảnh), nên câu nối tiếp như
"còn thứ Bảy thì sao?" chỉ dựa vào câu trước của chính người đó.

- Tab "Chat": hỏi đáp; mục "Dạy bot" để người dùng gửi câu kèm chủ đề đúng (và câu trả lời nếu muốn)
  vào hàng chờ duyệt.
- Tab "Chấm công": nhân viên nhập mã NV + mã PIN để vào ca / tan ca, xem bảng công tháng này của mình.
  Sau đó hỏi trong Chat "hôm nay tôi chấm công chưa?" thì bot trả lời theo dữ liệu chấm công (nhớ 15 phút).
- Tab "Quản trị" (mật khẩu ADMIN_PASSWORD): duyệt / xóa câu trong hàng chờ (duyệt xong bot nạp lại dữ liệu
  ngay), sửa câu trả lời đang có, train lại và nạp model mới; quản lý nhân viên chấm công, xem bảng công và xuất Excel.

Chạy: docker compose up app  ->  http://localhost:7860
"""
from __future__ import annotations

import hmac
import tempfile
import time
from pathlib import Path

import gradio as gr

import cham_cong as cc
import config
import teach
from bot import CLARIFY, IntentBot
from dataset import load_intents
from preprocess import normalize_no_accents

BOT = IntentBot.from_models()

ASSETS = config.BASE_DIR / "assets"
VI_DU = [
    "Mỗi năm được nghỉ phép bao nhiêu ngày?",
    "giờ làm việc thế nào?",
    "còn thứ Bảy thì sao?",
    "pass wifi cty la gi",
    "tôi muốn xin việc",
    "Thời tiết hôm nay thế nào?",
    "hôm nay tôi chấm công chưa?",
    "tháng này tôi đi muộn mấy lần?",
]
COT_CHO_DUYET = ["id", "thoi_gian", "cau", "tag", "tra_loi"]
# Tên dễ đọc của từng chủ đề; tag mới chưa có ở đây thì hiện tag (bỏ dấu gạch dưới)
TEN_CHU_DE = {
    "nghi_phep": "nghỉ phép", "luong_thuong": "lương thưởng", "gio_lam_viec": "giờ làm việc", "wifi": "wifi",
    "cham_cong": "chấm công", "bao_hiem": "bảo hiểm", "dong_phuc": "đồng phục", "phong_hop": "phòng họp",
    "tang_ca": "làm thêm giờ", "lien_he_hr": "liên hệ Nhân sự", "tuyen_dung": "tuyển dụng", "gui_xe": "gửi xe",
    "chao_hoi": "chào hỏi", "tam_biet": "tạm biệt", "hoi_tham": "hỏi thăm (thời tiết, ngày giờ, sức khỏe)",
}
KHONG_GIOI_THIEU = {"chao_hoi", "tam_biet", "hoi_tham"}  # chủ đề không cần kể trong lời chào


def ten_chu_de(tag: str) -> str:
    return TEN_CHU_DE.get(tag, tag.replace("_", " "))


def loi_chao() -> list[dict]:
    """Tin nhắn đầu tiên của bot, liệt kê các chủ đề đang có (tự cập nhật khi thêm chủ đề)."""
    chu_de = [ten_chu_de(t) for t in BOT.intents if t not in KHONG_GIOI_THIEU]
    return [{"role": "assistant", "content": (
        "Xin chào! Mình là trợ lý nội bộ của công ty. Mình có thể giúp bạn về "
        f"{', '.join(chu_de)}. Bạn cần hỏi gì? (Gõ không dấu cũng được.)"
    )}]


def thong_tin_model() -> str:
    return f"Model `{BOT.model_name}` · ngưỡng hỏi lại {BOT.threshold:.2f}"


def lua_chon_chu_de() -> list[tuple[str, str]]:
    """(nhãn hiển thị, tag) cho dropdown: tên chủ đề kèm một câu mẫu để người dùng dễ hiểu."""
    return [
        (f"{ten_chu_de(tag)} – ví dụ: {it['patterns'][0]}", tag)
        for tag, it in BOT.intents.items() if it["patterns"]
    ]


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


def tra_loi(tin_nhan: str, lich_su: list[dict], ctx: dict, nv_phien: dict | None = None):
    """Nhận câu hỏi, thêm cặp (người dùng, bot) vào lịch sử, xóa ô nhập.

    Điền câu vừa hỏi sẵn vào mục "Dạy bot"; nếu bot chưa hiểu thì mở mục đó ra.
    Câu hỏi trạng thái chấm công của chính mình được trả lời từ dữ liệu chấm công, không qua model.
    """
    tin_nhan = (tin_nhan or "").strip()
    if not tin_nhan:
        return "", lich_su, ctx, gr.update(), gr.update()
    cau_tra_loi = tra_cuu_cham_cong(normalize_no_accents(tin_nhan), nv_phien) or BOT.reply(tin_nhan, ctx)
    lich_su = lich_su + [
        {"role": "user", "content": tin_nhan},
        {"role": "assistant", "content": cau_tra_loi},
    ]
    mo = gr.update(open=True) if cau_tra_loi == CLARIFY else gr.update()
    return "", lich_su, ctx, tin_nhan, mo


def xoa():
    return loi_chao(), {}


def gui_day_bot(cau: str, tag: str | None, tra_loi: str):
    ok, thong_bao = teach.them_cho_duyet(cau, tag or "", tra_loi=tra_loi)
    # Gửi được thì xóa ô câu trả lời để lần dạy sau không gửi nhầm câu trả lời cũ
    return thong_bao, ("" if ok else gr.update())


# ---- Tab Quản trị ----
# Trạng thái đăng nhập nằm ở máy chủ (gr.State): app khởi động lại thì mất, dù trang vẫn hiện khu Quản trị.
CHUA_DANG_NHAP = ("⚠️ Phiên quản trị đã hết (app vừa khởi động lại hoặc chưa đăng nhập). "
                  "Bấm F5, nhập mật khẩu và bấm **Đăng nhập** lại rồi thao tác lại.")

def _bang_cho_duyet():
    cho = teach.doc_cho_duyet()
    bang = [[c.get(k, "") for k in COT_CHO_DUYET] for c in cho]
    nhan = [
        (f"#{c['id']} [{c['tag']}] {c['cau']}" + (f" → {c['tra_loi']}" if c.get("tra_loi") else ""), c["id"])
        for c in cho
    ]
    return bang, gr.update(choices=nhan, value=[])


def dang_nhap(mat_khau: str):
    if not config.ADMIN_PASSWORD:
        return False, "Tab Quản trị đang khóa: đặt biến ADMIN_PASSWORD trong compose.yaml.", *_an_hien(False)
    if not hmac.compare_digest((mat_khau or "").encode(), config.ADMIN_PASSWORD.encode()):
        return False, "Sai mật khẩu.", *_an_hien(False)
    return True, "Đã đăng nhập.", *_an_hien(True)


def _an_hien(hien: bool):
    bang, chon = _bang_cho_duyet() if hien else ([], gr.update(choices=[], value=[]))
    return gr.update(visible=hien), bang, chon


def lam_moi(da_dang_nhap: bool):
    if not da_dang_nhap:
        return [], gr.update(choices=[], value=[]), CHUA_DANG_NHAP
    return *_bang_cho_duyet(), ""


def duyet_cau(da_dang_nhap: bool, ids: list[int]):
    """Ghi câu đã duyệt vào intents.json rồi nạp lại bot: cặp hỏi–đáp có hiệu lực ngay, chưa cần train."""
    global BOT
    if not da_dang_nhap:
        return [], gr.update(choices=[], value=[]), CHUA_DANG_NHAP
    if not ids:
        return *_bang_cho_duyet(), "Chưa chọn câu nào."
    n = teach.duyet(ids)
    if n:
        BOT = IntentBot.from_models()
    return *_bang_cho_duyet(), (
        f"Đã cập nhật {n} câu vào data/intents.json. Câu hỏi có kèm câu trả lời được dùng ngay; "
        "bấm \"Train lại\" để bot nhận ra cả những cách hỏi tương tự."
    )


def xoa_cau(da_dang_nhap: bool, ids: list[int]):
    if not da_dang_nhap:
        return [], gr.update(choices=[], value=[]), CHUA_DANG_NHAP
    if not ids:
        return *_bang_cho_duyet(), "Chưa chọn câu nào."
    n = teach.xoa(ids)
    return *_bang_cho_duyet(), f"Đã xóa {n} câu khỏi hàng chờ."


def train_lai(da_dang_nhap: bool):
    """Train lại bằng train.py rồi nạp model mới cho mọi phiên chat."""
    global BOT
    if not da_dang_nhap:
        return CHUA_DANG_NHAP, gr.update(), gr.update()
    ok, log = teach.train_lai()
    if not ok:
        return f"Train thất bại, bot vẫn dùng model cũ.\n\n{log}", gr.update(), gr.update()
    BOT = IntentBot.from_models()
    return log, thong_tin_model(), gr.update(choices=lua_chon_chu_de())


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


# ---- Quản trị: nhân viên và bảng công ----

def ds_nhan_vien(da_dang_nhap: bool):
    return cc.bang_nhan_vien() if da_dang_nhap else []


def luu_nv(da_dang_nhap: bool, ma: str, ten: str, pin: str):
    if not da_dang_nhap:
        return [], CHUA_DANG_NHAP, gr.update()
    ok, tb = cc.luu_nhan_vien(ma, ten, pin)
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
    bang = cc.bang_cong(cc.doc_luot(), thang, (ma or "").strip() or None)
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
# Màu chủ đạo xanh ngọc; khung chat dạng thẻ bo tròn ở giữa màn hình, giống một cửa sổ chat hỗ trợ.
MAU = "#1fb5d3"
CSS = f"""
.gradio-container {{ max-width: 1000px !important; margin: 0 auto !important; }}
body, .gradio-container {{ background: #eef3f6 !important; }}

/* Thẻ chat */
#the-chat {{ max-width: 520px; margin: 12px auto 0; background: #fff; border-radius: 26px; overflow: hidden;
            box-shadow: 0 14px 40px rgba(20, 60, 80, .14); gap: 0 !important; padding: 0 !important;
            border: none !important; }}
#dau-chat {{ background: {MAU}; color: #fff; padding: 14px 20px; display: flex; align-items: center; gap: 12px; }}
#dau-chat img {{ width: 42px; height: 42px; border-radius: 50%; background: #fff; padding: 2px; }}
#dau-chat .ten {{ font-weight: 700; letter-spacing: .06em; font-size: 15px; }}
#dau-chat .trang-thai {{ font-size: 12px; opacity: .95; }}
#dau-chat .cham {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #7dffa8;
                  margin-right: 5px; box-shadow: 0 0 0 2px rgba(255,255,255,.35); }}

/* Bong bóng tin nhắn: bot xanh bên trái, người dùng nhạt bên phải */
#khung-chat {{ background: #fff !important; border: none !important; }}
#khung-chat .message.bot {{ background: {MAU} !important; border: none !important; color: #fff !important;
                           border-radius: 18px 18px 18px 4px !important; text-align: left !important; }}
#khung-chat .message.bot * {{ color: #fff !important; }}
#khung-chat .message.user {{ background: #eaf6f9 !important; border: none !important; color: #23323f !important;
                            border-radius: 18px 18px 4px 18px !important; }}
#khung-chat .message.user * {{ color: #23323f !important; }}
#khung-chat .avatar-container img {{ border-radius: 50%; }}

/* Thanh nhập */
#thanh-nhap {{ border-top: 1px solid #e6edf1; padding: 10px 14px !important; align-items: center !important;
              gap: 8px !important; background: #fff; }}
#o-nhap textarea {{ border-radius: 999px !important; background: #f3f7f9 !important; border: none !important;
                   padding: 10px 16px !important; color: #23323f !important; }}
#nut-gui {{ min-width: 44px !important; max-width: 44px !important; height: 44px; border-radius: 50% !important;
           background: {MAU} !important; color: #fff !important; font-size: 18px; padding: 0 !important; }}

/* Gợi ý và chân thẻ */
#goi-y {{ padding: 4px 14px 0 !important; background: #fff; }}
#goi-y button {{ border-radius: 999px !important; font-size: 13px !important; }}
#chan-chat {{ padding: 6px 16px 12px !important; align-items: center !important; background: #fff;
             justify-content: space-between; }}
#chan-chat .prose, #chan-chat p {{ font-size: 11px !important; color: #8a99a6 !important; margin: 0; }}
#nut-xoa {{ max-width: 150px; font-size: 12px !important; background: transparent !important;
           color: #6b7c8a !important; border: 1px solid #dbe4ea !important; border-radius: 999px !important; }}

/* Chấm công: thẻ cùng bề rộng với khung chat */
#the-cham-cong {{ max-width: 520px; margin: 12px auto 0; background: #fff; border-radius: 26px; overflow: hidden;
                 box-shadow: 0 14px 40px rgba(20, 60, 80, .14); padding: 0 0 16px !important; border: none !important; }}
#the-cham-cong > div:not(#dau-chat) {{ padding-left: 18px; padding-right: 18px; }}
#nut-vao {{ background: #22b573 !important; color: #fff !important; }}
#nut-ra {{ background: #f06b5b !important; color: #fff !important; }}

/* Dạy bot: thẻ riêng, cùng bề rộng với khung chat */
#day-bot {{ max-width: 520px; margin: 14px auto 0; border-radius: 18px !important; background: #fff !important; }}
"""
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
DAU_CHAT = """
<div id="dau-chat">
  <img src="/gradio_api/file={bot}" alt="bot">
  <div>
    <div class="ten">TRỢ LÝ NỘI BỘ</div>
    <div class="trang-thai"><span class="cham"></span>Online · trả lời ngay</div>
  </div>
</div>
""".format(bot=ASSETS / "bot.svg")
DAU_CHAM_CONG = """
<div id="dau-chat">
  <img src="/gradio_api/file={bot}" alt="bot">
  <div>
    <div class="ten">CHẤM CÔNG</div>
    <div class="trang-thai">Giờ chuẩn 8:30 – 17:30 · nghỉ trưa 12:00 – 13:00</div>
  </div>
</div>
""".format(bot=ASSETS / "bot.svg")

theme = gr.themes.Soft(primary_hue="cyan", radius_size="lg",
                       font=["Segoe UI", "Roboto", "Helvetica Neue", "Arial", "sans-serif"])

with gr.Blocks(title="Trợ lý nội bộ", theme=theme, css=CSS, js=EP_GIAO_DIEN_SANG) as demo:
    ctx = gr.State({})  # ngữ cảnh riêng từng phiên (last_intent)
    da_dang_nhap = gr.State(False)  # đăng nhập Quản trị, riêng từng phiên
    nv_phien = gr.State(None)  # nhân viên vừa nhập đúng mã + PIN ở tab Chấm công (để hỏi trong Chat)

    with gr.Tab("💬 Chat"):
        with gr.Column(elem_id="the-chat"):
            gr.HTML(DAU_CHAT)
            chat = gr.Chatbot(
                value=loi_chao(), type="messages", height=440, show_label=False, container=False,
                elem_id="khung-chat", layout="bubble",
                avatar_images=(str(ASSETS / "user.svg"), str(ASSETS / "bot.svg")),
            )
            with gr.Row(elem_id="thanh-nhap"):
                o_nhap = gr.Textbox(placeholder="Nhập câu hỏi…", show_label=False, container=False, scale=8,
                                    autofocus=True, elem_id="o-nhap")
                nut_gui = gr.Button("➤", scale=0, elem_id="nut-gui")
            with gr.Column(elem_id="goi-y"):
                gr.Examples(VI_DU, inputs=o_nhap, label="Gợi ý câu hỏi")
            with gr.Row(elem_id="chan-chat"):
                o_model = gr.Markdown(thong_tin_model())
                nut_xoa = gr.Button("🗑 Xóa hội thoại", size="sm", scale=0, elem_id="nut-xoa")

        with gr.Accordion("🧑‍🏫 Dạy bot: bot trả lời sai hoặc chưa hiểu?", open=False, elem_id="day-bot") as mo_day:
            gr.Markdown(
                "Chọn đúng chủ đề cho câu hỏi. Có thể nhập câu trả lời bot nên dùng cho đúng câu hỏi này. "
                "Quản trị viên duyệt trước khi bot học."
            )
            day_cau = gr.Textbox(label="Câu hỏi")
            day_tag = gr.Dropdown(choices=lua_chon_chu_de(), label="Chủ đề đúng", value=None)
            day_tra_loi = gr.Textbox(label="Câu trả lời đúng (không bắt buộc)", lines=2,
                                     placeholder="Ví dụ: Mật khẩu wifi mới của công ty là 88888888.")
            nut_day = gr.Button("Gửi để duyệt", variant="primary")
            day_kq = gr.Markdown()

    with gr.Tab("🕘 Chấm công"):
        with gr.Column(elem_id="the-cham-cong"):
            gr.HTML(DAU_CHAM_CONG)
            with gr.Row():
                cc_ma = gr.Textbox(label="Mã nhân viên", placeholder="VD: NV001")
                cc_pin = gr.Textbox(label="Mã PIN", type="password", placeholder="4–6 chữ số", max_length=6)
            with gr.Row():
                nut_vao = gr.Button("🟢 Vào ca", elem_id="nut-vao")
                nut_ra = gr.Button("🔴 Tan ca", elem_id="nut-ra")
            nut_ls = gr.Button("📅 Xem bảng công tháng này", variant="secondary")
            cc_kq = gr.Markdown()
            cc_bang = gr.Dataframe(headers=cc.COT_BANG, interactive=False, visible=False, wrap=True)

    with gr.Tab("⚙️ Quản trị"):
        with gr.Row():
            o_mat_khau = gr.Textbox(label="Mật khẩu quản trị", type="password", scale=4)
            nut_dang_nhap = gr.Button("Đăng nhập", scale=1)
        qt_kq = gr.Markdown()
        with gr.Column(visible=False) as khu_qt:
            bang_cho = gr.Dataframe(headers=COT_CHO_DUYET, label="Câu chờ duyệt", interactive=False)
            chon_cau = gr.CheckboxGroup(label="Chọn câu để duyệt hoặc xóa", choices=[])
            with gr.Row():
                nut_lam_moi = gr.Button("Làm mới")
                nut_duyet = gr.Button("Duyệt (thêm vào dữ liệu)", variant="primary")
                nut_bo = gr.Button("Xóa khỏi hàng chờ", variant="stop")
            gr.Markdown("Train lại mất khoảng 1 phút. Trong lúc train, bot vẫn trả lời bằng model cũ.")
            nut_train = gr.Button("Train lại và nạp model mới", variant="primary")
            log_train = gr.Textbox(label="Kết quả train", lines=14, interactive=False)

            with gr.Accordion("✏️ Sửa câu trả lời", open=False):
                gr.Markdown("Chọn chủ đề, chọn câu trả lời, sửa rồi bấm Lưu. Bot dùng câu mới ngay, không cần train lại. "
                            "Có thể dùng `{gio}`, `{thu}`, `{ngay}` để bot tự điền giờ, thứ, ngày hiện tại.")
                sua_tag = gr.Dropdown(label="Chủ đề", choices=_ds_chu_de(), value=None)
                # allow_custom_value: app khởi động lại thì máy chủ quên danh sách đã nạp; không có cờ này Gradio
                # báo lỗi "not in the list of choices" thay vì CHUA_DANG_NHAP. Giá trị lạ bị teach.sua_cau_tra_loi từ chối.
                sua_muc = gr.Dropdown(label="Câu trả lời cần sửa", choices=[], value=None, allow_custom_value=True)
                sua_noi_dung = gr.Textbox(label="Nội dung", lines=4, max_length=teach.MAX_TRA_LOI)
                sua_cu = gr.State("")  # nội dung lúc mở ra sửa
                nut_luu_tl = gr.Button("Lưu câu trả lời", variant="primary")
                sua_kq = gr.Markdown()

            with gr.Accordion("👥 Nhân viên chấm công", open=False):
                gr.Markdown("Thêm mới cần đủ mã, họ tên, PIN. Sửa nhân viên cũ: nhập mã + tên mới; "
                            "để trống PIN nếu giữ PIN cũ. PIN được băm trước khi lưu.")
                bang_nv = gr.Dataframe(headers=cc.COT_NHAN_VIEN, interactive=False, label="Danh sách nhân viên")
                with gr.Row():
                    nv_ma = gr.Textbox(label="Mã NV", placeholder="NV001")
                    nv_ten = gr.Textbox(label="Họ tên")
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
                    nut_xem_bc = gr.Button("Xem bảng công")
                    nut_xuat_bc = gr.Button("Xuất Excel", variant="primary")
                bc_kq = gr.Markdown()
                bc_tong = gr.Dataframe(headers=cc.COT_TONG_HOP, interactive=False, label="Tổng hợp theo nhân viên")
                bc_chi_tiet = gr.Dataframe(headers=cc.COT_BANG, interactive=False, label="Chi tiết theo ngày",
                                           wrap=True)
                bc_file = gr.File(label="File Excel", visible=False)

    # Chat
    vao = [o_nhap, chat, ctx, nv_phien]
    ra = [o_nhap, chat, ctx, day_cau, mo_day]
    o_nhap.submit(tra_loi, vao, ra)
    nut_gui.click(tra_loi, vao, ra)
    nut_xoa.click(xoa, None, [chat, ctx])
    chat.clear(xoa, None, [chat, ctx])  # nút thùng rác có sẵn của Chatbot cũng xóa luôn ngữ cảnh
    nut_day.click(gui_day_bot, [day_cau, day_tag, day_tra_loi], [day_kq, day_tra_loi])

    # Chấm công
    cc_vao = [cc_ma, cc_pin, nv_phien]
    cc_ra = [cc_kq, cc_pin, cc_bang, nv_phien]
    nut_vao.click(cham_vao, cc_vao, cc_ra)
    nut_ra.click(cham_ra, cc_vao, cc_ra)
    nut_ls.click(xem_lich_su, cc_vao, cc_ra)

    # Quản trị
    ds_cho = [bang_cho, chon_cau, qt_kq]
    dang_nhap_ra = [da_dang_nhap, qt_kq, khu_qt, bang_cho, chon_cau]
    mo_sua_ra = [sua_tag, sua_muc, sua_noi_dung, sua_cu, sua_kq]
    for su_kien in (nut_dang_nhap.click, o_mat_khau.submit):
        su_kien(dang_nhap, o_mat_khau, dang_nhap_ra).then(ds_nhan_vien, da_dang_nhap, bang_nv).then(
            mo_sua, None, mo_sua_ra)
    # .input: chỉ chạy khi người dùng chọn, không chạy khi code đặt lại danh sách
    sua_tag.input(chon_chu_de_sua, [da_dang_nhap, sua_tag], [sua_muc, sua_noi_dung, sua_cu, sua_kq])
    sua_muc.input(chon_muc_sua, [da_dang_nhap, sua_tag, sua_muc], [sua_noi_dung, sua_cu, sua_kq])
    nut_luu_tl.click(luu_cau_tra_loi, [da_dang_nhap, sua_tag, sua_muc, sua_cu, sua_noi_dung],
                     [sua_cu, sua_kq])
    nut_luu_nv.click(luu_nv, [da_dang_nhap, nv_ma, nv_ten, nv_pin], [bang_nv, nv_kq, nv_pin])
    nut_xoa_nv.click(xoa_nv, [da_dang_nhap, nv_ma], [bang_nv, nv_kq])
    bc_ra = [bc_tong, bc_chi_tiet, bc_kq, bc_file]
    nut_xem_bc.click(xem_bang_cong, [da_dang_nhap, bc_thang, bc_ma], bc_ra)
    nut_xuat_bc.click(xuat_bang_cong, [da_dang_nhap, bc_thang, bc_ma], bc_ra)
    nut_lam_moi.click(lam_moi, da_dang_nhap, ds_cho)
    nut_duyet.click(duyet_cau, [da_dang_nhap, chon_cau], ds_cho)
    nut_bo.click(xoa_cau, [da_dang_nhap, chon_cau], ds_cho)
    nut_train.click(train_lai, da_dang_nhap, [log_train, o_model, day_tag])


if __name__ == "__main__":
    # 0.0.0.0 để truy cập được từ ngoài container
    # allowed_paths: cho trình duyệt tải ảnh avatar trong assets/ (dùng ở thanh tiêu đề)
    demo.launch(server_name="0.0.0.0", server_port=7860, allowed_paths=[str(ASSETS)])
