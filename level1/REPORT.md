# REPORT – Level 1: Thám tử dự án

> **Bản nháp.** Các prompt dưới đây lấy từ một phiên làm việc thực tế (làm việc với repo `deepface` trong `Level_1/`), không phải từ phiên khảo sát `itsdangerous`. Hãy đọc lại, thay hoặc bổ sung bằng prompt của chính bạn trước khi nộp, vì mentor sẽ hỏi vấn đáp về chúng.

## Đã làm gì

- Dựng `Dockerfile.dev` (python:3.11-slim), `compose.yaml` (service `dev`) và `requirements.txt` cho `itsdangerous`.
- Clone `itsdangerous`, chạy `/init` để sinh `CLAUDE.md`.
- Viết `PROJECT_OVERVIEW.md` (và bản `.docx`) khảo sát kiến trúc, luồng chạy và cách chạy test của `itsdangerous`.
- Phiên làm việc với `deepface`: sửa xung đột thư viện, chạy `verify` / `analyze` / `find`, chạy test, sửa hai test lỗi.

## 5 prompt hiệu quả

| # | Prompt (rút gọn) | Vì sao hiệu quả | Kết quả |
|---|---|---|---|
| 1 | "giải conflict" kèm ảnh chụp lỗi `pip` | Ảnh chụp có đủ thông điệp lỗi, Claude biết ngay gói nào xung đột (numpy 2.5.5, protobuf 7.36.2) và kiểm tra môi trường trước khi sửa. | Khôi phục numpy 1.26.4 và protobuf 4.25.3 cho Anaconda `base`; `pip check` sạch. |
| 2 | "check cho tôi có thể 2 hàm đang lỗi khi chạy `python -m pytest .`" kèm ảnh | Nêu rõ lệnh đã chạy và hai test lỗi, nên Claude đọc đúng test và hàm liên quan. | Tìm ra nguyên nhân: `float()` trên mảng 1×1 không còn hợp lệ ở NumPy 2.5.5; sửa ở `verification.py` và `recognition.py`, hai test đạt. |
| 3 | "tôi cần chạy gì. hướng dẫn tôi chạy qua các bước" | Yêu cầu hướng dẫn theo từng bước, nên Claude chạy thử trước rồi đưa đúng lệnh và kết quả thật. | Có chuỗi lệnh kích hoạt `.venv`, chạy `verify`, `analyze`, `find`. |
| 4 | "tại sao không chạy được vì nó bảo không có name" kèm ảnh | Ảnh cho thấy rõ lỗi `No module named pytest`. | Cài `pytest` vào `.venv`; `test_commons.py`: 10 đạt, 1 bỏ qua. |
| 5 | "bạn xem file rồi kiểm tra xem tôi đã làm đến bước nào rồi" kèm đường dẫn file đề | Đưa file đề làm chuẩn để đối chiếu, nên Claude kiểm tra từng mục bằng bằng chứng trong thư mục. | Bảng tiến độ Level 1: phát hiện `COMMANDS.md` đặt sai chỗ và Docker chưa chạy. |

## 1 prompt thất bại

**Prompt:** `pip install deepface` (gõ thẳng lệnh vào khung chat, không kèm yêu cầu).

**Vì sao thất bại:**
- Đây là lệnh, không phải yêu cầu, nên không nói rõ mục tiêu và môi trường. Claude phải đoán là bạn muốn cài vào đâu.
- Trước đó lệnh này đã được chạy trong Anaconda `base` và gây xung đột; chạy lại chỉ tái tạo lỗi.
- Phát sinh thêm hiểu lầm: `.venv` đã có sẵn `deepface`, nên không cần cài lại.

**Cách viết tốt hơn:** "Cài deepface vào `.venv` của dự án (không dùng Anaconda `base`), rồi kiểm tra bằng `pip check`."

## Đã học được

- Luôn kích hoạt môi trường ảo (hoặc dùng container) trước khi `pip install`, nếu không thư viện cài vào môi trường chung và có thể làm hỏng các gói khác.
- Gửi kèm ảnh chụp lỗi đầy đủ, ghi rõ lệnh đã chạy, giúp Claude tìm nguyên nhân nhanh hơn.
- Lỗi trong test đôi khi đến từ phiên bản thư viện (ở đây là NumPy 2.x), không phải do mình chạy sai.
- Phân biệt đề bài (chạy trong Docker) với cách chạy tạm trên máy: nếu chạy ngoài container thì phải nói rõ.

## Còn thiếu so với đề

- `COMMANDS.md` chưa ở dạng bảng đầy đủ và chưa có bảng Docker.
- `CLAUDE.md` chưa có 3 quy tắc tự viết và bằng chứng Claude tuân thủ.
- Chưa có bản ghi Plan mode, subagent Explore, `/code-review`, cài `anthropics/skills`.
- Chưa chạy được container (Docker Desktop chưa bật khi kiểm tra).
