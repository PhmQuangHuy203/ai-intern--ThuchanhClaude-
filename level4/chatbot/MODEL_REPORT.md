# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-18 17:32. Seed = 42.

## Dữ liệu và cách đánh giá

- 16 intent, 309 câu mẫu (đã bỏ trùng), chia **train 246 / test 63** (80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). 30 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.660 | 0.683 | 0.669 | 17.0 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.778 | 0.794 | 0.780 | 17.6 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.827 | 0.889 | 0.877 | 17.1 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.821 | 0.873 | 0.864 | 8.9 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.846 | 0.873 | 0.868 | 8.1 |
| mlp_h256_lr1e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.828 | 0.857 | 0.846 | 11.4 |
| **mlp_h256_lr5e-3_d0.2** ✅ | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.850 | 0.857 | 0.846 | 11.1 |

**Model được chọn: `mlp_h256_lr5e-3_d0.2`** (macro-F1 CV cao nhất). Accuracy trên test: **85.7%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h256_lr5e-3_d0.2`.

> Tập test chỉ có 63 câu, mỗi câu sai làm accuracy giảm 1.6%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 1.00 | 1.00 | 1.00 | 5 |
| luong_thuong | 1.00 | 0.33 | 0.50 | 3 |
| gio_lam_viec | 0.75 | 0.60 | 0.67 | 5 |
| wifi | 1.00 | 1.00 | 1.00 | 4 |
| cham_cong | 1.00 | 0.80 | 0.89 | 5 |
| bao_hiem | 1.00 | 0.75 | 0.86 | 4 |
| dong_phuc | 1.00 | 1.00 | 1.00 | 3 |
| phong_hop | 1.00 | 1.00 | 1.00 | 4 |
| tang_ca | 0.67 | 1.00 | 0.80 | 4 |
| lien_he_hr | 1.00 | 0.75 | 0.86 | 4 |
| tuyen_dung | 0.60 | 1.00 | 0.75 | 3 |
| chao_hoi | 0.67 | 1.00 | 0.80 | 4 |
| tam_biet | 1.00 | 0.50 | 0.67 | 4 |
| gui_xe | 0.80 | 1.00 | 0.89 | 4 |
| dia_chi | 1.00 | 1.00 | 1.00 | 4 |
| hoi_tham | 0.75 | 1.00 | 0.86 | 3 |

## Confusion matrix (tập test)

Model được chọn (`mlp_h256_lr5e-3_d0.2`):

![confusion best](reports/confusion_best.png)

Baseline tốt nhất (`baseline_char_noaccent`) để so sánh:

![confusion baseline](reports/confusion_baseline_char_noaccent.png)

Confusion matrix của mọi ứng viên nằm trong `reports/confusion_<tên>.png`.

## Loss curve của MLP

Mỗi cấu hình được fit thêm một lần trên 80% tập train; loss validation đo trên 20% train còn lại (không phải tập test).

| Cấu hình | Epoch có val loss nhỏ nhất | Val loss nhỏ nhất | Val loss cuối | Train loss cuối | Nhận xét |
|---|---:|---:|---:|---:|---|
| mlp_h64_lr1e-3_d0.2 | 120 | 0.664 | 0.664 | 0.0329 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 119 | 0.549 | 0.555 | 0.0104 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr1e-3_d0.5 | 120 | 0.617 | 0.617 | 0.0145 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 110 | 0.569 | 0.608 | 0.0057 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 85% | 0% | 0% | 0.425 |
| 0.15 | 85% | 0% | 0% | 0.425 |
| 0.20 | 85% | 0% | 13% | 0.491 |
| 0.25 | 85% | 0% | 20% | 0.525 |
| 0.30 | 84% | 2% | 33% | 0.585 |
| 0.35 | 83% | 4% | 33% | 0.581 |
| **0.40** | 83% | 5% | 53% | 0.679 |
| 0.45 | 81% | 7% | 57% | 0.690 |
| 0.50 | 80% | 11% | 60% | 0.698 |
| 0.55 | 78% | 14% | 60% | 0.690 |
| 0.60 | 74% | 18% | 63% | 0.689 |
| 0.65 | 72% | 21% | 67% | 0.695 |
| 0.70 | 69% | 26% | 70% | 0.693 |
| 0.75 | 67% | 29% | 70% | 0.685 |
| 0.80 | 65% | 31% | 73% | 0.690 |
| 0.85 | 61% | 36% | 73% | 0.674 |
| 0.90 | 55% | 42% | 77% | 0.660 |

**Ngưỡng chọn: 0.40** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 3% câu hợp lệ bị hỏi lại; trên `oos.txt`: 53% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
