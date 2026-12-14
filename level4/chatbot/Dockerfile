# Dockerfile multi-stage, một file cho cả 3 mục đích:
#   builder : cài thư viện vào virtualenv /opt/venv (torch bản CPU)
#   runtime : image chạy (service train, app), chỉ copy venv + code, user thường
#   dev     : runtime + pytest, jupyter (service dev, notebook)

# ---------- builder ----------
FROM python:3.11-slim AS builder
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
# torch từ index CPU trước, để dòng torch trong requirements.txt coi như đã thỏa
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.2,<3"
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------- runtime ----------
FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PATH=/opt/venv/bin:$PATH \
    MPLCONFIGDIR=/tmp/matplotlib \
    GRADIO_ANALYTICS_ENABLED=False
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
# Chạy bằng user thường, không phải root
RUN useradd --create-home --uid 1000 appuser
COPY --chown=appuser:appuser . .
# models/ reports/ logs/ bị .dockerignore loại; tạo sẵn để chạy được cả khi không mount
RUN mkdir -p models reports logs && chown appuser:appuser models reports logs
USER appuser
EXPOSE 7860
CMD ["python", "app.py"]

# ---------- dev ----------
FROM runtime AS dev
USER root
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt
USER appuser
CMD ["python", "dataset.py"]
