# Chatbot nội bộ – phân loại intent tiếng Việt

Chatbot trả lời câu hỏi nội bộ công ty (nghỉ phép, lương thưởng, giờ làm, wifi, chấm công, bảo hiểm, đồng phục, phòng họp, làm thêm giờ, liên hệ HR, gửi xe, tuyển dụng) bằng model **tự train**, không gọi API LLM. Bot hỏi lại khi không chắc, nhớ ngữ cảnh câu trước ("còn thứ Bảy thì sao?") và ghi các câu chưa hiểu vào `logs/unknown.csv`.

## Chạy trên máy chỉ có Docker

Chạy từ thư mục `level4/chatbot/`:

```bash
docker compose run --rm train     # train model (~1 phút): ghi models/, reports/
docker compose up app             # mở http://localhost:7860
```

Lần chạy đầu sẽ tự build image (torch bản CPU, gradio), mất vài phút. Dừng app bằng `Ctrl+C` rồi `docker compose down`. Thư mục `models/`, `reports/` và `logs/` nằm trên máy, nên vẫn còn sau khi xóa container.

Thử các câu sau:
- `giờ làm việc thế nào?`, rồi hỏi tiếp `còn thứ Bảy thì sao?` (bot nhớ ngữ cảnh)
- `pass wifi cty la gi` (gõ không dấu, viết tắt)
- `thời tiết hôm nay?` (ngoài phạm vi: bot hỏi lại, câu được ghi vào `logs/unknown.csv`)

### Dạy bot qua giao diện

1. Ở tab **Chat**, khi bot trả lời sai hoặc chưa hiểu, mở mục **Dạy bot**. Câu vừa hỏi đã được điền sẵn. Chọn chủ đề đúng. Có thể nhập thêm **câu trả lời đúng** cho riêng câu hỏi đó. Bấm **Gửi để duyệt**. Câu được ghi vào `logs/pending.json` và chưa ảnh hưởng gì tới bot.
2. Ở tab **Quản trị**, đăng nhập bằng mật khẩu `ADMIN_PASSWORD` (mặc định `admin`; đổi bằng file `.env` cạnh `compose.yaml`, ví dụ `ADMIN_PASSWORD=matkhaucuaban`). Chọn câu rồi bấm **Duyệt** để thêm vào `data/intents.json`, hoặc bấm **Xóa** để bỏ. Câu hỏi được thêm vào `patterns`. Nếu có câu trả lời, cặp hỏi–đáp được lưu vào mục `qa` và **có hiệu lực ngay**: hỏi đúng hoặc gần giống câu đó, bot trả đúng câu trả lời đã dạy. Dạy lại cùng câu hỏi với câu trả lời khác thì câu trả lời cũ được thay.
3. Bấm **Train lại và nạp model mới** (khoảng 1 phút) để bot nhận ra cả những cách hỏi tương tự. Bot dùng model mới ngay, không cần khởi động lại app.

Câu trả lời đã dạy chỉ áp dụng cho đúng câu hỏi đó và các câu gần giống. Câu trả lời chung của chủ đề (`responses`, `followups`) không đổi. Muốn đổi những câu này, hoặc tạo chủ đề mới, thì vẫn sửa `data/intents.json` bằng tay.

## Kết quả

| | |
|---|---|
| Dữ liệu | 14 chủ đề, 258 câu (sau khi bỏ trùng): 206 train, 52 test, 30 câu ngoài phạm vi |
| Model được chọn | `mlp_h256_lr5e-3_d0.2`: MLP PyTorch (H=256, lr 0.005, dropout 0.2) trên TF-IDF n-gram ký tự đã bỏ dấu, chọn theo macro-F1 CV cao nhất (0.877) |
| Accuracy trên tập test | **88.5%**, macro-F1 0.874 (52 câu, mục tiêu ≥ 85%) |
| Baseline tốt nhất | TF-IDF ký tự bỏ dấu + LogisticRegression: macro-F1 CV 0.857, accuracy test 88.5% |
| Ngưỡng hỏi lại | 0.60 (chọn bằng CV trên train và `data/oos.txt`): hỏi lại 8% câu test, 87% câu ngoài phạm vi |

Kết quả train ngày 2026-12-16. Accuracy thấp hơn lần đầu (97.7% với 12 chủ đề, 44 câu test) vì đã thêm 2 chủ đề `gui_xe`, `tuyen_dung` và các câu dạy qua giao diện. Tập test chỉ có 52 câu, nên mỗi câu sai làm giảm khoảng 2%.

Chi tiết (so sánh baseline với MLP, bảng cấu hình, confusion matrix, loss curve, bảng ngưỡng) nằm trong [MODEL_REPORT.md](MODEL_REPORT.md). Quá trình làm và bài học nằm trong [REPORT.md](REPORT.md).

## Lệnh cho người phát triển

```bash
docker compose run --rm dev pytest -q              # chạy test (service dev mount code, không cần build lại)
docker compose run --rm dev python train.py        # train và ghi MODEL_REPORT.md ở thư mục gốc
docker compose run --rm dev python bot.py          # hội thoại thử trên terminal
docker compose --profile dev up notebook           # Jupyter Lab ở http://localhost:8888 (notebooks/train.ipynb)
docker compose build                               # sau khi sửa code: service train/app dùng code trong image
```

Đổi ngưỡng hỏi lại mà không cần train lại: bỏ comment dòng `THRESHOLD` trong `compose.yaml` (service `app`).

## Cấu trúc

| File | Vai trò |
|---|---|
| `data/intents.json` | 12 intent: câu mẫu, câu trả lời, `followups` cho câu hỏi nối tiếp |
| `data/oos.txt` | Câu ngoài phạm vi, chỉ dùng để chọn ngưỡng và đánh giá việc hỏi lại |
| `preprocess.py` | Chuẩn hóa Unicode, bỏ dấu, tách từ (pyvi) |
| `dataset.py` | Đọc và kiểm tra dữ liệu, chia train/test 80/20 có stratify |
| `train_baseline.py` | TF-IDF + LogisticRegression (3 kiểu vectorizer) |
| `train_mlp.py` | MLP 2 lớp PyTorch, vòng lặp train tự viết |
| `evaluate.py` | Metric, CV out-of-fold, chọn ngưỡng, vẽ confusion matrix và loss curve |
| `train.py` | Entrypoint: train mọi ứng viên, chọn model, sinh `MODEL_REPORT.md` |
| `bot.py`, `app.py` | Logic chatbot và giao diện Gradio (tab Chat, tab Quản trị) |
| `teach.py` | Dạy bot: hàng chờ câu mới, duyệt vào `intents.json`, train lại |
| `.claude/` | Skill `/train-eval`, subagent `ml-reviewer` và `test-writer` |
