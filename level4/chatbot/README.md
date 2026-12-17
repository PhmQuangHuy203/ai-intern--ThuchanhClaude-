# Chatbot nội bộ – phân loại intent tiếng Việt

Chatbot trả lời câu hỏi nội bộ công ty (nghỉ phép, lương thưởng, giờ làm, wifi, chấm công, bảo hiểm, đồng phục, phòng họp, làm thêm giờ, liên hệ HR, gửi xe, tuyển dụng; thêm câu hỏi thăm về thời tiết, ngày giờ, sức khỏe) bằng model **tự train**, không gọi API LLM. Bot hỏi lại khi không chắc, nhớ ngữ cảnh câu trước ("còn thứ Bảy thì sao?") và ghi các câu chưa hiểu vào `logs/unknown.csv`.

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
- `mấy giờ rồi?`, `bạn khỏe không?` (chủ đề hỏi thăm)
- `giá vàng hôm nay?` (ngoài phạm vi: bot hỏi lại, câu được ghi vào `logs/unknown.csv`)

### Dạy bot qua giao diện

1. Ở tab **Chat**, khi bot trả lời sai hoặc chưa hiểu, mở mục **Dạy bot**. Câu vừa hỏi đã được điền sẵn. Chọn chủ đề đúng. Có thể nhập thêm **câu trả lời đúng** cho riêng câu hỏi đó. Bấm **Gửi để duyệt**. Câu được ghi vào `logs/pending.json` và chưa ảnh hưởng gì tới bot.
2. Ở tab **Quản trị**, đăng nhập bằng mật khẩu `ADMIN_PASSWORD` (mặc định `admin`; đổi bằng file `.env` cạnh `compose.yaml`, ví dụ `ADMIN_PASSWORD=matkhaucuaban`). Chọn câu rồi bấm **Duyệt** để thêm vào `data/intents.json`, hoặc bấm **Xóa** để bỏ. Câu hỏi được thêm vào `patterns`. Nếu có câu trả lời, cặp hỏi–đáp được lưu vào mục `qa` và **có hiệu lực ngay**: hỏi đúng hoặc gần giống câu đó, bot trả đúng câu trả lời đã dạy. Dạy lại cùng câu hỏi với câu trả lời khác thì câu trả lời cũ được thay.
3. Bấm **Train lại và nạp model mới** (khoảng 1 phút) để bot nhận ra cả những cách hỏi tương tự. Bot dùng model mới ngay, không cần khởi động lại app.

Câu trả lời đã dạy chỉ áp dụng cho đúng câu hỏi đó và các câu gần giống. Câu trả lời chung của chủ đề (`responses`, `followups`) không đổi.

Muốn đổi câu trả lời đang có: tab **Quản trị** → mục **Sửa câu trả lời**, chọn chủ đề, chọn câu trả lời (câu chung, câu theo từ khóa hoặc câu đã dạy), sửa rồi bấm **Lưu câu trả lời**. Bot dùng câu mới **ngay, không cần train lại**. Nếu câu trả lời cũ còn nằm ở mục khác, app sẽ nhắc để sửa nốt. Tạo chủ đề mới, thêm hoặc xóa câu trả lời thì vẫn sửa `data/intents.json` bằng tay.

### Chấm công

1. Ở tab **Quản trị** → mục **Nhân viên chấm công**, thêm nhân viên: mã (ví dụ `NV001`), họ tên, mã PIN 4–6 số. Danh sách lưu ở `data/nhan_vien.json` (không commit lên git, PIN được băm). Sửa tên hoặc đổi PIN: nhập lại mã; để trống PIN nếu giữ PIN cũ.
2. Nhân viên mở tab **Chấm công**, nhập mã + PIN rồi bấm **Vào ca** khi đến, **Tan ca** khi về. Bot báo giờ đã ghi, đi muộn / về sớm bao nhiêu phút (giờ chuẩn 8:30–17:30, nghỉ trưa 12:00–13:00) và số giờ làm trong ngày. Bấm **Xem bảng công tháng này** để xem lại lịch sử của mình. Sai PIN 5 lần thì mã đó bị khóa 5 phút.
3. Quản trị xem bảng công ở mục **Bảng chấm công** (theo tháng, lọc theo mã nếu cần) và bấm **Xuất Excel** để tải file `.xlsx` gồm sheet *Tổng hợp* (ngày công, tổng giờ, số lần đi muộn / về sớm của từng người) và *Chi tiết* (từng ngày). Dữ liệu chấm công gốc nằm ở `logs/cham_cong.csv`.
4. Sau khi nhập đúng mã + PIN ở tab Chấm công, nhân viên có thể hỏi trong tab **Chat**: `hôm nay tôi chấm công chưa?`, `tôi vào ca lúc mấy giờ?`, `mình tan ca chưa`, `tháng này tôi đi muộn mấy lần?`, `em về sớm mấy lần rồi`, `tháng này tôi được bao nhiêu ngày công`, `tháng trước tôi đi muộn mấy lần`. Bot trả lời theo dữ liệu chấm công (không qua model). Phiên chat nhớ mã nhân viên 15 phút; chưa nhập PIN hoặc quá 15 phút thì bot hướng dẫn sang tab Chấm công. Bot không hỏi PIN trong khung chat để PIN không hiện trong lịch sử hội thoại.

## Kết quả

| | |
|---|---|
| Dữ liệu | 15 chủ đề, 276 câu (sau khi bỏ trùng): 220 train, 56 test, 30 câu ngoài phạm vi |
| Model được chọn | `baseline_char_noaccent`: TF-IDF n-gram ký tự đã bỏ dấu + LogisticRegression, chọn theo macro-F1 CV cao nhất (0.847; MLP tốt nhất 0.845) |
| Accuracy trên tập test | **91.1%**, macro-F1 0.912 (56 câu, mục tiêu ≥ 85%) |
| MLP tốt nhất | `mlp_h256_lr1e-3_d0.5`: macro-F1 CV 0.845, accuracy test 91.1% |
| Ngưỡng hỏi lại | 0.35 (chọn bằng CV trên train và `data/oos.txt`): hỏi lại 18% câu test, 77% câu ngoài phạm vi theo xác suất; tính thêm quy tắc từ khóa của chủ đề hỏi thăm thì bot hỏi lại 28/30 câu ngoài phạm vi |

Kết quả train ngày 2026-12-16, sau khi thêm chủ đề `hoi_tham` (hỏi thăm thời tiết, ngày giờ, sức khỏe). Tập test chỉ có 56 câu, mỗi câu sai làm accuracy giảm khoảng 1.8%, nên model được chọn theo CV trên train chứ không theo test. Chủ đề `hoi_tham` trả lời giờ và ngày thật (giờ Việt Nam). Bot không có dữ liệu thời tiết nên chỉ gợi ý xem ứng dụng thời tiết. Chủ đề này chỉ trả lời khi câu có từ khóa (`"chi_theo_tu_khoa": true`); không có thì bot hỏi lại.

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
| `teach.py` | Dạy bot: hàng chờ câu mới, duyệt vào `intents.json`, sửa câu trả lời, train lại |
| `cham_cong.py` | Chấm công: nhân viên (mã + PIN), vào ca / tan ca, bảng công, xuất Excel |
| `.claude/` | Skill `/train-eval`, subagent `ml-reviewer` và `test-writer` |
