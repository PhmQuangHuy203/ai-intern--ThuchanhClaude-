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

### Quản trị bot

Đăng nhập tab **Quản trị** bằng mật khẩu `ADMIN_PASSWORD` (mặc định `admin`; đổi bằng file `.env` cạnh `compose.yaml`, ví dụ `ADMIN_PASSWORD=matkhaucuaban`).

Tab **Chat** không còn mục "Dạy bot" để người dùng gửi câu mới. Muốn dạy thêm cách hỏi: thêm câu vào `patterns` (hoặc cặp hỏi–đáp vào `qa`) trong `data/intents.json`, rồi bấm **Train lại và nạp model mới** (khoảng 2–3 phút).

Muốn đổi câu trả lời đang có: tab **Quản trị** → mục **Sửa câu trả lời**, chọn chủ đề, chọn câu trả lời (câu chung, câu theo từ khóa hoặc câu đã dạy), sửa rồi bấm **Lưu câu trả lời**. Bot dùng câu mới **ngay, không cần train lại**. Nếu câu trả lời cũ còn nằm ở mục khác, app sẽ nhắc để sửa nốt. Tạo chủ đề mới, thêm hoặc xóa câu trả lời thì vẫn sửa `data/intents.json` bằng tay.

### Chấm công

1. Ở tab **Quản trị** → mục **Nhân viên chấm công**, thêm nhân viên: mã (ví dụ `NV001`), họ tên, mã PIN 4–6 số. Danh sách lưu ở `data/nhan_vien.json` (không commit lên git, PIN được băm). Sửa tên hoặc đổi PIN: nhập lại mã; để trống PIN nếu giữ PIN cũ.
2. Nhân viên mở tab **Chấm công**, nhập mã + PIN rồi bấm **Vào ca** khi đến, **Tan ca** khi về. Bot báo giờ đã ghi, đi muộn / về sớm bao nhiêu phút (giờ chuẩn 8:30–17:30, nghỉ trưa 12:00–13:00) và số giờ làm trong ngày. Bấm **Xem bảng công tháng này** để xem lại lịch sử của mình. Sai PIN 5 lần thì mã đó bị khóa 5 phút.
3. Quản trị xem bảng công ở mục **Bảng chấm công** (theo tháng, lọc theo mã nếu cần) và bấm **Xuất Excel** để tải file `.xlsx` gồm sheet *Tổng hợp* (ngày công, tổng giờ, số lần đi muộn / về sớm của từng người) và *Chi tiết* (từng ngày). Dữ liệu chấm công gốc nằm ở `logs/cham_cong.csv`.
4. Sau khi nhập đúng mã + PIN ở tab Chấm công, nhân viên có thể hỏi trong tab **Chat**: `hôm nay tôi chấm công chưa?`, `tôi vào ca lúc mấy giờ?`, `mình tan ca chưa`, `tháng này tôi đi muộn mấy lần?`, `em về sớm mấy lần rồi`, `tháng này tôi được bao nhiêu ngày công`, `tháng trước tôi đi muộn mấy lần`. Bot trả lời theo dữ liệu chấm công (không qua model). Phiên chat nhớ mã nhân viên 15 phút; chưa nhập PIN hoặc quá 15 phút thì bot hướng dẫn sang tab Chấm công. Bot không hỏi PIN trong khung chat để PIN không hiện trong lịch sử hội thoại.

### Xin nghỉ

1. Nhân viên mở tab **Xin nghỉ**, nhập mã + PIN, chọn loại đơn:
   - **Nghỉ phép**: từ ngày – đến ngày (để trống "Đến ngày" nếu nghỉ 1 ngày). Chỉ tính thứ Hai – thứ Sáu, mỗi năm 12 ngày phép; đơn đang chờ duyệt cũng được trừ tạm. Báo trước dưới 3 ngày làm việc thì vẫn gửi được nhưng có cảnh báo.
   - **Nghỉ không lương**: như nghỉ phép nhưng không trừ phép năm.
   - **Xin đến muộn**: một ngày và giờ dự kiến đến (sau 8:30, trước 17:30).
2. Ngày nhập dạng `24/12/2026`, giờ dạng `9:30`. Một người không có hai đơn trùng ngày; một đơn nghỉ tối đa 30 ngày; gửi bù được trong 30 ngày đã qua.
3. **Xem đơn của tôi** hiện các đơn và số ngày phép còn lại. Đơn còn chờ duyệt thì tự hủy được bằng mã đơn.
4. Quản trị mở mục **Đơn xin nghỉ** ở tab Quản trị, nhập mã đơn và bấm **Duyệt** hoặc **Từ chối** (từ chối phải ghi lý do), xem lại nội dung rồi bấm **Xác nhận**. Đơn đã xử lý vẫn đổi quyết định được: nhập mã đơn rồi bấm quyết định mới. Đơn lưu ở `logs/xin_nghi.json`.

Có thể nhắn ngay ở tab **Chat**, ví dụ "mai em xin nghỉ phép 2 ngày vì con ốm" hoặc "sáng mai em xin đến muộn 30 phút vì hỏng xe". Bot tách loại đơn, ngày, giờ, lý do rồi điền sẵn vào tab Xin nghỉ; nhân viên kiểm tra, nhập PIN và tự bấm **Gửi đơn**. Thiếu loại nghỉ, ngày, giờ đến hoặc lý do thì bot hỏi lại từng thông tin cho đến khi đủ (nhắn "hủy" để dừng). Không gửi mã PIN trong Chat.

### Phòng họp

1. Mở tab **Phòng họp** để xem giờ còn trống của từng phòng trong ngày (không cần PIN, không hiện tên người đặt).
2. Nhập mã + PIN, ngày, giờ, số người, nội dung rồi bấm **Đặt phòng**. Còn trống thì có phòng ngay, không cần duyệt. Để "Tự chọn phòng" thì app lấy phòng nhỏ nhất đủ chỗ.
3. Quy định: khung 8:00–18:00, mỗi lượt 15 phút – 4 tiếng, đặt trước tối đa 30 ngày (đổi trong `config.py`). Hai lượt cùng phòng không chồng giờ; một người không giữ hai phòng cùng lúc.
4. Nhân viên tự hủy lượt của mình bằng mã đặt; quản trị xem và hủy lượt của bất kỳ ai ở mục **Đặt phòng họp** (phải ghi lý do).
5. Danh sách phòng nằm ở `data/phong_hop.json`; sửa xong thì khởi động lại app để ô chọn phòng cập nhật. Lượt đặt lưu ở `logs/dat_phong.json`. App **không đồng bộ** với lịch Outlook.

Có thể nhắn ở **Chat**: "đặt phòng họp mai 14h đến 15h cho 6 người để họp dự án". Thiếu ngày, giờ, số người hoặc nội dung thì bot hỏi lại từng thông tin, chọn phòng trống rồi điền sẵn tab Phòng họp; nhân viên nhập PIN và tự bấm **Đặt phòng**. Hỏi "chiều mai còn phòng họp nào trống không?" thì bot trả lời theo lịch thật.

### Tổng quan và công việc

1. Tab **Tổng quan** hiện số nhân viên, số phòng ban, công việc đang thực hiện / quá hạn, lượt đi muộn, ngày nghỉ phép / nghỉ không lương, đơn chờ duyệt, biểu đồ đi làm theo ngày trong 7 hoặc 30 ngày qua, tỷ lệ nhân viên theo phòng ban, trạng thái công việc và lịch phòng họp hôm nay. Đây là trang mở đầu của app; chuyển sang các phần khác bằng menu bên trái (trên điện thoại: hàng menu vuốt ngang ở trên cùng). Mở lại tab hoặc bấm **Cập nhật** để lấy số mới. Ai mở app cũng xem được, nên tab chỉ có số tổng, không có tên người hay tên công việc.
2. Phòng ban nhập ở tab **Quản trị** → **Nhân viên chấm công** (nhập lại mã + họ tên + phòng ban, để trống PIN nếu giữ PIN cũ). Gõ khác chữ hoa / thường vẫn tính là một phòng.
3. Công việc giao ở tab **Quản trị** → **Công việc**: tên việc, mã nhân viên, hạn; sau đó đánh dấu **Hoàn thành**, **Hủy việc** hoặc **Mở lại** theo mã việc. Quá hạn là việc chưa xong mà đã qua ngày hạn. Công việc lưu ở `logs/cong_viec.json`.

## Kết quả

| | |
|---|---|
| Dữ liệu | 19 chủ đề, 840 câu (sau khi bỏ trùng): 671 train, 169 test, 56 câu ngoài phạm vi. Chia theo nhóm: câu có dấu và không dấu cùng nội dung luôn cùng một phía |
| Model được chọn | `mlp_cw_h256_lr1e-3_d0.5` (MLP PyTorch trên TF-IDF ghép n-gram ký tự và từ / cặp từ không dấu), chọn theo macro-F1 CV cao nhất (0.941; baseline tốt nhất `baseline_char_word_noaccent` 0.936) |
| Accuracy trên tập test | **95.3%**, macro-F1 0.950 (169 câu, mục tiêu ≥ 85%) |
| Baseline tốt nhất | `baseline_char_word_noaccent`: TF-IDF n-gram ký tự + từ / cặp từ đã bỏ dấu + LogisticRegression, macro-F1 CV 0.936, accuracy test 94.7% |
| Ngưỡng hỏi lại | 0.55 (chọn bằng CV trên train và `data/oos.txt`): hỏi lại 7% câu test, 79% câu ngoài phạm vi theo xác suất; tính thêm quy tắc từ khóa của chủ đề hỏi thăm thì bot hỏi lại (chung hoặc kèm gợi ý chủ đề) 50/56 câu ngoài phạm vi |

**Trò chuyện vui vẻ** (hỏi thăm sức khỏe, tên, tuổi của bot, kể chuyện cười; người dùng nói mệt, buồn, chán, áp lực…) nằm trong mục `qa` của chủ đề `hoi_tham` (70 cặp hỏi–đáp), không nằm trong `patterns`. Thử đưa các câu này vào `patterns` để train thì CV giảm 0.877 → 0.857 và số câu của chủ đề khác bị đoán nhầm thành `hoi_tham` tăng 5 → 12 (cùng cách chia, chỉ đổi `hoi_tham`), vì câu trò chuyện dùng nhiều từ chung chung ("bạn", "tôi", "quá", "làm được"). `qa` được so khớp trước model và không dùng để train, nên model giữ nguyên chất lượng. Đã kiểm tra: không câu mẫu nào của chủ đề khác và không câu nào trong `oos.txt` bị `qa` bắt nhầm. 4 câu trước đây coi là ngoài phạm vi (tuổi, người yêu, chuyện cười, "người hay máy") đã bỏ khỏi `oos.txt` vì nay bot trả lời được.

Kết quả train ngày 2026-12-25 (lần 2). So với lần 1 cùng ngày, thêm 84 câu mẫu cho những ý mới chỉ có một câu mẫu và bị đoán sai khi CV trên train (dress code, VPN, overtime, khiếu nại, thôi việc, giờ mở cửa…), cùng 8 cặp `qa` cho lời khen ("bạn giỏi quá"). **CV 0.941 và accuracy test 95.3% của lần này lạc quan**: câu mới được viết giống các câu từng sai, nên khi chia lại, câu gần nghĩa nằm ở cả hai phía. Số đo khách quan hơn là trên tập test của lần 1 (151 câu, không dùng để viết câu mới), cùng cấu hình, 3 seed: accuracy trung bình 91.2% → 92.7%. Cũng đã thử gộp MLP + LogisticRegression, label smoothing 0.1 và thêm đặc trưng từ có dấu: CV macro-F1 trung bình 0.898–0.906 so với 0.901, nằm trong mức nhiễu nên không đổi model.

**Đã thử và không dùng: chủ đề `ngoai_le`** (2026-12-25). Thêm một intent gồm 72 câu ngoài lề (kiến thức chung, nấu ăn, thể thao, mua sắm…) để model đoán ra thì bot hỏi lại. Trên `oos.txt` tỷ lệ hỏi lại tăng 79% → 91–96%, nhưng con số này ảo vì các câu train được viết khi đã biết đề tài trong `oos.txt`. Thử bằng 30 câu ngoài lề thuộc đề tài hoàn toàn mới (tử vi, thủ tục hành chính, hóa học, thuê nhà…): model hiện tại hỏi lại 22/30; model có `ngoai_le` ở ngưỡng tự chọn (0.10) chỉ 19/30, ở ngưỡng 0.55 được 25/30 nhưng tỷ lệ câu hợp lệ trả lời đúng (CV trên train) giảm 89% → 84%. Chủ đề này chỉ học thuộc đề tài đã viết chứ không nhận ra câu ngoài lề nói chung, nên đã bỏ.

Lần 1 ngày 2026-12-25 có hai thay đổi so với lần train 2026-12-19: (1) thêm kiểu vectorizer `char_word_noaccent` (ghép n-gram ký tự với từ / cặp từ, đều bỏ dấu) cho baseline và một cấu hình MLP; đo bằng CV trên train với 3 seed, cùng kiến trúc MLP, macro-F1 trung bình 0.881 → 0.900, vì từ / cặp từ nguyên vẹn giúp tách các chủ đề chung nhiều cụm ký tự ("công ty", "ở đâu", "lương"); (2) thêm 74 câu mẫu: 48 câu cho `luong_thuong`, `tuyen_dung`, `tam_biet` và 26 câu người dùng thật đã hỏi mà bot chưa hiểu (lấy từ `logs/unknown.csv`: xin hỗ trợ, chê bot, hỏi địa chỉ, "ok"), cùng 5 cặp `qa` cho câu "bạn đang làm gì" / "bạn rảnh không". Thêm câu làm tập test bị chia lại (137 → 151 câu) nên không so thẳng accuracy test với lần trước; trên cùng tập test mới, cấu hình cũ `mlp_h256_lr1e-3_d0.5` đạt 87.4%, cấu hình mới 91.4%.

Lần train ngày 2026-12-19 là sau khi thêm chủ đề `gioi_thieu` (giới thiệu công ty KIOSK AI; 52 câu mẫu, trong đó 22 câu hỏi về lịch sử thành lập, thành tựu, dự án). Câu hỏi giới thiệu chung nhận đoạn giới thiệu; câu có từ khóa như "thành lập", "lịch sử", "thành tựu", "dự án", "từ bao giờ" nhận câu trả lời về lịch sử và thành tựu qua `followups` (không tách intent riêng vì hai loại câu quá giống nhau). Thêm chủ đề làm thay đổi cách chia nhóm của CV, nên CV macro-F1 dao động 0.889 → 0.883, accuracy test 88.9% → 92.0%; các con số này nằm trong khoảng nhiễu của tập nhỏ. Lần train trước đó (cùng ngày), sau khi bổ sung khoảng 15 câu mẫu cho mỗi chủ đề (gồm các câu bot từng hiểu sai trong `logs/unknown.csv`), thêm chủ đề `ho_tro_it` (máy in, máy tính, email, VPN → cổng IT Helpdesk) và `phan_nan` (người dùng chê bot trả lời sai → xin lỗi, gợi ý hỏi lại hoặc liên hệ Nhân sự), và thêm 30 câu ngoài phạm vi. So với lần train trước (16 chủ đề, 309 câu): CV macro-F1 0.846 → 0.889, câu hợp lệ bị hỏi lại 24% → 18%. Lần train ngày 2026-12-18 trước đó là sau khi thêm chủ đề `dia_chi` (địa chỉ công ty), câu mẫu về nghỉ không lương, xin đến muộn, đi muộn và đổi sang chia train/test, CV theo nhóm câu. Trước đó cặp câu "Tạm biệt" / "tam biet" có thể nằm ở hai phía nên CV lạc quan; CV giờ thấp hơn (0.853 → 0.829) nhưng sát thực tế hơn. Tập test chỉ có 63 câu, mỗi câu sai làm accuracy giảm khoảng 1.6%, nên model được chọn theo CV trên train chứ không theo test. Chủ đề `hoi_tham` trả lời giờ và ngày thật (giờ Việt Nam). Bot không có dữ liệu thời tiết nên chỉ gợi ý xem ứng dụng thời tiết. Chủ đề này chỉ trả lời khi câu có từ khóa (`"chi_theo_tu_khoa": true`); không có thì bot hỏi lại.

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
| `dataset.py` | Đọc và kiểm tra dữ liệu, chia train/test 80/20 có stratify theo nhóm câu (bản có dấu / không dấu luôn cùng phía) |
| `train_baseline.py` | TF-IDF + LogisticRegression (3 kiểu vectorizer) |
| `train_mlp.py` | MLP 2 lớp PyTorch, vòng lặp train tự viết |
| `evaluate.py` | Metric, CV out-of-fold, chọn ngưỡng, vẽ confusion matrix và loss curve |
| `train.py` | Entrypoint: train mọi ứng viên, chọn model, sinh `MODEL_REPORT.md` |
| `bot.py`, `app.py` | Logic chatbot và giao diện Gradio (tab Chat, tab Quản trị) |
| `teach.py` | Tab Quản trị: sửa câu trả lời trong `intents.json`, train lại |
| `cham_cong.py` | Chấm công: nhân viên (mã + PIN), vào ca / tan ca, bảng công, xuất Excel |
| `xin_nghi.py` | Xin nghỉ: đơn nghỉ phép / nghỉ không lương / xin đến muộn, phép năm, duyệt / từ chối |
| `trich_don.py` | Tách loại đơn, ngày, giờ, lý do từ câu chat để điền sẵn đơn xin nghỉ |
| `phong_hop.py`, `trich_phong.py` | Mượn phòng họp: lịch phòng, đặt / hủy, chống trùng giờ; tách thông tin đặt phòng từ câu chat |
| `tong_quan.py` | Tab Tổng quan: tính số liệu và vẽ biểu đồ HTML |
| `cong_viec.py` | Công việc: giao việc, hạn, đổi trạng thái |
| `.claude/` | Skill `/train-eval`, subagent `ml-reviewer` và `test-writer` |
