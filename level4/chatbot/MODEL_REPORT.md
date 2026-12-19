# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-19 08:46. Seed = 42.

## Dữ liệu và cách đánh giá

- 18 intent, 630 câu mẫu (đã bỏ trùng), chia **train 504 / test 126** (80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). 60 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.813 | 0.825 | 0.820 | 22.7 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.856 | 0.905 | 0.901 | 21.9 |
| baseline_char_noaccent | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.885 | 0.889 | 0.886 | 23.6 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.884 | 0.897 | 0.893 | 14.9 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.876 | 0.905 | 0.902 | 16.3 |
| **mlp_h256_lr1e-3_d0.5** ✅ | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.889 | 0.889 | 0.886 | 29.3 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.866 | 0.889 | 0.883 | 28.9 |

**Model được chọn: `mlp_h256_lr1e-3_d0.5`** (macro-F1 CV cao nhất). Accuracy trên test: **88.9%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h256_lr1e-3_d0.5`.

> Tập test chỉ có 126 câu, mỗi câu sai làm accuracy giảm 0.8%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 1.00 | 1.00 | 1.00 | 8 |
| luong_thuong | 0.71 | 0.71 | 0.71 | 7 |
| gio_lam_viec | 1.00 | 0.88 | 0.93 | 8 |
| wifi | 1.00 | 0.86 | 0.92 | 7 |
| cham_cong | 1.00 | 0.88 | 0.93 | 8 |
| bao_hiem | 1.00 | 0.83 | 0.91 | 6 |
| dong_phuc | 0.75 | 0.86 | 0.80 | 7 |
| phong_hop | 1.00 | 1.00 | 1.00 | 7 |
| tang_ca | 0.78 | 1.00 | 0.88 | 7 |
| lien_he_hr | 1.00 | 0.86 | 0.92 | 7 |
| tuyen_dung | 0.71 | 0.83 | 0.77 | 6 |
| chao_hoi | 0.75 | 1.00 | 0.86 | 6 |
| tam_biet | 1.00 | 0.67 | 0.80 | 6 |
| gui_xe | 0.88 | 1.00 | 0.93 | 7 |
| dia_chi | 0.83 | 0.83 | 0.83 | 6 |
| hoi_tham | 1.00 | 1.00 | 1.00 | 7 |
| ho_tro_it | 0.89 | 0.89 | 0.89 | 9 |
| phan_nan | 0.86 | 0.86 | 0.86 | 7 |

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
| mlp_h64_lr1e-3_d0.2 | 117 | 0.473 | 0.475 | 0.0217 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 88 | 0.444 | 0.505 | 0.0173 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr1e-3_d0.5 | 87 | 0.443 | 0.447 | 0.0155 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 71 | 0.423 | 0.454 | 0.0085 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 89% | 0% | 0% | 0.444 |
| 0.15 | 89% | 0% | 0% | 0.444 |
| 0.20 | 89% | 0% | 12% | 0.503 |
| 0.25 | 89% | 1% | 20% | 0.543 |
| 0.30 | 88% | 1% | 35% | 0.616 |
| 0.35 | 88% | 3% | 42% | 0.646 |
| 0.40 | 86% | 6% | 48% | 0.673 |
| 0.45 | 85% | 9% | 52% | 0.684 |
| 0.50 | 84% | 11% | 62% | 0.730 |
| 0.55 | 82% | 14% | 68% | 0.752 |
| 0.60 | 80% | 16% | 70% | 0.751 |
| 0.65 | 79% | 18% | 75% | 0.771 |
| **0.70** | 77% | 20% | 78% | 0.778 |
| 0.75 | 74% | 24% | 83% | 0.789 |
| 0.80 | 72% | 27% | 87% | 0.793 |
| 0.85 | 68% | 31% | 90% | 0.791 |
| 0.90 | 63% | 36% | 93% | 0.784 |

**Ngưỡng chọn: 0.70** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 18% câu hợp lệ bị hỏi lại; trên `oos.txt`: 78% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
