FROM python:3.11-slim
## Dùng để chọn image gốc là Python 3.11, bản slim (Debian rút gọn). Vì bản slim nhẹ hơn nhiều so với python:3.11 đầy đủ nên build và tải nhanh hơn.
## Dự án chỉ dùng thư viện có sẵn bản cài đặt sẵn (pandas, matplotlib…), không cần trình biên dịch C, nên không phải dùng bản đầy đủ.

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLCONFIGDIR=/tmp/matplotlib
## Không tạo file .pyc, in log ra ngay (không đệm), pip không giữ cache để image nhẹ hơn,
## matplotlib ghi cache vào /tmp vì user thường không có quyền ghi vào thư mục home mặc định.

WORKDIR /app
## Làm gì: tạo thư mục /app nếu chưa có và chuyển vào đó. Mọi lệnh COPY, RUN, CMD sau đó đều chạy trong /app.
## Vì sao: để không phải viết đường dẫn tuyệt đối khắp nơi. Nó cũng khớp với volume ./output:/app/output trong docker-compose.yml và với OUTPUT_DIR mặc định là output.

# Cài thư viện trước, copy code sau: sửa code không làm cài lại thư viện (tận dụng cache)
COPY requirements.txt .
## Làm gì: chỉ copy danh sách thư viện vào image, chưa copy code.
RUN pip install -r requirements.txt

# Chạy bằng user thường, không phải root
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/output \
    && chown appuser:appuser /app/output

# Copy toàn bộ code (trừ những gì .dockerignore loại bỏ), giao quyền sở hữu cho appuser
COPY --chown=appuser:appuser . .
USER appuser

CMD ["python", "main.py", "schedule", "--run-now"]
