---
name: train-eval
description: Train lại chatbot nội bộ (baseline TF-IDF + LogisticRegression và các cấu hình MLP PyTorch), chọn model, chọn ngưỡng hỏi lại, rồi tóm tắt kết quả bằng tiếng Việt. Dùng khi người dùng gõ /train-eval, hoặc hỏi "train lại model", "model hiện tại đạt bao nhiêu", "so sánh baseline với MLP", "sau khi sửa intents.json thì kết quả thế nào".
---

# Train và đánh giá chatbot

Làm việc trong thư mục `level4/chatbot`. Mọi lệnh Python chạy trong container, không chạy python trực tiếp trên máy.

## 1. Train

```
docker compose run --rm train
```

Lệnh chạy khoảng 2–3 phút. Service `train` dùng code nằm trong image, nên nếu code `.py` vừa được sửa thì chạy `docker compose build` trước. Sửa riêng `data/` thì không cần build lại vì `data/` được mount.

Nếu Docker báo không kết nối được (`failed to connect to the docker API`), dừng lại và nhắc người dùng bật Docker Desktop.

## 2. Kiểm tra file sinh ra

Phải có đủ các file sau. Thiếu file nào thì coi là lỗi, chuyển sang bước 4.

- `models/best.json`, `models/baseline.joblib`, `models/mlp.pt`, `models/mlp.json`, `models/mlp_vectorizer.joblib`
- `reports/metrics.json`, `reports/MODEL_REPORT.md`, `reports/confusion_best.png`, `reports/loss_mlp_*.png`

## 3. Đọc kết quả và tóm tắt

Đọc `reports/metrics.json`. Các khóa cần dùng: `best` (tên model, ngưỡng), `models.<tên>.cv_macro_f1`, `models.<tên>.accuracy`, `models.<tên>.macro_f1`, `best_at_threshold.per_intent`, `best_at_threshold.reject_rate_test`, `best_at_threshold.reject_rate_oos`.

Trả lời bằng tiếng Việt, gồm:
1. Model được chọn, macro-F1 CV và accuracy trên test. Ghi rõ đạt hay chưa đạt mục tiêu ≥ 85%.
2. Bảng ngắn so sánh mọi ứng viên: tên, CV macro-F1, test accuracy.
3. Các intent có F1 < 0.9 (nếu có) và bị nhầm sang intent nào (xem `confusion_matrix` theo thứ tự `best.labels`).
4. Ngưỡng hỏi lại, tỷ lệ câu hợp lệ bị hỏi lại trên test và tỷ lệ câu ngoài phạm vi được hỏi lại.
5. Đường dẫn `reports/MODEL_REPORT.md`.

Nhắc người dùng: model được chọn bằng CV trên train, KHÔNG chọn theo điểm test. Nếu muốn cập nhật bản `MODEL_REPORT.md` ở thư mục gốc (bản nộp bài) thì chạy `docker compose run --rm dev python train.py`.

## 4. Khi train lỗi

- Đọc traceback trong output của lệnh.
- Nêu nguyên nhân có thể có, ví dụ: `intents.json` sai định dạng hoặc không qua `validate_intents`, một intent có quá ít câu nên không chia được stratify/CV 5-fold, image cũ chưa build lại sau khi sửa code, hoặc thư mục `models/` không ghi được.
- **Không tự sửa code hay dữ liệu.** Chỉ đề xuất, để người dùng quyết định.
