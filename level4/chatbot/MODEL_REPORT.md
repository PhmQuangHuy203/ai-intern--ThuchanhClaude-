# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-25 11:01. Seed = 42.

## Dữ liệu và cách đánh giá

- 19 intent, 840 câu mẫu (đã bỏ trùng), chia **train 671 / test 169** (80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). 56 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.849 | 0.852 | 0.847 | 28.5 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.880 | 0.870 | 0.865 | 22.4 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.913 | 0.911 | 0.913 | 23.3 |
| baseline_char_word_noaccent | TF-IDF `char_word_noaccent` + LogisticRegression (C=10.0) | 0.936 | 0.947 | 0.945 | 16.9 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.911 | 0.935 | 0.935 | 17.0 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.911 | 0.923 | 0.922 | 20.5 |
| mlp_h256_lr1e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.916 | 0.911 | 0.910 | 38.3 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.914 | 0.893 | 0.893 | 37.9 |
| **mlp_cw_h256_lr1e-3_d0.5** ✅ | TF-IDF `char_word_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.941 | 0.953 | 0.950 | 67.9 |

**Model được chọn: `mlp_cw_h256_lr1e-3_d0.5`** (macro-F1 CV cao nhất). Accuracy trên test: **95.3%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_word_noaccent`; MLP tốt nhất: `mlp_cw_h256_lr1e-3_d0.5`.

> Tập test chỉ có 169 câu, mỗi câu sai làm accuracy giảm 0.6%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 0.90 | 1.00 | 0.95 | 9 |
| luong_thuong | 1.00 | 0.91 | 0.95 | 11 |
| gio_lam_viec | 1.00 | 0.70 | 0.82 | 10 |
| wifi | 1.00 | 0.88 | 0.93 | 8 |
| cham_cong | 0.90 | 1.00 | 0.95 | 9 |
| bao_hiem | 1.00 | 1.00 | 1.00 | 8 |
| dong_phuc | 0.88 | 0.88 | 0.88 | 8 |
| phong_hop | 0.86 | 1.00 | 0.92 | 6 |
| tang_ca | 0.88 | 1.00 | 0.93 | 7 |
| lien_he_hr | 1.00 | 1.00 | 1.00 | 8 |
| tuyen_dung | 1.00 | 0.90 | 0.95 | 10 |
| chao_hoi | 1.00 | 1.00 | 1.00 | 10 |
| tam_biet | 1.00 | 1.00 | 1.00 | 12 |
| gui_xe | 0.88 | 1.00 | 0.93 | 7 |
| dia_chi | 0.80 | 1.00 | 0.89 | 8 |
| hoi_tham | 1.00 | 1.00 | 1.00 | 7 |
| ho_tro_it | 1.00 | 0.91 | 0.95 | 11 |
| phan_nan | 1.00 | 1.00 | 1.00 | 9 |
| gioi_thieu | 1.00 | 1.00 | 1.00 | 11 |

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
| mlp_h64_lr1e-3_d0.2 | 108 | 0.430 | 0.438 | 0.0226 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 92 | 0.378 | 0.406 | 0.0194 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr1e-3_d0.5 | 92 | 0.380 | 0.393 | 0.0162 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 30 | 0.393 | 0.487 | 0.0189 | val loss tăng lại 24% sau epoch 30: bắt đầu overfit |
| mlp_cw_h256_lr1e-3_d0.5 | 119 | 0.310 | 0.311 | 0.0093 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)
![loss mlp_cw_h256_lr1e-3_d0.5](reports/loss_mlp_cw_h256_lr1e-3_d0.5.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 94% | 0% | 0% | 0.469 |
| 0.15 | 94% | 0% | 5% | 0.496 |
| 0.20 | 94% | 0% | 18% | 0.559 |
| 0.25 | 93% | 1% | 29% | 0.610 |
| 0.30 | 93% | 2% | 38% | 0.652 |
| 0.35 | 93% | 3% | 48% | 0.705 |
| 0.40 | 92% | 4% | 59% | 0.753 |
| 0.45 | 91% | 5% | 64% | 0.777 |
| 0.50 | 90% | 6% | 68% | 0.792 |
| **0.55** | 89% | 8% | 79% | 0.838 |
| 0.60 | 88% | 9% | 82% | 0.851 |
| 0.65 | 86% | 12% | 82% | 0.841 |
| 0.70 | 85% | 14% | 84% | 0.842 |
| 0.75 | 82% | 17% | 84% | 0.829 |
| 0.80 | 80% | 19% | 89% | 0.847 |
| 0.85 | 77% | 22% | 89% | 0.831 |
| 0.90 | 71% | 28% | 91% | 0.812 |

**Ngưỡng chọn: 0.55** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 7% câu hợp lệ bị hỏi lại; trên `oos.txt`: 79% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
