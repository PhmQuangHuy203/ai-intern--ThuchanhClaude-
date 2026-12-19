# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-19 10:42. Seed = 42.

## Dữ liệu và cách đánh giá

- 19 intent, 682 câu mẫu (đã bỏ trùng), chia **train 545 / test 137** (80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). 56 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.788 | 0.869 | 0.872 | 19.1 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.828 | 0.876 | 0.875 | 21.9 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.867 | 0.898 | 0.893 | 22.2 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.877 | 0.912 | 0.909 | 15.2 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.867 | 0.898 | 0.897 | 16.9 |
| **mlp_h256_lr1e-3_d0.5** ✅ | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.883 | 0.920 | 0.913 | 31.7 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.857 | 0.883 | 0.874 | 31.0 |

**Model được chọn: `mlp_h256_lr1e-3_d0.5`** (macro-F1 CV cao nhất). Accuracy trên test: **92.0%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h256_lr1e-3_d0.5`.

> Tập test chỉ có 137 câu, mỗi câu sai làm accuracy giảm 0.7%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 1.00 | 0.89 | 0.94 | 9 |
| luong_thuong | 1.00 | 0.71 | 0.83 | 7 |
| gio_lam_viec | 0.80 | 1.00 | 0.89 | 8 |
| wifi | 1.00 | 1.00 | 1.00 | 7 |
| cham_cong | 0.88 | 1.00 | 0.93 | 7 |
| bao_hiem | 1.00 | 1.00 | 1.00 | 7 |
| dong_phuc | 1.00 | 0.86 | 0.92 | 7 |
| phong_hop | 1.00 | 1.00 | 1.00 | 7 |
| tang_ca | 0.86 | 1.00 | 0.92 | 6 |
| lien_he_hr | 1.00 | 0.83 | 0.91 | 6 |
| tuyen_dung | 0.80 | 0.67 | 0.73 | 6 |
| chao_hoi | 1.00 | 1.00 | 1.00 | 7 |
| tam_biet | 1.00 | 0.67 | 0.80 | 6 |
| gui_xe | 0.88 | 1.00 | 0.93 | 7 |
| dia_chi | 0.86 | 0.86 | 0.86 | 7 |
| hoi_tham | 0.75 | 1.00 | 0.86 | 6 |
| ho_tro_it | 0.90 | 1.00 | 0.95 | 9 |
| phan_nan | 1.00 | 0.86 | 0.92 | 7 |
| gioi_thieu | 0.92 | 1.00 | 0.96 | 11 |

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
| mlp_h64_lr1e-3_d0.2 | 119 | 0.512 | 0.517 | 0.0227 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 80 | 0.464 | 0.536 | 0.0167 | val loss tăng lại 16% sau epoch 80: bắt đầu overfit |
| mlp_h256_lr1e-3_d0.5 | 92 | 0.462 | 0.471 | 0.0179 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 96 | 0.417 | 0.470 | 0.0091 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 88% | 0% | 0% | 0.441 |
| 0.15 | 88% | 0% | 4% | 0.459 |
| 0.20 | 88% | 0% | 9% | 0.486 |
| 0.25 | 88% | 1% | 16% | 0.521 |
| 0.30 | 88% | 2% | 36% | 0.618 |
| 0.35 | 88% | 3% | 46% | 0.670 |
| 0.40 | 87% | 5% | 48% | 0.675 |
| 0.45 | 86% | 7% | 48% | 0.669 |
| 0.50 | 84% | 9% | 57% | 0.708 |
| 0.55 | 82% | 13% | 68% | 0.751 |
| 0.60 | 81% | 14% | 71% | 0.763 |
| **0.65** | 79% | 17% | 77% | 0.779 |
| 0.70 | 77% | 20% | 79% | 0.777 |
| 0.75 | 74% | 23% | 86% | 0.799 |
| 0.80 | 70% | 29% | 88% | 0.786 |
| 0.85 | 66% | 33% | 88% | 0.765 |
| 0.90 | 62% | 37% | 89% | 0.758 |

**Ngưỡng chọn: 0.65** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 11% câu hợp lệ bị hỏi lại; trên `oos.txt`: 77% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
