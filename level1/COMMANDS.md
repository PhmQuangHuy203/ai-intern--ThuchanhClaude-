# COMMANDS – Nhật ký lệnh Claude Code và Docker

Cột "Ví dụ đã dùng" lấy từ các phiên làm việc thật (16–28/11). Dòng có ⚠️ là lệnh **chưa thấy trong lịch sử phiên**: hãy tự gõ thử một lần rồi thay ví dụ bằng kết quả của bạn.

## 1. Claude Code

### Khởi động và phiên làm việc

| Lệnh | Tác dụng | Ví dụ đã dùng | Khi nào nên dùng |
|---|---|---|---|
| `claude` | Mở phiên tương tác trong thư mục hiện tại; Claude đọc `CLAUDE.md` của thư mục đó | `cd D:\ThuchanhClaude\level1\itsdangerous` rồi `claude` (23/11), khảo sát itsdangerous | Bắt đầu làm việc với một dự án |
| `claude -c` | Tiếp tục phiên gần nhất trong thư mục này, giữ nguyên ngữ cảnh | Ngày 17/11 gõ `claude -c` **bên trong** khung chat nên không có tác dụng. Lệnh này phải gõ ở terminal (PowerShell), trước khi vào Claude | Quay lại việc dang dở vừa tắt |
| `/resume` | Hiện danh sách các phiên cũ để chọn mở lại | Ngày 16/11 tìm lại nội dung trao đổi ngày 14/11 ("bạn có tìm được nội dung trước đó…") | Muốn mở một phiên cụ thể, không phải phiên gần nhất. Ở terminal thì dùng `claude --resume` |
| `claude -p "..."` | Chạy một câu hỏi, in kết quả rồi thoát, không mở giao diện chat | ⚠️ Gợi ý: `claude -p "liệt kê các file .py trong src/itsdangerous"` | Hỏi nhanh một câu, hoặc dùng trong script |

### Trợ giúp và cấu hình

| Lệnh | Tác dụng | Ví dụ đã dùng | Khi nào nên dùng |
|---|---|---|---|
| `/help` | Hiện danh sách lệnh và phím tắt của phiên bản đang dùng | ⚠️ Gõ `/help` và kiểm tra `/cost` còn tồn tại không | Quên lệnh, hoặc lệnh trong đề không còn ở phiên bản mới |
| `/config` | Mở bảng cài đặt (giao diện, chế độ mặc định…) | ⚠️ | Đổi thiết lập lâu dài |
| `/model` | Xem hoặc đổi model đang dùng | ⚠️ | Đổi sang model nhanh hơn cho việc đơn giản, hoặc mạnh hơn cho việc khó |
| `/permissions` | Xem và sửa danh sách lệnh/công cụ Claude được phép dùng mà không cần hỏi | ⚠️ Gợi ý: cho phép sẵn `docker compose run` | Bị hỏi quyền quá nhiều cho cùng một lệnh an toàn |
| `/doctor` | Kiểm tra cài đặt Claude Code có lỗi không | ⚠️ | Claude Code chạy bất thường sau khi cài/cập nhật |
| `/login` | Đăng nhập tài khoản | Đã dùng khi cài Claude Code | Lần đầu dùng hoặc khi hết phiên đăng nhập |

### Quản lý ngữ cảnh

| Lệnh | Tác dụng | Ví dụ đã dùng | Khi nào nên dùng |
|---|---|---|---|
| `/clear` | Xoá sạch ngữ cảnh, bắt đầu như phiên mới | ⚠️ | Chuyển sang việc khác hẳn (ví dụ từ Level 1 sang Level 2) |
| `/compact` | Tóm tắt hội thoại để giảm token, vẫn giữ ý chính | Phiên ngày 25/11 làm pipeline Level 2 bị đầy ngữ cảnh và được tự động tóm tắt ("This session is being continued…") | Phiên dài, Claude bắt đầu quên chi tiết đầu phiên |
| `/context` | Xem context window đã dùng bao nhiêu, phần nào chiếm nhiều | ⚠️ | Trước khi giao việc lớn, để biết có nên `/compact` không |
| `/cost` | Xem chi phí/token của phiên (ở bản mới có thể là `/usage`) | ⚠️ Kiểm tra qua `/help` | Theo dõi mức sử dụng |

### Bộ nhớ dự án

| Lệnh | Tác dụng | Ví dụ đã dùng | Khi nào nên dùng |
|---|---|---|---|
| `/init` | Claude đọc repo và tự sinh `CLAUDE.md` (lệnh build/test, kiến trúc) | Chạy trong `itsdangerous` (16/11) và `level2/auto_report` (25/11) | Lần đầu làm việc với một repo |
| `/memory` | Mở file bộ nhớ (`CLAUDE.md`) để xem hoặc sửa | Dùng trong `itsdangerous` và `auto_report` để thêm mục "Quy tắc riêng" | Thêm quy tắc riêng cho dự án |

### Thao tác nhanh

| Lệnh | Tác dụng | Ví dụ đã dùng | Khi nào nên dùng |
|---|---|---|---|
| `@tên_file` | Đưa đúng một file vào ngữ cảnh | "Review @Dockerfile và giải thích từng dòng bằng tiếng Việt…" (25/11) | Hỏi về một file cụ thể, tránh để Claude phải tìm |
| `!lệnh` | Chạy lệnh shell ngay trong Claude, kết quả hiện trong hội thoại | Ngày 17/11 gõ nguyên văn `!lệnh`. ⚠️ Thử lại với lệnh thật: `!docker ps -a` | Xem nhanh kết quả một lệnh mà không cần thoát Claude |
| `Esc` | Dừng Claude đang làm | Ngày 16/11 ngắt khi Claude định làm luôn 3 level ("Request interrupted by user") | Claude đi sai hướng hoặc sắp làm việc mình không muốn |
| `Esc Esc` / `/rewind` | Quay lại một tin nhắn trước, có thể khôi phục cả code | ⚠️ | Muốn hoàn tác một thay đổi Claude vừa làm |
| `Shift+Tab` | Chuyển chế độ: bình thường → tự động chấp nhận sửa → Plan mode | Bật Plan mode, prompt "Lập kế hoạch khảo sát dự án này" (23/11), kết quả lưu ở `PLAN.md` | Việc lớn: lập kế hoạch và duyệt trước rồi mới cho sửa code |

### Mở rộng

| Lệnh | Tác dụng | Ví dụ đã dùng | Khi nào nên dùng |
|---|---|---|---|
| `/agents` | Xem, tạo, sửa subagent | Subagent `Explore` khảo sát itsdangerous (23/11); tạo `test-writer` cho Level 2 | Giao việc tìm kiếm/viết test cho một agent có ngữ cảnh riêng |
| `/mcp` | Quản lý kết nối MCP server (công cụ bên ngoài như Gmail, Drive…) | ⚠️ | Cho Claude dùng dịch vụ ngoài |
| `/plugin` | Cài, gỡ plugin và marketplace (gói skill, agent, lệnh) | `/plugin marketplace add anthropics/skills` rồi cài document skills (23/11), sau đó `/reload-plugins` | Thêm bộ skill có sẵn (ví dụ skill `docx` để xuất Word) |
| `/code-review` | Skill có sẵn: review code tìm lỗi | Chạy trên itsdangerous (23/11) | Trước khi commit một thay đổi |
| `/daily-report` | Skill tự tạo ở Level 2 | Đã gọi thử trong `level2/auto_report` | Lấy báo cáo thời tiết hôm nay |

## 2. Docker

| Lệnh | Tác dụng | Ví dụ đã dùng | Khi nào nên dùng |
|---|---|---|---|
| `docker run hello-world` | Tải và chạy image thử nghiệm | Ra "Hello from Docker!" (28/11) | Kiểm tra Docker đã cài đúng |
| `docker run --rm python:3.11-slim python --version` | Chạy container từ image, xong thì xoá (`--rm`) | In ra `Python 3.11.18` (28/11) | Chạy một lệnh trong môi trường sạch |
| `docker pull` | Tải image về máy, chưa chạy | ⚠️ `docker pull python:3.11-slim` | Tải trước image lớn |
| `docker images` | Liệt kê image trên máy | `docker images auto-report` → 564MB (28/11) | Xem dung lượng, dọn image cũ |
| `docker ps -a` | Liệt kê container, kể cả đã dừng (`-a`) | ⚠️ `!docker ps -a` | Tìm container đang chạy, lấy tên để xem log |
| `docker build` | Build image từ Dockerfile | ⚠️ `docker build -t auto-report level2/auto_report` (đã build qua `docker compose build`) | Build image không dùng compose |
| `docker exec -it <container> sh` | Mở shell bên trong container **đang chạy** | ⚠️ Sau `docker compose up -d`: `docker exec -it auto_report-report-1 sh` | Xem file, debug bên trong container |
| `docker logs <container>` | Xem output của container | ⚠️ `docker logs auto_report-report-1` | Container chạy nền bị lỗi |
| `docker compose build` | Build các image khai báo trong compose | `level2/auto_report`: `Image auto-report Built` (28/11) | Sau khi sửa code hoặc `requirements.txt` |
| `docker compose run --rm <service> <lệnh>` | Chạy một lệnh trong service, xong thì xoá container | `level1`: `docker compose run --rm dev pytest -q` → **297 passed**; `level2`: `docker compose run --rm report pytest -q` → **20 passed** (28/11) | Chạy test, chạy script một lần |
| `docker compose up` / `down` | Khởi động / dừng và xoá toàn bộ service | ⚠️ `docker compose up --build` trong `level2/auto_report`, rồi `docker compose down` | Chạy dịch vụ lâu dài (lịch báo cáo hằng ngày) |

## 3. Khái niệm (để vấn đáp)

- **Image** là bản mẫu chỉ đọc (hệ điều hành rút gọn + Python + thư viện + code), tạo ra bằng `docker build`. Ví dụ: `python:3.11-slim`, `auto-report`.
- **Container** là một lần chạy của image: có tiến trình, có thể ghi file, dừng rồi xoá được. Một image chạy được nhiều container. Giống như *class* và *object*.
- **Volume / bind mount** gắn thư mục máy thật vào container, nên dữ liệu không mất khi xoá container. Ví dụ: `./itsdangerous:/app` (Level 1), `./output:/app/output` (Level 2).
- **Port mapping** `-p 7860:7860` mở cổng của container ra máy thật (sẽ dùng cho Gradio ở Level 3).
