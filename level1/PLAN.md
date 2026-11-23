# Kế hoạch khảo sát dự án `itsdangerous`

## Context
`itsdangerous` (Pallets) là thư viện Python thuần, không phụ thuộc runtime, dùng để ký dữ liệu gửi qua môi trường không tin cậy (cookie, URL, token) và xác minh khi nhận lại. Repo nhỏ (~1.000 dòng source, ~480 dòng test), nên khảo sát có thể đọc trực tiếp toàn bộ. Mục tiêu: nắm kiến trúc, hợp đồng API, cơ chế bảo mật, chất lượng test và quy trình build/CI. Khảo sát chỉ đọc, không sửa code.

## Các bước khảo sát (theo thứ tự)

1. **Bối cảnh & metadata** — `README.md`, `pyproject.toml` (deps, groups, `[tool.tox]`, ruff/mypy/pytest config), `CHANGES.rst` (lịch sử & các thay đổi hành vi gần đây), `docs/concepts.rst`.
2. **Lớp thấp: mã hoá & lỗi** — `encoding.py` (54 dòng: `want_bytes`, base64 helpers), `exc.py` (106 dòng: cây `BadData` → `BadSignature` → `BadTimeSignature` → `SignatureExpired`; `BadHeader`, `BadPayload`), `_json.py`, `__init__.py` (danh sách API công khai).
3. **Lớp Signer** — `signer.py` (266 dòng): `derive_key()` với 4 chế độ (`concat`, `django-concat`, `hmac`, `none`), `SigningAlgorithm`/`HMACAlgorithm`/`NoneAlgorithm`, so sánh hằng thời gian, xoay khoá (`secret_key` dạng list), mặc định SHA-1.
4. **Lớp Timed** — `timed.py` (228 dòng): `TimestampSigner.unsign(max_age)`, xử lý timestamp, `TimedSerializer`.
5. **Lớp Serializer** — `serializer.py` (404 dòng): `dumps/loads`, `make_signer`, `iter_unsigners` + `fallback_signers`, phân biệt `BadSignature` vs `BadPayload`.
6. **URL-safe** — `url_safe.py` (83 dòng): nén zlib (tiền tố `.`), base64 URL-safe, mixin.
7. **Test** — đọc 5 file trong `tests/test_itsdangerous/` để xem độ phủ: xoay khoá, fallback signers, hết hạn (freezegun), payload hỏng. Ghi nhận khoảng trống nếu có.
8. **Công cụ & CI** — `.github/workflows/{tests,pre-commit,publish,lock}.yaml`, `.pre-commit-config.yaml`, `docs/` (Sphinx, `-W`).
9. **Chạy thử baseline (read-only về mã nguồn)** — `uv sync`, `uv run pytest`, `uv run tox run -e typing`, `uv run tox run -e style`; ghi lại kết quả pass/fail. (Lưu ý: `uv sync` tạo `.venv`, cần bạn đồng ý khi thoát plan mode.)

## Sản phẩm đầu ra
Một báo cáo ngắn gồm: sơ đồ 3 lớp và luồng `dumps → sign → loads → unsign`; bảng API công khai; điểm cần chú ý về bảo mật (SHA-1 mặc định, `none` algorithm/derivation, xử lý timestamp); độ phủ test & khoảng trống; kết quả baseline test/typing/style; các câu hỏi hoặc rủi ro phát hiện.

## Kiểm chứng
- Mọi nhận định trích dẫn `file:line`.
- Baseline: `uv run pytest` xanh; `typing` và `style` không lỗi (hoặc ghi rõ lỗi có sẵn).
- Không có thay đổi nào trong `git status` ngoài `CLAUDE.md` chưa theo dõi sẵn có.
