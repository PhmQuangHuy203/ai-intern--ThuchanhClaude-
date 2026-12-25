# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-25 10:39. Seed = 42.

## Dữ liệu và cách đánh giá

- 19 intent, 756 câu mẫu (đã bỏ trùng), chia **train 605 / test 151** (80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). 56 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.807 | 0.801 | 0.800 | 26.9 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.850 | 0.861 | 0.862 | 21.2 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.873 | 0.874 | 0.885 | 21.2 |
| baseline_char_word_noaccent | TF-IDF `char_word_noaccent` + LogisticRegression (C=10.0) | 0.897 | 0.901 | 0.906 | 17.2 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.869 | 0.887 | 0.893 | 16.0 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.873 | 0.887 | 0.894 | 19.2 |
| mlp_h256_lr1e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.874 | 0.874 | 0.880 | 35.8 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.870 | 0.854 | 0.860 | 35.1 |
| **mlp_cw_h256_lr1e-3_d0.5** ✅ | TF-IDF `char_word_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.902 | 0.914 | 0.918 | 62.0 |

**Model được chọn: `mlp_cw_h256_lr1e-3_d0.5`** (macro-F1 CV cao nhất). Accuracy trên test: **91.4%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_word_noaccent`; MLP tốt nhất: `mlp_cw_h256_lr1e-3_d0.5`.

> Tập test chỉ có 151 câu, mỗi câu sai làm accuracy giảm 0.7%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 0.88 | 0.88 | 0.88 | 8 |
| luong_thuong | 1.00 | 0.80 | 0.89 | 10 |
| gio_lam_viec | 1.00 | 1.00 | 1.00 | 8 |
| wifi | 1.00 | 0.86 | 0.92 | 7 |
| cham_cong | 0.89 | 1.00 | 0.94 | 8 |
| bao_hiem | 1.00 | 0.86 | 0.92 | 7 |
| dong_phuc | 0.86 | 1.00 | 0.92 | 6 |
| phong_hop | 1.00 | 1.00 | 1.00 | 6 |
| tang_ca | 1.00 | 1.00 | 1.00 | 7 |
| lien_he_hr | 1.00 | 0.86 | 0.92 | 7 |
| tuyen_dung | 0.82 | 0.90 | 0.86 | 10 |
| chao_hoi | 1.00 | 0.88 | 0.93 | 8 |
| tam_biet | 0.90 | 0.90 | 0.90 | 10 |
| gui_xe | 0.78 | 1.00 | 0.88 | 7 |
| dia_chi | 0.75 | 0.86 | 0.80 | 7 |
| hoi_tham | 1.00 | 1.00 | 1.00 | 6 |
| ho_tro_it | 0.89 | 0.89 | 0.89 | 9 |
| phan_nan | 1.00 | 0.78 | 0.88 | 9 |
| gioi_thieu | 0.85 | 1.00 | 0.92 | 11 |

## Confusion matrix (tập test)

Model được chọn (`mlp_cw_h256_lr1e-3_d0.5`):

![confusion best](reports/confusion_best.png)

Baseline tốt nhất (`baseline_char_word_noaccent`) để so sánh:

![confusion baseline](reports/confusion_baseline_char_word_noaccent.png)

Confusion matrix của mọi ứng viên nằm trong `reports/confusion_<tên>.png`.

## Loss curve của MLP

Mỗi cấu hình được fit thêm một lần trên 80% tập train; loss validation đo trên 20% train còn lại (không phải tập test).

| Cấu hình | Epoch có val loss nhỏ nhất | Val loss nhỏ nhất | Val loss cuối | Train loss cuối | Nhận xét |
|---|---:|---:|---:|---:|---|
| mlp_h64_lr1e-3_d0.2 | 120 | 0.322 | 0.322 | 0.0236 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 82 | 0.260 | 0.348 | 0.0185 | val loss tăng lại 34% sau epoch 82: bắt đầu overfit |
| mlp_h256_lr1e-3_d0.5 | 110 | 0.290 | 0.290 | 0.0187 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 65 | 0.259 | 0.318 | 0.0088 | val loss tăng lại 23% sau epoch 65: bắt đầu overfit |
| mlp_cw_h256_lr1e-3_d0.5 | 111 | 0.244 | 0.245 | 0.0096 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)
![loss mlp_cw_h256_lr1e-3_d0.5](reports/loss_mlp_cw_h256_lr1e-3_d0.5.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 90% | 0% | 0% | 0.451 |
| 0.15 | 90% | 0% | 7% | 0.487 |
| 0.20 | 90% | 1% | 12% | 0.514 |
| 0.25 | 90% | 1% | 23% | 0.565 |
| 0.30 | 89% | 2% | 38% | 0.635 |
| 0.35 | 89% | 4% | 54% | 0.711 |
| 0.40 | 88% | 5% | 59% | 0.733 |
| 0.45 | 87% | 7% | 66% | 0.766 |
| 0.50 | 86% | 9% | 70% | 0.776 |
| **0.55** | 84% | 11% | 77% | 0.806 |
| 0.60 | 83% | 13% | 77% | 0.801 |
| 0.65 | 82% | 14% | 79% | 0.803 |
| 0.70 | 80% | 18% | 82% | 0.810 |
| 0.75 | 78% | 20% | 84% | 0.808 |
| 0.80 | 75% | 23% | 86% | 0.802 |
| 0.85 | 72% | 27% | 86% | 0.788 |
| 0.90 | 68% | 31% | 86% | 0.768 |

**Ngưỡng chọn: 0.55** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 11% câu hợp lệ bị hỏi lại; trên `oos.txt`: 77% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
