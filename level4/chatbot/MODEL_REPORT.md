# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-18 17:10. Seed = 42.

## Dữ liệu và cách đánh giá

- 15 intent, 291 câu mẫu (đã bỏ trùng), chia **train 232 / test 59** (80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). 30 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.654 | 0.644 | 0.636 | 14.7 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.761 | 0.864 | 0.871 | 16.6 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.807 | 0.949 | 0.951 | 16.7 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.822 | 0.949 | 0.951 | 7.7 |
| **mlp_h128_lr5e-3_d0.5** ✅ | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.829 | 0.949 | 0.951 | 7.4 |
| mlp_h256_lr1e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.816 | 0.949 | 0.951 | 10.7 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.819 | 0.932 | 0.934 | 10.3 |

**Model được chọn: `mlp_h128_lr5e-3_d0.5`** (macro-F1 CV cao nhất). Accuracy trên test: **94.9%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h128_lr5e-3_d0.5`.

> Tập test chỉ có 59 câu, mỗi câu sai làm accuracy giảm 1.7%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 0.83 | 1.00 | 0.91 | 5 |
| luong_thuong | 1.00 | 1.00 | 1.00 | 4 |
| gio_lam_viec | 1.00 | 1.00 | 1.00 | 5 |
| wifi | 1.00 | 1.00 | 1.00 | 4 |
| cham_cong | 1.00 | 0.80 | 0.89 | 5 |
| bao_hiem | 1.00 | 1.00 | 1.00 | 4 |
| dong_phuc | 1.00 | 1.00 | 1.00 | 4 |
| phong_hop | 1.00 | 1.00 | 1.00 | 4 |
| tang_ca | 1.00 | 0.75 | 0.86 | 4 |
| lien_he_hr | 1.00 | 1.00 | 1.00 | 3 |
| tuyen_dung | 1.00 | 1.00 | 1.00 | 3 |
| chao_hoi | 0.75 | 1.00 | 0.86 | 3 |
| tam_biet | 1.00 | 0.75 | 0.86 | 4 |
| gui_xe | 1.00 | 1.00 | 1.00 | 3 |
| hoi_tham | 0.80 | 1.00 | 0.89 | 4 |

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
| mlp_h64_lr1e-3_d0.2 | 120 | 0.584 | 0.584 | 0.0260 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 106 | 0.463 | 0.496 | 0.0133 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr1e-3_d0.5 | 120 | 0.537 | 0.537 | 0.0146 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 118 | 0.475 | 0.489 | 0.0058 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 83% | 0% | 0% | 0.414 |
| 0.15 | 83% | 0% | 3% | 0.430 |
| 0.20 | 83% | 0% | 3% | 0.430 |
| 0.25 | 83% | 1% | 7% | 0.447 |
| 0.30 | 82% | 2% | 20% | 0.512 |
| 0.35 | 82% | 5% | 23% | 0.526 |
| 0.40 | 80% | 7% | 30% | 0.551 |
| 0.45 | 80% | 9% | 40% | 0.599 |
| 0.50 | 79% | 10% | 40% | 0.594 |
| **0.55** | 76% | 14% | 53% | 0.646 |
| 0.60 | 73% | 19% | 53% | 0.631 |
| 0.65 | 71% | 22% | 57% | 0.639 |
| 0.70 | 69% | 24% | 63% | 0.664 |
| 0.75 | 66% | 28% | 63% | 0.649 |
| 0.80 | 66% | 29% | 63% | 0.644 |
| 0.85 | 62% | 33% | 70% | 0.662 |
| 0.90 | 59% | 38% | 73% | 0.664 |

**Ngưỡng chọn: 0.55** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 7% câu hợp lệ bị hỏi lại; trên `oos.txt`: 53% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
