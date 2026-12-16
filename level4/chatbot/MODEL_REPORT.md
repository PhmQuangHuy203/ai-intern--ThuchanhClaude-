# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-16 11:04. Seed = 42.

## Dữ liệu và cách đánh giá

- 14 intent, 258 câu mẫu (đã bỏ trùng), chia **train 206 / test 52** (80/20, stratify). 30 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.672 | 0.731 | 0.715 | 13.0 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.762 | 0.808 | 0.767 | 14.3 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.857 | 0.885 | 0.874 | 13.7 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.867 | 0.885 | 0.874 | 7.6 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.862 | 0.904 | 0.890 | 6.4 |
| mlp_h256_lr1e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.858 | 0.885 | 0.874 | 9.7 |
| **mlp_h256_lr5e-3_d0.2** ✅ | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.877 | 0.885 | 0.874 | 8.8 |

**Model được chọn: `mlp_h256_lr5e-3_d0.2`** (macro-F1 CV cao nhất). Accuracy trên test: **88.5%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h256_lr5e-3_d0.2`.

> Tập test chỉ có 52 câu, mỗi câu sai làm accuracy giảm 1.9%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 0.80 | 1.00 | 0.89 | 4 |
| luong_thuong | 0.80 | 1.00 | 0.89 | 4 |
| gio_lam_viec | 0.60 | 0.75 | 0.67 | 4 |
| wifi | 1.00 | 0.75 | 0.86 | 4 |
| cham_cong | 1.00 | 1.00 | 1.00 | 4 |
| bao_hiem | 1.00 | 1.00 | 1.00 | 4 |
| dong_phuc | 1.00 | 1.00 | 1.00 | 4 |
| phong_hop | 1.00 | 1.00 | 1.00 | 3 |
| tang_ca | 1.00 | 0.75 | 0.86 | 4 |
| lien_he_hr | 0.75 | 1.00 | 0.86 | 3 |
| tuyen_dung | 1.00 | 0.33 | 0.50 | 3 |
| chao_hoi | 0.75 | 1.00 | 0.86 | 3 |
| tam_biet | 1.00 | 0.75 | 0.86 | 4 |
| gui_xe | 1.00 | 1.00 | 1.00 | 4 |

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
| mlp_h64_lr1e-3_d0.2 | 120 | 0.368 | 0.368 | 0.0272 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 48 | 0.289 | 0.313 | 0.0115 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr1e-3_d0.5 | 92 | 0.319 | 0.330 | 0.0132 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 78 | 0.307 | 0.334 | 0.0062 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 88% | 0% | 0% | 0.439 |
| 0.15 | 88% | 0% | 0% | 0.439 |
| 0.20 | 87% | 1% | 0% | 0.437 |
| 0.25 | 87% | 1% | 27% | 0.570 |
| 0.30 | 86% | 2% | 37% | 0.615 |
| 0.35 | 85% | 3% | 43% | 0.641 |
| 0.40 | 85% | 5% | 57% | 0.708 |
| 0.45 | 85% | 5% | 70% | 0.775 |
| 0.50 | 84% | 7% | 77% | 0.806 |
| 0.55 | 83% | 9% | 77% | 0.801 |
| **0.60** | 83% | 11% | 87% | 0.846 |
| 0.65 | 81% | 15% | 87% | 0.839 |
| 0.70 | 80% | 17% | 87% | 0.831 |
| 0.75 | 78% | 19% | 87% | 0.824 |
| 0.80 | 75% | 22% | 90% | 0.826 |
| 0.85 | 72% | 27% | 93% | 0.826 |
| 0.90 | 65% | 34% | 93% | 0.792 |

**Ngưỡng chọn: 0.60** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 8% câu hợp lệ bị hỏi lại; trên `oos.txt`: 87% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
