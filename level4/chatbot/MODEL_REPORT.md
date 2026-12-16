# MODEL_REPORT – Chatbot nội bộ (phân loại intent)

Sinh tự động bởi `train.py` lúc 2026-12-16 15:04. Seed = 42.

## Dữ liệu và cách đánh giá

- 15 intent, 276 câu mẫu (đã bỏ trùng), chia **train 220 / test 56** (80/20, stratify). 30 câu ngoài phạm vi (`data/oos.txt`) không dùng để train.
- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV 5-fold **trong tập train**.
- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.
- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.

## So sánh model và cấu hình

| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |
|---|---|---:|---:|---:|---:|
| baseline_word | TF-IDF `word` + LogisticRegression (C=10.0) | 0.676 | 0.804 | 0.797 | 14.9 |
| baseline_char | TF-IDF `char` + LogisticRegression (C=10.0) | 0.797 | 0.875 | 0.880 | 15.2 |
| **baseline_char_noaccent** ✅ | TF-IDF `char_noaccent` + LogisticRegression (C=10.0) | 0.847 | 0.911 | 0.912 | 15.3 |
| mlp_h64_lr1e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=64, lr=0.001, dropout=0.2, 120 epoch | 0.838 | 0.929 | 0.928 | 7.6 |
| mlp_h128_lr5e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=128, lr=0.005, dropout=0.5, 120 epoch | 0.817 | 0.929 | 0.927 | 7.6 |
| mlp_h256_lr1e-3_d0.5 | TF-IDF `char_noaccent` + MLP H=256, lr=0.001, dropout=0.5, 120 epoch | 0.845 | 0.911 | 0.912 | 9.8 |
| mlp_h256_lr5e-3_d0.2 | TF-IDF `char_noaccent` + MLP H=256, lr=0.005, dropout=0.2, 120 epoch | 0.830 | 0.911 | 0.912 | 9.4 |

**Model được chọn: `baseline_char_noaccent`** (macro-F1 CV cao nhất). Accuracy trên test: **91.1%** (mục tiêu ≥ 85%). Baseline tốt nhất: `baseline_char_noaccent`; MLP tốt nhất: `mlp_h256_lr1e-3_d0.5`.

> Tập test chỉ có 56 câu, mỗi câu sai làm accuracy giảm 1.8%. Vì vậy CV trên train là thước đo ổn định hơn để so sánh các model với nhau.

## Kết quả từng intent của model được chọn (tập test)

| Intent | Precision | Recall | F1 | Số câu |
|---|---:|---:|---:|---:|
| nghi_phep | 1.00 | 0.75 | 0.86 | 4 |
| luong_thuong | 1.00 | 1.00 | 1.00 | 3 |
| gio_lam_viec | 0.60 | 0.75 | 0.67 | 4 |
| wifi | 1.00 | 1.00 | 1.00 | 4 |
| cham_cong | 1.00 | 0.75 | 0.86 | 4 |
| bao_hiem | 1.00 | 1.00 | 1.00 | 3 |
| dong_phuc | 1.00 | 1.00 | 1.00 | 4 |
| phong_hop | 0.80 | 1.00 | 0.89 | 4 |
| tang_ca | 1.00 | 1.00 | 1.00 | 4 |
| lien_he_hr | 0.75 | 1.00 | 0.86 | 3 |
| tuyen_dung | 1.00 | 0.67 | 0.80 | 3 |
| chao_hoi | 1.00 | 1.00 | 1.00 | 4 |
| tam_biet | 1.00 | 1.00 | 1.00 | 4 |
| gui_xe | 1.00 | 1.00 | 1.00 | 4 |
| hoi_tham | 0.75 | 0.75 | 0.75 | 4 |

## Confusion matrix (tập test)

Model được chọn (`baseline_char_noaccent`):

![confusion best](reports/confusion_best.png)

Confusion matrix của mọi ứng viên nằm trong `reports/confusion_<tên>.png`.

## Loss curve của MLP

Mỗi cấu hình được fit thêm một lần trên 80% tập train; loss validation đo trên 20% train còn lại (không phải tập test).

| Cấu hình | Epoch có val loss nhỏ nhất | Val loss nhỏ nhất | Val loss cuối | Train loss cuối | Nhận xét |
|---|---:|---:|---:|---:|---|
| mlp_h64_lr1e-3_d0.2 | 116 | 0.473 | 0.474 | 0.0259 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h128_lr5e-3_d0.5 | 25 | 0.411 | 0.428 | 0.0119 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr1e-3_d0.5 | 109 | 0.476 | 0.482 | 0.0156 | val loss ổn định, chưa thấy overfit rõ |
| mlp_h256_lr5e-3_d0.2 | 20 | 0.472 | 0.513 | 0.0054 | val loss ổn định, chưa thấy overfit rõ |

![loss mlp_h64_lr1e-3_d0.2](reports/loss_mlp_h64_lr1e-3_d0.2.png)
![loss mlp_h128_lr5e-3_d0.5](reports/loss_mlp_h128_lr5e-3_d0.5.png)
![loss mlp_h256_lr1e-3_d0.5](reports/loss_mlp_h256_lr1e-3_d0.5.png)
![loss mlp_h256_lr5e-3_d0.2](reports/loss_mlp_h256_lr5e-3_d0.2.png)

## Ngưỡng hỏi lại

Nếu xác suất cao nhất < ngưỡng, bot trả lời "Mình chưa hiểu, bạn nói rõ hơn được không?" và ghi câu vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất không quá 0.02, để bot ít hỏi lại câu hợp lệ.

| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |
|---:|---:|---:|---:|---:|
| 0.10 | 85% | 0% | 0% | 0.425 |
| 0.15 | 85% | 1% | 17% | 0.506 |
| 0.20 | 81% | 6% | 37% | 0.590 |
| 0.25 | 78% | 11% | 53% | 0.658 |
| 0.30 | 75% | 18% | 67% | 0.711 |
| **0.35** | 70% | 27% | 77% | 0.731 |
| 0.40 | 64% | 33% | 80% | 0.720 |
| 0.45 | 61% | 36% | 83% | 0.723 |
| 0.50 | 54% | 45% | 87% | 0.704 |
| 0.55 | 49% | 50% | 97% | 0.727 |
| 0.60 | 43% | 56% | 97% | 0.697 |
| 0.65 | 38% | 61% | 100% | 0.691 |
| 0.70 | 29% | 71% | 100% | 0.643 |
| 0.75 | 21% | 79% | 100% | 0.607 |
| 0.80 | 16% | 84% | 100% | 0.582 |
| 0.85 | 10% | 90% | 100% | 0.552 |
| 0.90 | 6% | 94% | 100% | 0.532 |

**Ngưỡng chọn: 0.35** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường `THRESHOLD`). Ở ngưỡng này, trên tập test: 18% câu hợp lệ bị hỏi lại; trên `oos.txt`: 77% câu ngoài phạm vi được hỏi lại.

> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).
