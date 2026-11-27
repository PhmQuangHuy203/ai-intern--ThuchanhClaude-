# auto_report – Báo cáo thời tiết tự động hằng ngày

Mỗi ngày lấy dữ liệu thời tiết theo ngày từ API Open-Meteo (miễn phí, không cần khóa), làm sạch, phân tích và xuất ra file Excel kèm biểu đồ. Mặc định cho Hà Nội, 30 ngày gần nhất.

## Cấu trúc

| File | Bước | Việc làm |
|---|---|---|
| `fetch.py` | 1. Thu thập | Gọi API, thử lại tối đa 3 lần khi lỗi mạng / HTTP / dữ liệu sai, rồi báo `FetchError`. |
| `clean.py` | 2. Làm sạch | Đổi tên cột, ép kiểu, bỏ ngày trùng, nội suy nhiệt độ thiếu, mưa thiếu = 0, lưu `output/history.csv`. |
| `analyze.py` | 3. Phân tích | Giá trị hôm nay, hôm qua, % thay đổi, trung bình, giá trị bất thường (lệch quá 2 độ lệch chuẩn). |
| `report.py` | 4. Xuất báo cáo | Biểu đồ PNG và file Excel 3 sheet: `Tóm tắt` (kèm biểu đồ), `Dữ liệu`, `Bất thường`. |
| `main.py` | 5–6. Lịch chạy, CLI | `run` chạy một lần, `schedule` chạy mỗi ngày; log ra màn hình và `output/logs/auto_report.log`. |
| `tests/` | 7. Kiểm thử | 20 test pytest; API được giả lập nên test không cần mạng. |

## Chạy bằng Docker (cách mentor chấm)

```bash
cd level2/auto_report
docker compose up --build        # chạy ngay một báo cáo, sau đó mỗi ngày lúc 08:00
docker compose run --rm report pytest -q
docker compose run --rm report python main.py run --date 2026-11-11
docker compose down
```

Kết quả nằm trong `./output/`: `report_YYYY-MM-DD.xlsx`, `chart_YYYY-MM-DD.png`, `history.csv`, `logs/auto_report.log`.

## Cấu hình

Không bắt buộc. Muốn đổi thì chép `.env.example` thành `.env` rồi sửa:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `CITY` | Hà Nội | Tên hiển thị trên báo cáo |
| `LATITUDE`, `LONGITUDE` | 21.0285, 105.8542 | Tọa độ lấy dữ liệu |
| `API_URL` | Open-Meteo forecast | Địa chỉ API |
| `DAYS` | 30 | Số ngày dùng để phân tích |
| `REPORT_TIME` | 08:00 | Giờ chạy hằng ngày |
| `TZ` | Asia/Ho_Chi_Minh | Múi giờ |

`.env` không được đưa vào git hay vào image (đã chặn trong `.gitignore` và `.dockerignore`).

## Khi API lỗi hoặc mất mạng

Chương trình không sập. Nó ghi cảnh báo cho từng lần thử lại, rồi dùng dữ liệu đã lưu trong `history.csv` để vẫn tạo báo cáo. Nếu chưa từng có lịch sử, nó ghi lỗi rõ ràng vào log và thoát với mã 1. Thử bằng cách đặt `API_URL` sai trong `.env`.

## Giới hạn

- Open-Meteo forecast chỉ có dữ liệu gần đây (khoảng 3 tháng trước đến nay); ngày cũ hơn cần API lưu trữ `archive-api.open-meteo.com`.
- Lượng mưa thường có nhiều ngày bằng 0 và vài ngày mưa lớn, nên quy tắc 2 độ lệch chuẩn hay đánh dấu ngày mưa to là bất thường.
