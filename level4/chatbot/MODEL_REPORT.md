# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-25 09:11. Seed = 42.

## Dữ liệu và cách đánh giá

- 19 intent, 730 câu mẫu (đã bỏ trùng), chia **train 584 / test 146** (80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). 56 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.790 | 0.884 | 0.892 | 27.0 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.830 | 0.884 | 0.887 | 21.6 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.861 | 0.884 | 0.887 | 19.9 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.868 | 0.890 | 0.894 | 14.9 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.859 | 0.890 | 0.893 | 17.5 |
| **mlp_h256_lr1e-3_d0.5** ✅ | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.870 | 0.890 | 0.894 | 32.7 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.851 | 0.877 | 0.882 | 32.4 |

**Model được chọn: `mlp_h256_lr1e-3_d0.5`** (macro-F1 CV cao nhất). Accuracy trên test: **89.0%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h256_lr1e-3_d0.5`.

> Tập test chỉ có 146 câu, mỗi câu sai làm accuracy giảm 0.7%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 1.00 | 1.00 | 1.00 | 8 |
| luong_thuong | 0.90 | 0.90 | 0.90 | 10 |
| gio_lam_viec | 0.88 | 0.88 | 0.88 | 8 |
| wifi | 1.00 | 1.00 | 1.00 | 7 |
| cham_cong | 1.00 | 0.88 | 0.93 | 8 |
| bao_hiem | 1.00 | 0.83 | 0.91 | 6 |
| dong_phuc | 1.00 | 0.86 | 0.92 | 7 |
| phong_hop | 1.00 | 1.00 | 1.00 | 7 |
| tang_ca | 0.86 | 1.00 | 0.92 | 6 |
| lien_he_hr | 0.83 | 0.83 | 0.83 | 6 |
| tuyen_dung | 0.80 | 0.80 | 0.80 | 10 |
| chao_hoi | 0.86 | 1.00 | 0.92 | 6 |
| tam_biet | 1.00 | 0.90 | 0.95 | 10 |
| gui_xe | 1.00 | 1.00 | 1.00 | 7 |
| dia_chi | 1.00 | 0.86 | 0.92 | 7 |
| hoi_tham | 0.83 | 0.71 | 0.77 | 7 |
| ho_tro_it | 0.86 | 0.67 | 0.75 | 9 |
| phan_nan | 0.67 | 0.86 | 0.75 | 7 |
| gioi_thieu | 0.71 | 1.00 | 0.83 | 10 |

## Confusion matrix (tập test)

Model được chọn (`mlp_h256_lr1e-3_d0.5`):

![confusion best](reports/confusion_best.png)

Baseline tốt nhất (`baseline_char_noaccent`) để so sánh:

![confusion baseline](reports/confusion_baseline_char_noaccent.png)

Confusion matrix của mọi ứng viên nằm trong `reports/confusion_<tên>.png`.

## Loss curve của MLP

Mỗi cấu hình được fit thêm một lần trên 80% tập train; loss validation đo trên 20% train còn lại (không phải tập test).

| Cấu hình | Epoch có val loss nhỏ nhất | Val loss nhỏ nhất | Val loss cuối | Train loss cuối | Nhận xét |
|---|---:|---:|---:|---:|---|
| mlp_h64_lr1e-3_d0.2 | 111 | 0.638 | 0.638 | 0.0231 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 36 | 0.580 | 0.670 | 0.0227 | val loss tăng lại 16% sau epoch 36: bắt đầu overfit |
| mlp_h256_lr1e-3_d0.5 | 93 | 0.598 | 0.604 | 0.0159 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 42 | 0.568 | 0.696 | 0.0236 | val loss tăng lại 22% sau epoch 42: bắt đầu overfit |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 87% | 0% | 0% | 0.436 |
| 0.15 | 87% | 0% | 2% | 0.445 |
| 0.20 | 87% | 1% | 9% | 0.480 |
| 0.25 | 87% | 2% | 23% | 0.549 |
| 0.30 | 86% | 3% | 29% | 0.573 |
| 0.35 | 86% | 4% | 43% | 0.643 |
| 0.40 | 85% | 6% | 48% | 0.667 |
| 0.45 | 83% | 9% | 50% | 0.667 |
| 0.50 | 83% | 11% | 57% | 0.698 |
| 0.55 | 81% | 13% | 66% | 0.737 |
| 0.60 | 80% | 16% | 71% | 0.755 |
| **0.65** | 77% | 18% | 77% | 0.770 |
| 0.70 | 75% | 22% | 80% | 0.777 |
| 0.75 | 72% | 26% | 82% | 0.770 |
| 0.80 | 70% | 29% | 88% | 0.787 |
| 0.85 | 65% | 33% | 88% | 0.765 |
| 0.90 | 61% | 38% | 95% | 0.779 |

**Ngưỡng chọn: 0.65** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 15% câu hợp lệ bị hỏi lại; trên `oos.txt`: 77% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
