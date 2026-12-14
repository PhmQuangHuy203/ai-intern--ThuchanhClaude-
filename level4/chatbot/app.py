"""Giao diện chat Gradio cho IntentBot, cổng 7860.

Mỗi tab trình duyệt có một `gr.State` riêng (dict ngữ cảnh), nên câu nối tiếp như
"còn thứ Bảy thì sao?" chỉ dựa vào câu trước của chính người đó.

Chạy: docker compose up app  ->  http://localhost:7860
"""
from __future__ import annotations

import gradio as gr

from bot import IntentBot

BOT = IntentBot.from_models()

VI_DU = [
    "Mỗi năm được nghỉ phép bao nhiêu ngày?",
    "giờ làm việc thế nào?",
    "còn thứ Bảy thì sao?",
    "pass wifi cty la gi",
    "Làm thêm ngày lễ tính lương sao?",
    "Thời tiết hôm nay thế nào?",
]


def tra_loi(tin_nhan: str, lich_su: list[dict], ctx: dict):
    """Nhận câu hỏi, thêm cặp (người dùng, bot) vào lịch sử, xóa ô nhập."""
    tin_nhan = (tin_nhan or "").strip()
    if not tin_nhan:
        return "", lich_su, ctx
    cau_tra_loi = BOT.reply(tin_nhan, ctx)
    lich_su = lich_su + [
        {"role": "user", "content": tin_nhan},
        {"role": "assistant", "content": cau_tra_loi},
    ]
    return "", lich_su, ctx


def xoa():
    return [], {}


with gr.Blocks(title="Chatbot nội bộ") as demo:
    gr.Markdown(
        "## 🤖 Chatbot nội bộ\n"
        "Hỏi về nghỉ phép, lương thưởng, giờ làm, wifi, chấm công, bảo hiểm, đồng phục, phòng họp, "
        "làm thêm giờ, liên hệ phòng Nhân sự. Gõ không dấu cũng được.\n\n"
        f"<small>Model: `{BOT.model_name}` · ngưỡng hỏi lại: {BOT.threshold:.2f}</small>"
    )
    ctx = gr.State({})  # ngữ cảnh riêng từng phiên (last_intent)
    chat = gr.Chatbot(type="messages", height=430, label="Hội thoại")
    with gr.Row():
        o_nhap = gr.Textbox(placeholder="Nhập câu hỏi rồi nhấn Enter…", show_label=False, scale=5,
                            autofocus=True)
        nut_gui = gr.Button("Gửi", variant="primary", scale=1)
    gr.Examples(VI_DU, inputs=o_nhap, label="Câu hỏi mẫu")
    nut_xoa = gr.Button("Xóa hội thoại")

    o_nhap.submit(tra_loi, [o_nhap, chat, ctx], [o_nhap, chat, ctx])
    nut_gui.click(tra_loi, [o_nhap, chat, ctx], [o_nhap, chat, ctx])
    nut_xoa.click(xoa, None, [chat, ctx])


if __name__ == "__main__":
    # 0.0.0.0 để truy cập được từ ngoài container
    demo.launch(server_name="0.0.0.0", server_port=7860)
