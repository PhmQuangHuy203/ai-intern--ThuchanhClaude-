"""Giao diện chat Gradio cho IntentBot, cổng 7860.

Mỗi tab trình duyệt có một `gr.State` riêng (dict ngữ cảnh), nên câu nối tiếp như
"còn thứ Bảy thì sao?" chỉ dựa vào câu trước của chính người đó.

- Tab "Chat": hỏi đáp; mục "Dạy bot" để người dùng gửi câu kèm chủ đề đúng (và câu trả lời nếu muốn)
  vào hàng chờ duyệt.
- Tab "Quản trị" (mật khẩu ADMIN_PASSWORD): duyệt / xóa câu trong hàng chờ (duyệt xong bot nạp lại dữ liệu
  ngay), train lại và nạp model mới.

Chạy: docker compose up app  ->  http://localhost:7860
"""
from __future__ import annotations

import hmac

import gradio as gr

import config
import teach
from bot import CLARIFY, IntentBot

BOT = IntentBot.from_models()

VI_DU = [
    "Mỗi năm được nghỉ phép bao nhiêu ngày?",
    "giờ làm việc thế nào?",
    "còn thứ Bảy thì sao?",
    "pass wifi cty la gi",
    "Làm thêm ngày lễ tính lương sao?",
    "Thời tiết hôm nay thế nào?",
]
COT_CHO_DUYET = ["id", "thoi_gian", "cau", "tag", "tra_loi"]


def thong_tin_model() -> str:
    return f"<small>Model: `{BOT.model_name}` · ngưỡng hỏi lại: {BOT.threshold:.2f}</small>"


def lua_chon_chu_de() -> list[tuple[str, str]]:
    """(nhãn hiển thị, tag) cho dropdown: tag kèm một câu mẫu để người dùng dễ hiểu."""
    return [(f"{tag} – {it['patterns'][0]}", tag) for tag, it in BOT.intents.items() if it["patterns"]]


# ---- Tab Chat ----

def tra_loi(tin_nhan: str, lich_su: list[dict], ctx: dict):
    """Nhận câu hỏi, thêm cặp (người dùng, bot) vào lịch sử, xóa ô nhập.

    Điền câu vừa hỏi sẵn vào mục "Dạy bot"; nếu bot chưa hiểu thì mở mục đó ra.
    """
    tin_nhan = (tin_nhan or "").strip()
    if not tin_nhan:
        return "", lich_su, ctx, gr.update(), gr.update()
    cau_tra_loi = BOT.reply(tin_nhan, ctx)
    lich_su = lich_su + [
        {"role": "user", "content": tin_nhan},
        {"role": "assistant", "content": cau_tra_loi},
    ]
    mo = gr.update(open=True) if cau_tra_loi == CLARIFY else gr.update()
    return "", lich_su, ctx, tin_nhan, mo


def xoa():
    return [], {}


def gui_day_bot(cau: str, tag: str | None, tra_loi: str):
    ok, thong_bao = teach.them_cho_duyet(cau, tag or "", tra_loi=tra_loi)
    # Gửi được thì xóa ô câu trả lời để lần dạy sau không gửi nhầm câu trả lời cũ
    return thong_bao, ("" if ok else gr.update())


# ---- Tab Quản trị ----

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
        return [], gr.update(choices=[], value=[]), "Chưa đăng nhập."
    return *_bang_cho_duyet(), ""


def duyet_cau(da_dang_nhap: bool, ids: list[int]):
    """Ghi câu đã duyệt vào intents.json rồi nạp lại bot: cặp hỏi–đáp có hiệu lực ngay, chưa cần train."""
    global BOT
    if not da_dang_nhap:
        return [], gr.update(choices=[], value=[]), "Chưa đăng nhập."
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
        return [], gr.update(choices=[], value=[]), "Chưa đăng nhập."
    if not ids:
        return *_bang_cho_duyet(), "Chưa chọn câu nào."
    n = teach.xoa(ids)
    return *_bang_cho_duyet(), f"Đã xóa {n} câu khỏi hàng chờ."


def train_lai(da_dang_nhap: bool):
    """Train lại bằng train.py rồi nạp model mới cho mọi phiên chat."""
    global BOT
    if not da_dang_nhap:
        return "Chưa đăng nhập.", gr.update(), gr.update()
    ok, log = teach.train_lai()
    if not ok:
        return f"Train thất bại, bot vẫn dùng model cũ.\n\n{log}", gr.update(), gr.update()
    BOT = IntentBot.from_models()
    return log, thong_tin_model(), gr.update(choices=lua_chon_chu_de())


with gr.Blocks(title="Chatbot nội bộ") as demo:
    gr.Markdown(
        "## 🤖 Chatbot nội bộ\n"
        "Hỏi về nghỉ phép, lương thưởng, giờ làm, wifi, chấm công, bảo hiểm, đồng phục, phòng họp, "
        "làm thêm giờ, liên hệ phòng Nhân sự. Gõ không dấu cũng được."
    )
    o_model = gr.Markdown(thong_tin_model())
    ctx = gr.State({})  # ngữ cảnh riêng từng phiên (last_intent)
    da_dang_nhap = gr.State(False)  # đăng nhập Quản trị, riêng từng phiên

    with gr.Tab("Chat"):
        chat = gr.Chatbot(type="messages", height=430, label="Hội thoại")
        with gr.Row():
            o_nhap = gr.Textbox(placeholder="Nhập câu hỏi rồi nhấn Enter…", show_label=False, scale=5,
                                autofocus=True)
            nut_gui = gr.Button("Gửi", variant="primary", scale=1)
        gr.Examples(VI_DU, inputs=o_nhap, label="Câu hỏi mẫu")
        nut_xoa = gr.Button("Xóa hội thoại")

        with gr.Accordion("🧑‍🏫 Dạy bot: bot trả lời sai hoặc chưa hiểu?", open=False) as mo_day:
            gr.Markdown(
                "Chọn đúng chủ đề cho câu hỏi. Có thể nhập câu trả lời bot nên dùng cho đúng câu hỏi này. "
                "Quản trị viên duyệt trước khi bot học."
            )
            day_cau = gr.Textbox(label="Câu hỏi")
            day_tag = gr.Dropdown(choices=lua_chon_chu_de(), label="Chủ đề đúng", value=None)
            day_tra_loi = gr.Textbox(label="Câu trả lời đúng (không bắt buộc)", lines=2,
                                     placeholder="Ví dụ: Mật khẩu wifi mới của công ty là 88888888.")
            nut_day = gr.Button("Gửi để duyệt")
            day_kq = gr.Markdown()

    with gr.Tab("Quản trị"):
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

    # Chat
    vao = [o_nhap, chat, ctx]
    ra = [o_nhap, chat, ctx, day_cau, mo_day]
    o_nhap.submit(tra_loi, vao, ra)
    nut_gui.click(tra_loi, vao, ra)
    nut_xoa.click(xoa, None, [chat, ctx])
    nut_day.click(gui_day_bot, [day_cau, day_tag, day_tra_loi], [day_kq, day_tra_loi])

    # Quản trị
    ds_cho = [bang_cho, chon_cau, qt_kq]
    nut_dang_nhap.click(dang_nhap, o_mat_khau, [da_dang_nhap, qt_kq, khu_qt, bang_cho, chon_cau])
    o_mat_khau.submit(dang_nhap, o_mat_khau, [da_dang_nhap, qt_kq, khu_qt, bang_cho, chon_cau])
    nut_lam_moi.click(lam_moi, da_dang_nhap, ds_cho)
    nut_duyet.click(duyet_cau, [da_dang_nhap, chon_cau], ds_cho)
    nut_bo.click(xoa_cau, [da_dang_nhap, chon_cau], ds_cho)
    nut_train.click(train_lai, da_dang_nhap, [log_train, o_model, day_tag])


if __name__ == "__main__":
    # 0.0.0.0 để truy cập được từ ngoài container
    demo.launch(server_name="0.0.0.0", server_port=7860)
