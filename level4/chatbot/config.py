"""Cấu hình chung cho chatbot: đường dẫn, seed, ngưỡng tin cậy.

Các giá trị có thể ghi đè bằng biến môi trường (ví dụ trong compose.yaml).
"""
from __future__ import annotations

import os
from datetime import time, timedelta, timezone
from pathlib import Path

# Thư mục gốc của dự án (nơi chứa file này)
BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
INTENTS_PATH = DATA_DIR / "intents.json"
OOS_PATH = DATA_DIR / "oos.txt"  # câu ngoài phạm vi, chỉ dùng để đánh giá việc "hỏi lại"

MODELS_DIR = BASE_DIR / "models"
REPORTS_DIR = BASE_DIR / "reports"
LOGS_DIR = BASE_DIR / "logs"
UNKNOWN_LOG = LOGS_DIR / "unknown.csv"
# Mật khẩu tab Quản trị trong app.py; để trống thì tab bị khóa
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

# ---- Chấm công (cham_cong.py) ----
# Danh sách nhân viên {mã: {"ten", "pin" (đã băm)}}; git-ignore vì là dữ liệu nhân sự
NHAN_VIEN_PATH = DATA_DIR / "nhan_vien.json"
# Các lượt vào ca / tan ca, chỉ ghi thêm
CHAM_CONG_LOG = LOGS_DIR / "cham_cong.csv"
# Giờ chuẩn (khớp intent gio_lam_viec): dùng để tính đi muộn, về sớm, trừ giờ nghỉ trưa
GIO_VAO_CA = time(8, 30)
GIO_TAN_CA = time(17, 30)
NGHI_TRUA = (time(12, 0), time(13, 0))
# Giờ Việt Nam (UTC+7, không đổi giờ mùa hè). Container chạy giờ UTC nên phải đổi khi hiển thị giờ.
GIO_VN = timezone(timedelta(hours=7), "ICT")
THU = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")

# ---- Xin nghỉ (xin_nghi.py) ----
# Đơn nghỉ phép / nghỉ không lương / xin đến muộn và trạng thái duyệt
XIN_NGHI_PATH = LOGS_DIR / "xin_nghi.json"
# Khớp intent nghi_phep: 12 ngày phép năm, gửi đơn trước ít nhất 3 ngày làm việc
NGAY_PHEP_NAM = 12
BAO_TRUOC_NGAY = 3

# ---- Phòng họp (phong_hop.py) ----
# Danh sách phòng (tên, sức chứa, thiết bị): sửa file này để thêm / đổi phòng, app đọc lại mỗi lần dùng
PHONG_HOP_PATH = DATA_DIR / "phong_hop.json"
# Các lượt đặt phòng
DAT_PHONG_PATH = LOGS_DIR / "dat_phong.json"
GIO_PHONG_HOP = (time(8, 0), time(18, 0))  # khung giờ cho đặt phòng
DAT_PHONG_TRUOC_NGAY = 30                  # đặt trước xa nhất (ngày)
HOP_PHUT = (15, 240)                       # một lượt đặt ngắn nhất / dài nhất (phút)

# ---- Công việc (cong_viec.py) ----
CONG_VIEC_PATH = LOGS_DIR / "cong_viec.json"

# Cố định seed để lần chạy nào cũng chia dữ liệu và train giống nhau
SEED = int(os.getenv("SEED", "42"))
# Tỷ lệ tập test (đề bài: 80/20)
TEST_SIZE = float(os.getenv("TEST_SIZE", "0.2"))
# Dưới ngưỡng này bot hỏi lại thay vì trả lời.
# train.py chọn ngưỡng (CV trên train + oos.txt) và ghi vào models/best.json; 0.6 chỉ là mặc định
# khi chưa train. Đặt biến môi trường THRESHOLD để ghi đè ngưỡng trong best.json.
DEFAULT_THRESHOLD = 0.6
THRESHOLD_OVERRIDE = os.getenv("THRESHOLD")
THRESHOLD = float(THRESHOLD_OVERRIDE or DEFAULT_THRESHOLD)

# Số fold cross-validation trên tập train (dùng để chọn model và ngưỡng)
CV_FOLDS = 5

BEST_PATH = MODELS_DIR / "best.json"
# Nơi ghi MODEL_REPORT.md; service `train` trong compose đổi sang reports/ (thư mục được mount)
MODEL_REPORT_PATH = Path(os.getenv("MODEL_REPORT_PATH", str(BASE_DIR / "MODEL_REPORT.md")))

# Yêu cầu tối thiểu của dữ liệu theo đề bài
MIN_INTENTS = 10
MIN_PATTERNS = 15
MIN_RESPONSES = 2
MAX_RESPONSES = 3
