# REPORT – Level 3: Chatbot nội bộ

Quá trình làm, quyết định kỹ thuật, prompt dùng với Claude Code và bài học. Số liệu model nằm trong [MODEL_REPORT.md](MODEL_REPORT.md).

## 1. Kết quả theo tiêu chí của đề

| Tiêu chí | Kết quả |
|---|---|
| Giao diện chat, trả lời đúng ≥ 8/10 câu | Gradio ở cổng 7860. Accuracy test 97.7% (43/44); 7/7 câu thử trong `bot.py` được xử lý đúng (kể cả không dấu, viết tắt, câu nối tiếp) |
| Accuracy ≥ 85%, có confusion matrix | 97.7%, `reports/confusion_*.png` |
| Câu ngoài phạm vi thì hỏi lại | Ngưỡng 0.65: 83% câu trong `oos.txt` được hỏi lại, 7% câu hợp lệ của test bị hỏi lại; câu hỏi lại ghi vào `logs/unknown.csv` |
| So sánh 2 model, bảng cấu hình, loss curve | `MODEL_REPORT.md`: 3 baseline + 4 cấu hình MLP, 4 loss curve |
| Skill `/train-eval`, subagent `ml-reviewer` | `.claude/skills/train-eval/SKILL.md`, `.claude/agents/ml-reviewer.md` (và `test-writer.md` lấy từ Level 2) |
| `docker compose run --rm train` rồi `up app` | Đã chạy thử: `unknown.csv` vẫn còn sau `docker compose down` |

## 2. Các quyết định kỹ thuật

**Không đánh giá trên tập train.** Model đã thấy những câu đó, nên điểm luôn cao giả (MLP có train loss ≈ 0.008, gần như thuộc lòng). Tập test 20% được tách ngay từ đầu, câu trùng được bỏ **trước** khi chia, để cùng một câu không nằm ở cả hai tập.

**Không chọn gì dựa trên tập test.** Kiểu vectorizer, cấu hình MLP và ngưỡng hỏi lại đều chọn bằng cross-validation 5-fold trên train. Lý do: tập test chỉ có 44 câu, nếu dùng nó để chọn thì con số báo cáo không còn khách quan. Thực tế thứ hạng theo CV khác thứ hạng theo test: theo test, `baseline_char_noaccent` và MLP ngang nhau.

**Vectorizer `char_noaccent` là thay đổi đáng giá nhất.** Ở Ngày 7, `char` (n-gram ký tự) chỉ đạt 84.1% và MLP trên `char` cũng dừng ở 84.1% với cả 4 cấu hình. Điều đó cho thấy giới hạn nằm ở đặc trưng chứ không ở model. Vì khoảng 20% câu mẫu gõ không dấu, "giờ làm" và "gio lam" lại sinh ra n-gram khác nhau. Bỏ dấu trước khi cắt n-gram làm CV macro-F1 tăng từ 0.80 lên 0.86 và accuracy test tăng từ 84.1% lên 97.7%. Đánh đổi: mất phân biệt các từ chỉ khác dấu (ví dụ "bảo" và "bao"); trong 12 intent này chưa thấy ảnh hưởng.

**MLP hơn baseline rất ít.** CV macro-F1 là 0.859 so với 0.857, và trên test hai model bằng nhau. Với 172 câu train, LogisticRegression đã đủ tốt; MLP được chọn vì CV cao hơn đúng theo quy tắc, nhưng nếu cần image nhẹ (không có torch) thì dùng baseline cũng không thiệt.

**Chọn ngưỡng.** Xác suất out-of-fold trên train (model chưa thấy câu đó) cho phép chọn ngưỡng mà không đụng tới test. Bảng điểm gần như phẳng trong khoảng 0.65–0.85. Nếu lấy điểm cao nhất tuyệt đối (0.80) thì bot hỏi lại 27% câu hợp lệ, quá phiền. Vì vậy quy tắc là lấy ngưỡng **nhỏ nhất** có điểm cách điểm cao nhất ≤ 0.02, ra 0.65. Hạn chế: `oos.txt` vừa dùng để chọn vừa dùng để báo cáo, nên con số 83% hơi lạc quan.

**Ngữ cảnh hội thoại.** Bot lưu `last_intent` trong `ctx` của từng phiên (`gr.State` trong Gradio), không lưu trong biến toàn cục, nên hai người dùng cùng lúc không lẫn ngữ cảnh. Câu có dấu hiệu nối tiếp ("còn", "thì sao") hoặc ngắn (≤ 4 từ) sẽ được so với `followups` của intent trước, trước khi xét ngưỡng.

## 3. Docker: kích thước image trước và sau multi-stage

| Image | Nội dung | Kích thước |
|---|---|---:|
| single-stage (để so sánh) | cài mọi thứ trong một stage, kể cả pytest và jupyter | KICH_THUOC_SINGLE |
| `intent-chatbot` (runtime, multi-stage) | venv copy từ stage builder, không có pytest/jupyter | KICH_THUOC_RUNTIME |
| `intent-chatbot-dev` | runtime + `requirements-dev.txt` | KICH_THUOC_DEV |

Phần lớn kích thước đến từ torch và gradio. Lấy torch từ index CPU (`download.pytorch.org/whl/cpu`) thay vì PyPI là yếu tố quan trọng nhất, vì bản PyPI kéo theo thư viện CUDA nặng vài GB. Multi-stage giúp thêm ở chỗ image chạy không chứa pip cache, công cụ build và thư viện dev.

## 4. Prompt dùng với Claude Code

**Hiệu quả:**
- Viết rõ quy tắc trong `CLAUDE.md` ("Không chọn ngưỡng hay cấu hình dựa trên tập test"). Nhờ quy tắc này, Claude tự dùng CV trên train để chọn vectorizer, cấu hình MLP và ngưỡng, thay vì chọn theo điểm test.
- Chia việc theo ngày và ghi tiến độ vào `CLAUDE.md`. Một prompt ngắn như "bắt đầu làm ngày 7" là đủ, vì kế hoạch và các file cần tạo đã có sẵn.
- Yêu cầu chạy mọi thứ trong Docker giúp phát hiện sớm lỗi môi trường (ví dụ service `app` chạy code cũ trong image).

**Chưa hiệu quả / phải sửa:**
- Prompt rất rộng ("hoàn thành nốt các bước còn thiếu") khiến Claude phải tự quyết nhiều thứ (quy tắc chọn ngưỡng, ghim gradio < 6, số cấu hình MLP). Những quyết định này cần được người làm bài đọc lại và hiểu để trả lời vấn đáp.
- Lần đầu chạy `app`, container báo không có `app.py`, vì image được build trước khi file đó tồn tại. Bài học: service không mount code thì phải `docker compose build` sau mỗi lần sửa.
- Test của `bot.py` lúc đầu fail vì model giả chỉ có 2 lớp: với p = 0.3, lớp còn lại có 0.7 nên thành lớp cao nhất. Đây là lỗi của test, không phải của bot. Cần đọc kỹ lỗi trước khi sửa code.

## 5. Bài học

- Với dữ liệu nhỏ, cải thiện đặc trưng (bỏ dấu) quan trọng hơn đổi sang model phức tạp.
- Đọc loss curve: train loss về gần 0 còn validation loss dừng ở khoảng 0.36–0.44, tức là model nhớ dữ liệu train nhiều hơn mức tổng quát hóa được. Learning rate 5e-3 cho validation loss thấp hơn 1e-3 (0.36–0.37 so với 0.41–0.44 sau 120 epoch); kích thước lớp ẩn ảnh hưởng ít hơn.
- Softmax + cross-entropy: `CrossEntropyLoss` của PyTorch nhận logit và tự áp softmax bên trong, nên lớp cuối của MLP không có softmax. Khi dự đoán mới áp `torch.softmax` để có xác suất so với ngưỡng.
- Ngưỡng là đánh đổi giữa "hỏi lại câu hợp lệ" và "trả lời bừa câu ngoài phạm vi", không có giá trị đúng tuyệt đối.

## 6. Bằng chứng subagent và skill (người làm bài bổ sung)

Hai mục dưới đây cần chạy trong một phiên Claude Code mở tại `level4/chatbot/`, để Claude Code nạp `.claude/agents/` và `.claude/skills/` của dự án.

### 6.1 Subagent `ml-reviewer`

Prompt gợi ý: "Dùng subagent ml-reviewer rà soát pipeline train và đánh giá."

Chạy ngày 2026-12-14. Subagent chỉ đọc code, không chạy lệnh.

**Kết luận của subagent:** không có rủi ro mức cao. Vectorizer chỉ fit trên train, `oos.txt` không vào bước fit, model/cấu hình/ngưỡng không chọn theo test, có stratify (chia tập, CV, validation của loss curve) và mọi bước ngẫu nhiên đều có seed.

| # | Mức | Vị trí | Rủi ro | Đề xuất | Trạng thái |
|---|---|---|---|---|---|
| 1 | Trung bình | `dataset.py:67` | Bỏ trùng theo `normalize` (giữ dấu), nên cặp câu có dấu/không dấu ("Ngày nào công ty trả lương?" / "ngay nao tra luong") có thể rơi vào hai phía train/test, làm điểm test và CV lạc quan, nhất là với `char_noaccent` | Bỏ trùng theo `normalize_no_accents`, hoặc gom nhóm và chia bằng `StratifiedGroupKFold` / `GroupShuffleSplit` | Đã sửa 2026-12-18: nhóm = câu bỏ dấu (`dataset.nhom_cau`), chia train/test, CV, validation bằng `StratifiedGroupKFold` |
| 2 | Trung bình | `train.py:111-114` | `oos.txt` vừa chọn ngưỡng vừa báo cáo tỷ lệ hỏi lại, nên 83% là con số lạc quan (đã ghi chú trong `MODEL_REPORT.md`) | Tách `oos_tune` / `oos_eval`, bổ sung thêm câu OOS | Đã ghi chú, chưa tách |
| 3 | Thấp–TB | `train.py:111-112` | Câu hợp lệ dùng xác suất out-of-fold, câu OOS dùng model fit toàn bộ train (tự tin hơn), nên ngưỡng hơi lệch | Lấy xác suất OOS từ các model fold | Chưa xử lý |
| 4 | Thấp | `train_mlp.py:39` | Vectorizer của MLP cố định theo CV của baseline trên cùng các fold, CV của MLP hơi lạc quan | Ghi chú, hoặc đưa vectorizer vào lưới cấu hình | Chưa xử lý |
| 5 | Thấp | `train_mlp.py:174-178` | `__main__` in accuracy test cho từng cấu hình, dễ dẫn tới chọn theo test (`train.py` không dùng khối này) | In CV macro-F1 thay cho điểm test | Đã sửa 2026-12-18: chỉ in CV macro-F1 |
| 6 | Thấp | `train_baseline.py:27-29`, `train_mlp.py:36,43-48` | `C=10`, `epochs=120` và 4 cấu hình được cố định trước, không có dấu vết chọn bằng gì | Đưa C vào danh sách ứng viên CV, hoặc ghi rõ cách chọn | Chưa xử lý |
| 7 | Thấp | `bot.py:42-48` | Bot nạp model theo `best["type"]` mà không đối chiếu `best["name"]`; chạy riêng `train_baseline.py` có thể ghi đè `baseline.joblib` | Kiểm tra tên khớp khi nạp | Đã sửa 2026-12-18: lưu kèm `baseline.json`, `load_classifier` báo lỗi nếu tên khác `best.json` |
| 8 | Thấp | `dataset.py:68` | Câu trùng ở hai intent khác nhau bị bỏ im lặng | Báo lỗi trong `validate_intents` | Đã sửa 2026-12-18 |
| 9 | Thấp | `train_mlp.py:51-55` | Chưa có `torch.use_deterministic_algorithms(True)` / cố định số luồng | Thêm nếu cần tái lập bit-by-bit | Chưa xử lý |

### 6.2 Skill `/train-eval`

Chạy ngày 2026-12-14 (`docker compose build` rồi `docker compose run --rm train`, khoảng 58 giây). Đủ các file trong `models/` và `reports/`.

Tóm tắt skill trả về:

1. **Model được chọn:** `mlp_h128_lr5e-3_d0.5`, CV macro-F1 = 0.859, test accuracy = 0.977, test macro-F1 = 0.979. **Đạt** mục tiêu ≥ 85%.
2. **So sánh ứng viên** (Train 172, Test 44, OOS 30, seed 42):

   | Ứng viên | CV macro-F1 | Test accuracy |
   |---|---|---|
   | baseline_word | 0.644 | 0.750 |
   | baseline_char | 0.802 | 0.841 |
   | baseline_char_noaccent | 0.857 | 0.977 |
   | mlp_h64_lr1e-3_d0.2 | 0.853 | 0.977 |
   | **mlp_h128_lr5e-3_d0.5** | **0.859** | **0.977** |
   | mlp_h256_lr1e-3_d0.5 | 0.852 | 0.955 |
   | mlp_h256_lr5e-3_d0.2 | 0.859 | 0.977 |

3. **Intent có F1 < 0.9:** `cham_cong` (P=1.00, R=0.75, F1=0.86) có 1 câu bị nhầm sang `gio_lam_viec`, nên `gio_lam_viec` cũng giảm (P=0.80, R=1.00, F1=0.89). Đây là lỗi sai duy nhất trên test.
4. **Ngưỡng hỏi lại:** 0.65. 7% câu hợp lệ của test bị hỏi lại, 83% câu ngoài phạm vi được hỏi lại.
5. Báo cáo chi tiết: `reports/MODEL_REPORT.md`.

Model được chọn theo CV trên train, không theo điểm test. `mlp_h256_lr5e-3_d0.2` làm tròn cũng ra 0.859, nhưng thấp hơn một chút (0.8586 so với 0.8590) nên không được chọn.

### 6.3 Subagent `test-writer` (tái sử dụng từ Level 2)

Prompt gợi ý: "Dùng test-writer viết thêm test cho preprocess.py và bot.py."

Chạy ngày 2026-12-14. Subagent được yêu cầu chỉ viết trường hợp chưa có test và ghi vào file mới (`tests/test_preprocess_extra.py`, `tests/test_bot_extra.py`) để dễ so với test cũ. Nó không sửa test cũ hay code ngoài `tests/`.

**Kết quả:** 49 hàm test mới (23 cho `preprocess`, 26 cho `bot`), tính cả tham số hóa là 58 trường hợp. `docker compose run --rm dev pytest -q` cho `107 passed` (49 test cũ + 58 mới), 0 fail.

**Trường hợp tìm thêm được so với test cũ:**

- `preprocess.py`:
  - `normalize_no_accents` trước đây chưa có test nào. Giờ có test cho chữ "Đ" hoa, câu chỉ có ký tự đặc biệt, và câu có dấu/không dấu cho cùng kết quả.
  - Unicode dạng NFD (tổ hợp) cho cùng kết quả với NFC ở cả `normalize`, `remove_accents`, `normalize_no_accents` và `tokenize`.
  - Chuỗi rỗng, emoji, tab/xuống dòng, chữ số được giữ, và `normalize` chạy hai lần không đổi kết quả (idempotent).
- `bot.py`:
  - Câu rỗng/`None` không gọi model, không đổi `ctx` và không ghi log.
  - Hai phiên có `ctx` độc lập.
  - Khi bot hỏi lại thì không xóa `last_intent` cũ.
  - Xác suất đúng bằng ngưỡng vẫn được trả lời; ngưỡng 0 thì không bao giờ hỏi lại.
  - Intent không có `followups`, hoặc `last_intent` là tag lạ, không gây lỗi.
  - Khóa followup viết hoa và câu gõ dạng NFD vẫn khớp.
  - "công" (bỏ dấu thành "cong") không bị khớp nhầm với dấu hiệu nối tiếp "con".
  - Log `unknown.csv`: tạo thư mục cha nhiều cấp; file rỗng sẵn vẫn có header; bot mới (giống khởi động lại app) không ghi lại header; câu có dấu phẩy, ngoặc kép, xuống dòng đọc lại đúng; `log_path=None` không tạo file.

**Trường hợp gần trùng với test cũ** (subagent giữ lại vì đi qua nhánh khác):

| Test mới | Test cũ | Khác ở đâu |
|---|---|---|
| `test_ngu_canh_la_intent_khong_co_followups_thi_khong_loi` | `test_khong_co_ngu_canh_thi_khong_dung_followups` | Có ngữ cảnh nhưng intent không có khóa `followups` |
| `test_log_file_da_co_du_lieu_thi_khong_ghi_lai_header` | `test_header_chi_ghi_mot_lan` | Hai bot khác nhau, kiểm tra việc đọc trạng thái file trên đĩa |
| `test_cau_ngan_khong_dau_hieu_van_dung_followups_truoc` | `test_cau_noi_tiep_dung_followups_cua_intent_truoc` | Chỉ dựa vào điều kiện câu ≤ 4 từ, không có "còn"/"thì sao" |

**Hành vi đáng ngờ subagent nêu ra** (không test nào fail; mục 1–2 đã sửa ngày 2026-12-18, mục 3 giữ nguyên):

1. `bot.py:135`: `KeyError` nếu model trả về lớp không có trong `intents.json` (model cũ sau khi đổi tên/xóa intent). **Đã sửa 2026-12-18:** bot hỏi lại và ghi log.
2. `bot.py:116`: câu chỉ có ký tự đặc biệt ("???", emoji) vẫn đi qua model và bị ghi vào `unknown.csv`, làm log nhiễu. **Đã sửa 2026-12-18:** xử lý như câu rỗng, không gọi model, không ghi log.
3. `bot.py:26`: dấu hiệu "con" khớp cả nghĩa "con cái", nên câu dài có chữ này vẫn bị coi là câu nối tiếp. Rủi ro thấp vì còn phải khớp từ khóa followup.
