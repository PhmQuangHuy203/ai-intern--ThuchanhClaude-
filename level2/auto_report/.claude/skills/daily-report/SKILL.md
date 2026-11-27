---
name: daily-report
description: Chạy pipeline báo cáo thời tiết hằng ngày (Hà Nội, dữ liệu Open-Meteo) rồi tóm tắt kết quả bằng tiếng Việt. Dùng khi người dùng gõ /daily-report, hoặc hỏi tự nhiên về thời tiết, nhiệt độ, lượng mưa hay báo cáo của hôm nay hoặc một ngày cụ thể, ví dụ "thời tiết hôm nay thế nào?", "hôm nay có gì bất thường không?", "chạy báo cáo ngày 2026-11-20".
---

# Báo cáo thời tiết hằng ngày

Làm việc trong thư mục `level2/auto_report`. Mọi lệnh Python chạy trong container, không chạy python trực tiếp trên máy.

## 1. Chạy pipeline

- Hôm nay: `docker compose run --rm report python main.py run`
- Ngày cụ thể (nếu người dùng nêu ngày): `docker compose run --rm report python main.py run --date YYYY-MM-DD`

Nếu Docker báo không kết nối được (`failed to connect to the docker API`), dừng lại và nhắc người dùng bật Docker Desktop.

## 2. Kiểm tra kết quả trong log

Đọc khoảng 20 dòng cuối của `output/logs/auto_report.log`.

- Thành công: có dòng `Hoàn tất: output/report_YYYY-MM-DD.xlsx (N giá trị bất thường)`. Lấy đúng tên file từ dòng này. Tên file có thể khác ngày được yêu cầu, vì khi chưa có dữ liệu của ngày đó, pipeline dùng ngày gần nhất trước nó.
- Lỗi: chuyển sang bước 4.

## 3. Đọc file Excel và tóm tắt

File `.xlsx` không đọc trực tiếp được, nên in nội dung ra bằng pandas trong container (thay tên file vừa tìm được ở bước 2):

```
docker compose run --rm report python -c "import pandas as pd; [print('##', n, chr(10), d.to_string()) for n, d in pd.read_excel('output/report_YYYY-MM-DD.xlsx', sheet_name=None, header=None).items()]"
```

File có 3 sheet: `Tóm tắt` (giá trị hôm nay, hôm qua, % thay đổi, trung bình từng chỉ số), `Dữ liệu` và `Bất thường`.

Trả lời bằng **đúng 5 dòng tiếng Việt**:
1. Ngày báo cáo và thành phố.
2. Nhiệt độ cao nhất và thấp nhất hôm nay, kèm % thay đổi so với hôm qua.
3. Lượng mưa hôm nay so với trung bình.
4. Giá trị bất thường: nêu rõ ngày, chỉ số và giá trị. Nếu không có thì ghi "Không có giá trị bất thường".
5. Đường dẫn file Excel và biểu đồ `output/chart_YYYY-MM-DD.png`.

## 4. Khi pipeline lỗi

- Đọc log, tìm dòng `ERROR` và traceback.
- Nêu nguyên nhân có thể có (mất mạng, `API_URL` sai trong `.env`, chưa có `history.csv`, ngày quá cũ so với giới hạn khoảng 3 tháng của Open-Meteo…) và đề xuất cách khắc phục.
- **Không tự sửa code.** Chỉ đề xuất, để người dùng quyết định.
