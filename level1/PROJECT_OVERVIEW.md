# Báo cáo khảo sát dự án: itsdangerous

Repo khảo sát: `pallets/itsdangerous`, phiên bản `2.3.0.dev`, commit `672971d` (2025-06-14). Mọi nhận định dưới đây được đối chiếu với mã nguồn trong `level1/itsdangerous/`.

## 1. Dự án làm gì

`itsdangerous` giúp **ký dữ liệu** để đưa qua môi trường không đáng tin (cookie, URL, token) rồi **kiểm tra lại** khi dữ liệu quay về. Người nhận không cần lưu trạng thái ở server: chỉ cần chữ ký hợp lệ là biết dữ liệu chưa bị sửa. Lưu ý: dữ liệu chỉ được **ký**, không được mã hóa, nên ai cũng đọc được nội dung.

- Thuần Python, **không có thư viện phụ thuộc khi chạy** (`pyproject.toml` không khai báo `dependencies`), yêu cầu Python `>= 3.10`.
- Mã nguồn: `src/itsdangerous/` gồm 7 module, tổng 1.176 dòng. Test: `tests/test_itsdangerous/`.

## 2. Kiến trúc

Ba lớp, lớp trên bọc lớp dưới:

| Lớp | File | Vai trò |
|---|---|---|
| 1. `Signer` | `signer.py` | Ký chuỗi bytes: `sign(value)` trả về `value + sep + base64(chữ ký)`. `unsign()` kiểm tra chữ ký, sai thì ném `BadSignature`. |
| 2. `TimestampSigner` | `timed.py` | Kế thừa `Signer`, chèn thêm mốc thời gian vào trước khi ký. `unsign(max_age=...)` ném `SignatureExpired` / `BadTimeSignature`. |
| 3. `Serializer` | `serializer.py` | `dumps(obj)` / `loads(s)`: chuyển đối tượng thành chuỗi (mặc định JSON) rồi giao cho một `Signer` ký. `TimedSerializer` (trong `timed.py`) dùng `TimestampSigner` và thêm `max_age`. |

Các file hỗ trợ:
- `url_safe.py`: `URLSafeSerializerMixin`, `URLSafeSerializer`, `URLSafeTimedSerializer`. Nén JSON gọn, có thể nén zlib, dùng base64 an toàn cho URL.
- `encoding.py`: `want_bytes`, `base64_encode`, `base64_decode`, `int_to_bytes`, `bytes_to_int`.
- `exc.py`: cây ngoại lệ gốc `BadData` (`BadSignature` → `BadTimeSignature` → `SignatureExpired`; `BadHeader`; `BadPayload`).
- `__init__.py`: xuất lại toàn bộ tên công khai theo dạng `from .x import Name as Name`.

Điểm thiết kế đáng chú ý:
- **Thuật toán ký thay được:** `Signer` nhận một `SigningAlgorithm` (`HMACAlgorithm` hoặc `NoneAlgorithm`).
- **Dẫn xuất khóa:** khóa ký sinh ra từ `secret_key` + `salt` qua `derive_key()` (các kiểu `concat`, `django-concat`, `hmac`, `none`).
- **Xoay khóa (key rotation):** `secret_key` có thể là danh sách (cũ → mới). Ký bằng khóa mới nhất, kiểm tra thử các khóa còn lại (`verify_signature` duyệt `reversed(self.secret_keys)`).
- **Tương thích ngược:** `Serializer.loads` duyệt `iter_unsigners()` gồm signer chính và các `fallback_signers`, nên dữ liệu ký bằng cấu hình cũ vẫn kiểm tra được.
- `BadPayload` nghĩa là chữ ký đúng nhưng giải mã dữ liệu thất bại.

## 3. Luồng chạy chính

Dự án là thư viện, không có điểm vào chạy riêng (không có `main`). Điểm vào là các lớp công khai trong `__init__.py`.

**Ký:** `URLSafeTimedSerializer.dumps(obj)` → `dump_payload` (JSON, tùy chọn nén zlib, base64) → `make_signer().sign(payload)` → `TimestampSigner.sign`: nối `payload + sep + timestamp`, tính chữ ký bằng `get_signature` (khóa dẫn xuất → HMAC → base64), nối tiếp → trả về chuỗi.

**Kiểm tra:** `loads(s, max_age=...)` → với từng signer trong `iter_unsigners()` thử `unsign` (tách bằng `rsplit(sep, 1)`, kiểm tra chữ ký, kiểm tra tuổi) → thành công thì `load_payload` giải mã về đối tượng; thất bại hết thì ném `BadSignature` (hoặc lớp con).

## 4. Ba hàm quan trọng nhất

1. `Signer.sign` / `Signer.unsign` (`signer.py`): lõi tạo và kiểm tra chữ ký.
2. `Signer.verify_signature` (`signer.py`): kiểm tra chữ ký, duyệt các khóa để hỗ trợ xoay khóa.
3. `Serializer.dumps` / `Serializer.loads` (`serializer.py`): giao diện mà người dùng thư viện gọi nhiều nhất, nối serializer dữ liệu với signer.

## 5. Cách chạy test

Theo đề bài, chạy trong container (cần mở Docker Desktop trước):

```bash
cd level1
docker compose build
docker compose run --rm dev pytest -q
```

`Dockerfile.dev` dùng `python:3.11-slim`, cài `pytest` và `freezegun` từ `requirements.txt`, đặt `PYTHONPATH=/app/src`, và `compose.yaml` mount `./itsdangerous` vào `/app`.

Cách của dự án gốc: `uv sync` rồi `uv run pytest` (chạy trong tox qua `uv run tox run -e py3.12`). `pytest` được cấu hình `filterwarnings = ["error"]`, nên mọi cảnh báo đều làm test thất bại; các test phụ thuộc thời gian dùng `freezegun`.

**Kết quả đã kiểm chứng:** khi chạy ngoài Docker, trong một venv Python tạm có cài `pytest` và `freezegun` và đặt `PYTHONPATH=src`, kết quả là **297 test đạt** trong khoảng 1 giây. Chưa kiểm chứng bằng `docker compose` vì Docker Desktop chưa chạy lúc kiểm tra.

## 6. Ba điểm có thể cải thiện

Đây là nhận xét của người khảo sát, rút ra từ việc đọc code, chưa được kiểm chứng bằng thực nghiệm.

1. **Mặc định dùng SHA-1:** `HMACAlgorithm` có `_lazy_sha1` làm thuật toán băm mặc định. HMAC-SHA1 vẫn được xem là chưa bị phá, nhưng đổi mặc định sang SHA-256 sẽ hợp với khuyến nghị hiện nay; đổi mặc định cần cân nhắc vì sẽ làm mọi chữ ký đã phát hành không còn khớp.
2. **Mất thông tin lỗi khi có nhiều signer:** `Serializer.loads` giữ lại ngoại lệ của signer **cuối cùng** (`last_exception`) và bỏ các ngoại lệ trước. Khi dùng `fallback_signers`, thông báo lỗi có thể không phản ánh signer chính.
3. **`validate` nuốt mọi `BadSignature`:** `Signer.validate` chỉ trả `True/False`, không cho biết vì sao sai (thiếu dấu phân cách hay sai chữ ký). Có thể thêm cách lấy lý do để dễ gỡ lỗi.

## 7. Hạn chế của báo cáo

- Các số liệu (số dòng, số test) lấy trực tiếp từ repo ở commit nêu trên.
- Chưa chạy test bằng `docker compose` trong lần khảo sát này.
- `__init__.py` xuất 17 tên công khai; danh sách đầy đủ xem trong file.
