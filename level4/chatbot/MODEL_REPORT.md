# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-14 10:43. Seed = 42.

## Dữ liệu và cách đánh giá

- 12 intent, 216 câu mẫu (đã bỏ trùng), chia **train 172 / test 44** (80/20, stratify). 30 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.644 | 0.750 | 0.745 | 2.8 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.802 | 0.841 | 0.835 | 14.4 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.857 | 0.977 | 0.979 | 13.8 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.853 | 0.977 | 0.979 | 6.1 |
| **mlp_h128_lr5e-3_d0.5** ✅ | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.859 | 0.977 | 0.979 | 10.2 |
| mlp_h256_lr1e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.852 | 0.955 | 0.955 | 12.0 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.859 | 0.977 | 0.979 | 7.6 |

**Model được chọn: `mlp_h128_lr5e-3_d0.5`** (macro-F1 CV cao nhất). Accuracy trên test: **97.7%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h128_lr5e-3_d0.5`.

> Tập test chỉ có 44 câu, mỗi câu sai làm accuracy giảm 2.3%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 1.00 | 1.00 | 1.00 | 4 |
| luong_thuong | 1.00 | 1.00 | 1.00 | 4 |
| gio_lam_viec | 0.80 | 1.00 | 0.89 | 4 |
| wifi | 1.00 | 1.00 | 1.00 | 4 |
| cham_cong | 1.00 | 0.75 | 0.86 | 4 |
| bao_hiem | 1.00 | 1.00 | 1.00 | 3 |
| dong_phuc | 1.00 | 1.00 | 1.00 | 4 |
| phong_hop | 1.00 | 1.00 | 1.00 | 3 |
| tang_ca | 1.00 | 1.00 | 1.00 | 3 |
| lien_he_hr | 1.00 | 1.00 | 1.00 | 4 |
| chao_hoi | 1.00 | 1.00 | 1.00 | 4 |
| tam_biet | 1.00 | 1.00 | 1.00 | 3 |

## Confusion matrix (tập test)

Model được chọn (`mlp_h128_lr5e-3_d0.5`):

![confusion best](reports/confusion_best.png)

Baseline tốt nhất (`baseline_char_noaccent`) để so sánh:

![confusion baseline](reports/confusion_baseline_char_noaccent.png)

Confusion matrix của mọi ứng viên nằm trong `reports/confusion_<tên>.png`.

## Loss curve của MLP

Mỗi cấu hình được fit thêm một lần trên 80% tập train; loss validation đo trên 20% train còn lại (không phải tập test).

| Cấu hình | Epoch có val loss nhỏ nhất | Val loss nhỏ nhất | Val loss cuối | Train loss cuối | Nhận xét |
|---|---:|---:|---:|---:|---|
| mlp_h64_lr1e-3_d0.2 | 120 | 0.441 | 0.441 | 0.0242 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 119 | 0.358 | 0.362 | 0.0082 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr1e-3_d0.5 | 116 | 0.408 | 0.408 | 0.0114 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 114 | 0.366 | 0.386 | 0.0049 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 86% | 0% | 0% | 0.430 |
| 0.15 | 86% | 0% | 0% | 0.430 |
| 0.20 | 86% | 1% | 0% | 0.430 |
| 0.25 | 85% | 2% | 3% | 0.444 |
| 0.30 | 85% | 3% | 17% | 0.508 |
| 0.35 | 85% | 4% | 30% | 0.574 |
| 0.40 | 85% | 6% | 37% | 0.608 |
| 0.45 | 84% | 8% | 60% | 0.719 |
| 0.50 | 83% | 9% | 67% | 0.749 |
| 0.55 | 81% | 13% | 73% | 0.771 |
| 0.60 | 79% | 15% | 77% | 0.779 |
| **0.65** | 78% | 16% | 83% | 0.806 |
| 0.70 | 77% | 19% | 83% | 0.800 |
| 0.75 | 73% | 24% | 90% | 0.816 |
| 0.80 | 71% | 27% | 93% | 0.821 |
| 0.85 | 67% | 32% | 97% | 0.818 |
| 0.90 | 59% | 40% | 97% | 0.780 |

**Ngưỡng chọn: 0.65** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 7% câu hợp lệ bị hỏi lại; trên `oos.txt`: 83% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
