# CLAUDE.md – level4/chatbot

Bài Level 3 của đề ("Chatbot nội bộ"), lưu ở thư mục `level4/`: chatbot trả lời câu hỏi nội bộ công ty (nghỉ phép, lương, giờ làm, wifi, chấm công…) bằng model phân loại intent tự train. Không gọi API LLM bên ngoài. Kế hoạch đầy đủ nằm trong `C:\Users\Admin\.claude\plans\l-p-k-ho-ch-cho-ancient-reddy-of-e4312983-7f18-4e02-80b2-9d22b7a020f5.md`.

Dự án này tách riêng khỏi `../../level3/weather_forecast/`. Không sửa hay xóa gì trong `weather_forecast`.

## Lệnh (chạy từ `level4/chatbot/`, mọi thứ trong Docker)

```bash
# Cách mentor chấm
docker compose run --rm train                     # train, ghi models/, reports/ (kể cả reports/MODEL_REPORT.md)
docker compose up app                             # Gradio ở http://localhost:7860

# Phát triển (service dev và notebook thuộc profile "dev"; `run` tự bật profile)
docker compose run --rm dev pytest -q
docker compose run --rm dev python train.py       # như service train nhưng ghi MODEL_REPORT.md ở thư mục gốc
docker compose run --rm dev python train_baseline.py   # chỉ baseline
docker compose run --rm dev python bot.py         # hội thoại thử trên terminal
docker compose run --rm dev python dataset.py     # kiểm tra dữ liệu, in kết quả chia train/test
docker compose --profile dev up notebook          # Jupyter Lab ở http://localhost:8888
```

- `dev` và `notebook` mount cả thư mục, nên sửa code không cần build lại.
- `train` và `app` chạy code **nằm trong image**: sau khi sửa `.py` phải `docker compose build`. Chỉ `data/`, `models/`, `reports/`, `logs/` được mount. Ở `app`, bốn thư mục này mount ghi được vì tab Quản trị sửa `intents.json` và train lại.
- Từ Git Bash, lệnh có `-w /app/...` cần thêm `MSYS_NO_PATHCONV=1` ở đầu.

## Docker

- `Dockerfile` multi-stage: `builder` (cài vào venv `/opt/venv`, torch lấy từ index CPU) → `runtime` (image `intent-chatbot`, cho `train` và `app`) → `dev` (thêm `requirements-dev.txt`: pytest, jupyter; image `intent-chatbot-dev`).
- `requirements.txt` là thư viện chạy; `requirements-dev.txt` là thư viện test/notebook. Đổi một trong hai file thì phải build lại.
- Service `train` ghi `MODEL_REPORT.md` vào `reports/` (biến `MODEL_REPORT_PATH`), vì thư mục gốc trong container không được mount. Bản `MODEL_REPORT.md` ở thư mục gốc (bản nộp bài) được sinh bằng `dev python train.py`.

## Cấu trúc (module để phẳng ở gốc, giống level 2)

- `config.py`: đường dẫn, `SEED`, `TEST_SIZE`, `CV_FOLDS`, ngưỡng (`DEFAULT_THRESHOLD`, `THRESHOLD_OVERRIDE` đọc từ env `THRESHOLD`), yêu cầu tối thiểu của dữ liệu.
- `data/intents.json`: 19 intent (12 ban đầu + `gui_xe`, `tuyen_dung`, `hoi_tham`, `dia_chi`: tầng 18 tòa Rox Center, 136 Hồ Tùng Mậu; thêm 2026-12-19: `ho_tro_it` → cổng IT Helpdesk / phòng IT tầng 18, `phan_nan` → xin lỗi và gợi ý hỏi lại, `gioi_thieu` → đoạn giới thiệu KIOSK AI do người dùng cung cấp; câu hỏi lịch sử thành lập / thành tựu / dự án trả lời qua `followups` của intent này, không tách intent riêng), mỗi intent gồm `tag`, `patterns` (32–45 câu, có câu không dấu, viết tắt, sai chính tả), `responses` (2–3 câu) và `followups` (trả lời câu nối tiếp theo từ khóa).
- `data/oos.txt`: câu ngoài phạm vi. Chỉ dùng để chọn ngưỡng và đánh giá việc hỏi lại, không dùng để train.
- `preprocess.py`: `normalize` (NFC, chữ thường, bỏ ký tự đặc biệt), `remove_accents`, `normalize_no_accents`, `tokenize` (pyvi), `preprocess`.
- `dataset.py`: `load_intents`, `validate_intents`, `to_xy` (bỏ câu trùng trước khi chia), `split_data` (80/20, stratify, seed, theo nhóm câu: `nhom_cau` = câu bỏ dấu, `chia_theo_nhom` dùng `StratifiedGroupKFold`, nên bản có dấu / không dấu luôn cùng phía), `load_oos`. `evaluate.cross_val_proba` và validation của loss curve cũng chia theo nhóm.
- `evaluate.py`: hàm dùng chung cho mọi model: `evaluate`, `score_model`, `cross_val_proba` (xác suất out-of-fold), `threshold_table` / `choose_threshold`, `save_confusion_matrix`, `save_loss_curve`, `save_json`.
- `train_baseline.py`: `build_vectorizer` (`word` / `char` / `char_noaccent` / `char_word_noaccent`: `FeatureUnion` n-gram ký tự + từ / cặp từ không dấu, thêm 2026-12-25, nên đếm đặc trưng bằng `get_feature_names_out()` chứ không dùng `vocabulary_`), `build_pipeline` (TF-IDF + LogisticRegression C=10).
- `train_mlp.py`: `MLPConfig`, `CONFIGS` (5 cấu hình; `mlp_cw_*` dùng vectorizer `char_word_noaccent`), `MLPClassifier` (giao diện giống scikit-learn: `fit`, `predict_proba`, `classes_`; `save` / `load` thành `mlp.pt` + `mlp.json` + `mlp_vectorizer.joblib`).
- `train.py`: entrypoint. Với mỗi ứng viên: CV 5-fold trên train → fit toàn bộ train → đo trên test (chỉ báo cáo); MLP vẽ thêm loss curve (validation tách từ train). Chọn model theo CV macro-F1, chọn ngưỡng, ghi `models/best.json`, `reports/metrics.json`, PNG và `MODEL_REPORT.md`.
- `bot.py`: `IntentBot` (`from_models`, `predict`, `xep_hang`, `reply(text, ctx)`); ngữ cảnh `last_intent` nằm trong `ctx` của từng phiên; câu chưa hiểu ghi vào `logs/unknown.csv`. Hỏi lại có gợi ý (2026-12-19): dưới ngưỡng thì gợi ý tối đa `SO_GOI_Y` (2) chủ đề có xác suất ≥ `GOI_Y_MIN` (0.25, chọn trên xác suất OOF của train + `oos.txt`), bỏ chủ đề trong `KHONG_GOI_Y` và intent `chi_theo_tu_khoa`; gợi ý lưu ở `ctx["goi_y"]` và chỉ có hiệu lực cho câu kế tiếp ("1" / "2" / tên chủ đề / "đúng" khi chỉ 1 gợi ý), câu được trả lời theo câu hỏi gốc. `TEN_CHU_DE` / `ten_chu_de` (tên hiển thị của chủ đề) nằm ở đây, `app.py` import lại. Test ở `tests/test_goi_y.py`; `test_bot.py`, `test_bot_extra.py` tắt gợi ý bằng fixture `tat_goi_y`.
- `app.py`: Gradio Blocks, mỗi phiên một `gr.State`. Gradio được ghim `<6` vì dùng `Chatbot(type="messages")`. Tab "Chat" chỉ hỏi đáp, kèm 2 nút gợi ý chủ đề hiện khi bot hỏi lại có gợi ý (nút gửi tên chủ đề như một tin nhắn qua `tra_loi`) (mục "Dạy bot" bỏ ngày 2026-12-17, hàng chờ duyệt câu bỏ ngày 2026-12-18); tab "Quản trị" (mật khẩu env `ADMIN_PASSWORD`, compose mặc định `admin`) sửa câu trả lời, train lại rồi thay biến toàn cục `BOT` bằng model mới.
- Giao diện (2026-12-26): bảng điều khiển có menu dọc. Thanh tab của Gradio bị ẩn, menu là `gr.Radio` `#menu` (danh sách `MENU` trong `app.py`: tên, id tab, nét vẽ biểu tượng) chuyển `gr.Tabs` bằng JS phía trình duyệt; thêm tab mới thì thêm vào `MENU` và đặt `id` cho `gr.Tab`. Gradio thêm tiền tố `.gradio-container .contain` vào luật trong `@media` của `css`, nên luật `@media` cho phần ngoài `.contain` nằm ở `DAU_TRANG` (tham số `head`).
- `teach.py`: ghi `intents.json` bằng file tạm rồi `os.replace`; `train_lai` chạy `python train.py` ở tiến trình con, có khóa để chỉ một lần train chạy tại một thời điểm. Thêm câu mẫu, cặp `qa` hay intent mới thì sửa tay `intents.json`. `sua_cau_tra_loi(tag, muc, cu, moi)` sửa một câu trả lời đang có trong `responses` / `followups` / `qa` (mã mục lấy từ `ds_cau_tra_loi`; dữ liệu hiện tại khác `cu` thì không lưu, tránh ghi đè người khác; nhắc các mục còn câu cũ); app dùng ngay qua `BOT.voi_du_lieu` (giữ model đang chạy). Mọi lần ghi `intents.json` nằm trong `_KHOA_DU_LIEU`.
- `cham_cong.py`: tab "Chấm công" của app. Nhân viên ở `data/nhan_vien.json` (git-ignore; PIN băm PBKDF2, quản trị thêm/sửa/xóa ở tab Quản trị); lượt vào ca / tan ca ghi thêm vào `logs/cham_cong.csv` (giờ Việt Nam `config.GIO_VN`). `cham_nhan_dien` (vào ca 1 lần/ngày, tan ca phải sau vào ca, tan ca lại thì lấy lần cuối), `bang_cong` / `tong_hop` (đi muộn, về sớm, số giờ đã trừ nghỉ trưa theo `config.GIO_VAO_CA`, `GIO_TAN_CA`, `NGHI_TRUA`), `xuat_excel` (openpyxl, 2 sheet). Sai PIN 5 lần thì mã bị khóa 5 phút. Không hỗ trợ ca qua đêm. Hỏi trong Chat "hôm nay tôi chấm công chưa": `la_cau_tra_cuu` (regex trên chuỗi bỏ dấu: hành động chấm công + "chưa" / "lúc mấy giờ") được `app.tra_loi` xử lý trước model, trả lời bằng `trang_thai_hom_nay` theo `gr.State` `nv_phien` (mã nhân viên vừa nhập đúng PIN ở tab Chấm công, hết hạn sau `NHO_PHIEN_GIAY` = 15 phút). Tương tự, "tháng này tôi đi muộn mấy lần": `la_cau_thong_ke` (cần chủ thể tôi / mình / tháng này + mục đi muộn / về sớm / ngày công / số giờ + từ hỏi mấy / bao nhiêu, loại câu quy định như "thì bị phạt") → `thong_ke_thang` (có "tháng trước"). Hai quy tắc đã chạy trên mọi câu mẫu + `oos.txt` (306 câu) không bắt nhầm câu nào (2026-12-17).
- `xin_nghi.py`: tab "Xin nghỉ" của app. Nhân viên (mã + PIN qua `cham_cong.xac_thuc`) gửi đơn `nghi_phep` / `nghi_khong_luong` (từ ngày – đến ngày, đếm thứ Hai–thứ Sáu) hoặc `den_muon` (một ngày + giờ đến, giữa `GIO_VAO_CA` và `GIO_TAN_CA`); đơn ở `logs/xin_nghi.json` (git-ignore), trạng thái `cho_duyet` / `da_duyet` / `tu_choi` / `da_huy`. Phép năm `config.NGAY_PHEP_NAM` (12), đơn chờ duyệt cũng giữ chỗ; báo trước < `BAO_TRUOC_NGAY` (3) ngày làm việc chỉ cảnh báo. Không cho hai đơn còn hiệu lực của một người trùng ngày; đơn nghỉ phép không vắt qua năm. Nhân viên hủy được đơn còn chờ duyệt; quản trị duyệt / từ chối theo mã đơn ở tab Quản trị qua bước xác nhận (`xem_truoc_xu_ly` → `xu_ly_don(..., dang_la=...)`), từ chối bắt buộc có ghi chú; đơn đã xử lý vẫn đổi quyết định được, quyết định cũ lưu ở `lich_su` của đơn, duyệt lại đơn từng bị từ chối thì kiểm tra lại trùng ngày và phép năm. Đơn đã duyệt được `cham_cong.bang_cong(..., don=cham_cong.don_da_duyet())` dùng: xin đến muộn thì đi muộn tính từ giờ đã xin; ngày nghỉ (thứ Hai–thứ Sáu) có dòng ghi chú `GHI_CHU_NGHI` và được đếm ở 2 cột cuối của `tong_hop`; `lich_su`, `thong_ke_thang`, `trang_thai_hom_nay` đọc qua `don_path`.
- `trich_don.py` (2026-12-23): tách thông tin đơn từ câu chat bằng quy tắc (regex trên chuỗi bỏ dấu, không train). `trich(cau, hom_nay)` trả về các trường của đơn (trường chưa có để trống), hoặc `None` nếu không phải câu xin nghỉ / đến muộn (câu hỏi quy định, hủy đơn vẫn qua model). Thiếu thông tin thì `tiep_nhan(cau, ctx)` hỏi lại từng trường theo thứ tự của `thieu` (loại nghỉ → ngày → giờ đến → lý do), đơn dở lưu ở `ctx["don"]`; ngày / giờ mà tab Xin nghỉ sẽ từ chối thì giải thích và hỏi lại ngay (`_kiem_tra`); "hủy" thì dừng; câu hỏi chen ngang trả về `None` để model trả lời rồi app nối `nhac_lai`. `app.tra_loi` gọi sau phần tra cứu chấm công và trước model, mỗi lượt điền sẵn các ô ở tab Xin nghỉ (`O_DON` phải khớp thứ tự `o_don`); không tự gửi đơn, không tách PIN. Bỏ dấu dễ trùng chữ: "tôi muốn" / "tới muộn", "một" / "mốt", nên hai trường hợp này xét trên chuỗi có dấu. Thêm câu mẫu mới dạng xin nghỉ thì cập nhật `test_khong_bat_nham_cau_mau_va_oos`.
- `phong_hop.py` (2026-12-24): tab "Phòng họp". Phòng ở `data/phong_hop.json`, lượt đặt ở `logs/dat_phong.json` (git-ignore; `da_dat` / `da_huy`). Đặt bằng mã + PIN, còn trống thì được ngay, không duyệt; kiểm tra trống và ghi nằm trong cùng `_khoa`. Quy định ở `config.GIO_PHONG_HOP`, `DAT_PHONG_TRUOC_NGAY`, `HOP_PHUT` (câu trả lời `phong_hop` trong `intents.json` có nhắc các số này, đổi thì sửa cả hai). Lịch chung không hiện tên người đặt. Không đồng bộ Outlook.
- `trich_phong.py` (2026-12-24): như `trich_don.py` cho phòng họp, dùng lại `_tim_ngay`, `_chuan`… của nó; lượt đặt dở ở `ctx["dat_phong"]`, thứ tự hỏi ngày → giờ → số người → nội dung, phòng tự chọn. 1–6 giờ không nói buổi thì hiểu là chiều. `tra_cuu` trả lời câu hỏi phòng trống theo lịch thật. `app._lam_viec` điều phối: mỗi phiên chỉ dở một việc (đơn nghỉ hoặc đặt phòng); `O_PHONG` phải khớp `o_phong`.
- `cong_viec.py` (2026-12-26): việc quản trị giao cho nhân viên, ở `logs/cong_viec.json` (git-ignore; `dang_lam` / `hoan_thanh` / `da_huy`). Quá hạn không lưu mà tính lúc xem (`qua_han`: còn đang làm và hạn < hôm nay). Chỉ thao tác được ở tab Quản trị.
- `tong_quan.py` (2026-12-26): tab "Tổng quan". `so_lieu` tính (đi muộn, nghỉ lấy từ `cham_cong.bang_cong` nên khớp bảng công; mỗi người mỗi ngày chỉ thuộc một nhóm đúng giờ / đi muộn / nghỉ), `ve_html` vẽ biểu đồ bằng HTML + SVG + CSS (`tong_quan.CSS` nối vào CSS của app), không dùng JS; tên phòng ban, phòng họp phải qua `escape`. Tab không cần đăng nhập nên **chỉ hiện số tổng, không hiện tên người hay tên việc**. Phòng ban là trường `phong_ban` trong `nhan_vien.json` (nhân viên cũ có thể chưa có, đọc bằng `.get`).
- Mục `qa` trong `intents.json`: `bot.reply` so câu hỏi (bỏ dấu) với các cặp `qa` trước khi gọi model, bằng cosine TF-IDF từ + cặp từ (IDF fit trên mọi `patterns` + câu `qa`, nên từ chung chung như "tôi muốn" nhẹ ký); cosine ≥ `bot.QA_SIM` (0.45, giữa mức câu cùng ý 0.54–0.83 và câu sai tối đa 0.35 đo ngày 2026-12-16) thì trả đúng câu trả lời đã dạy. `qa` không dùng để train (train chỉ đọc `patterns`), nên có hiệu lực ngay khi app nạp lại dữ liệu (tab Quản trị dùng ngay câu trả lời vừa sửa qua `BOT.voi_du_lieu`).
- Intent `hoi_tham` (thời tiết, ngày giờ, sức khỏe): câu trả lời có thể chứa `{gio}`, `{thu}`, `{ngay}`, được `bot.dien_thoi_gian` thay bằng giờ Việt Nam (UTC+7) lúc trả lời. Cờ `"chi_theo_tu_khoa": true` ở intent: chỉ trả lời khi câu có từ khóa trong `followups`, không có thì hỏi lại (tránh trả lời câu ngoài lề như "giá vàng hôm nay"). Câu về thời tiết, ngày giờ đã bỏ khỏi `oos.txt` vì nay thuộc phạm vi. Trò chuyện vui vẻ (sức khỏe, tên / tuổi bot, chuyện cười, người dùng nói mệt / buồn / chán / áp lực) nằm ở `qa` của `hoi_tham` (2026-12-19), **không** đưa vào `patterns`: thử train thì CV giảm 0.877 → 0.857 vì câu trò chuyện hút câu của chủ đề khác. Thêm cặp `qa` mới thì kiểm tra lại không câu mẫu nào của intent khác / câu `oos.txt` bị bắt nhầm (cosine ≥ `QA_SIM`); câu dạng "X tên là gì", "cảm ơn bạn", "mệt quá" trần dễ trùng câu nội quy. `followups` của `hoi_tham` có từ khóa cụ thể ("tôi mệt") đứng trước từ khóa chung ("mệt"), "thế nào" đứng cuối.
- `notebooks/train.ipynb`: bản trình bày (EDA, baseline, loss curve, confusion matrix). Notebook gọi lại các hàm ở trên và không ghi vào `models/`.
- `.claude/`: skill `train-eval`, subagent `ml-reviewer` (chỉ đọc) và `test-writer` (chỉ ghi `tests/`).
- `models/`, `reports/`, `logs/`: chứa kết quả sinh ra, đã git-ignore (chỉ giữ `.gitkeep`).

## Tiến độ

1. [x] Ngày 6: dữ liệu, tiền xử lý, chia train/test, Docker `dev`, test
2. [x] Ngày 7: baseline TF-IDF + LogisticRegression → `train_baseline.py`, `evaluate.py`
3. [x] Ngày 8–9: MLP PyTorch, thử 4 cấu hình, loss curve → `train_mlp.py`, `train.py`
4. [x] Ngày 10: `bot.py`, `app.py` (Gradio), skill `/train-eval`, subagent `ml-reviewer`, `test-writer`
5. [x] Ngày 11: Dockerfile multi-stage + torch CPU, service `train` và `app`, `MODEL_REPORT.md`, `REPORT.md`, `README.md`

Đã chạy `ml-reviewer`, `/train-eval` và `test-writer` (2026-12-14), kết quả ở `REPORT.md` mục 6.1–6.3; test thêm nằm ở `tests/test_*_extra.py`. Ngày 2026-12-18 đã sửa 6.1 #5, #7, #8 và 6.3 #1, #2 (test ở `tests/test_ra_soat.py`). Cũng ngày đó đã sửa 6.1 #1 (chia theo nhóm câu, train lại). Còn lại: 6.1 #2–#4, #6, #9 và 6.3 #3.

## Quy tắc

- Chỉ fit vectorizer, scaler và model trên tập **train**. Không chọn model, cấu hình, số epoch hay ngưỡng dựa trên tập test.
- Cố định seed (`config.SEED`) cho mọi bước có yếu tố ngẫu nhiên.
- Comment, docstring, log và tên test viết bằng tiếng Việt.
