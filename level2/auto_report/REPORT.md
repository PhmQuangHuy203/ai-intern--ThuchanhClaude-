# REPORT – Level 2: Trợ lý báo cáo tự động

> Các prompt dưới đây lấy từ các phiên Claude Code thật ngày 25–27/11. Hãy đọc lại và bổ sung bằng lời của bạn trước khi nộp, vì mentor sẽ hỏi vấn đáp về chúng.

## Đã làm gì

- **Pipeline `auto_report`** lấy dữ liệu thời tiết Hà Nội 30 ngày gần nhất từ Open-Meteo, gồm 5 module:
  - `fetch.py`: gọi API, retry 3 lần.
  - `clean.py`: chuẩn hóa cột, nội suy giá trị thiếu, lưu `history.csv`.
  - `analyze.py`: tính trung bình, % thay đổi so với hôm qua, bất thường khi |z| > 2.
  - `report.py`: vẽ biểu đồ PNG, ghi Excel 3 sheet.
  - `main.py`: CLI `run` / `schedule`, ghi log.
- **Chịu lỗi:** khi API lỗi hoặc mất mạng, chương trình không sập mà dùng `history.csv`. Nếu chưa có lịch sử thì ghi lỗi rõ ràng và thoát với mã 1.
- **Test:** 20 test pytest (clean 7, analyze 7, fetch 3, main 3). API được giả lập nên test không cần mạng.
- **Docker:** `Dockerfile` (python:3.11-slim, cài thư viện trước rồi mới copy code, chạy bằng user không phải root), `.dockerignore`, `docker-compose.yml` (service `report` chạy theo lịch, mount `./output`, đọc `.env` không bắt buộc, `TZ=Asia/Ho_Chi_Minh`).
- **Đã chạy thật:** log ghi nhận báo cáo ngày 25/11 và 26/11 chạy thành công (30–31 ngày dữ liệu, 3 giá trị bất thường).
- **CLAUDE.md:** sinh bằng `/init`, thêm mục "Quy tắc riêng" (trả lời tiếng Việt, chạy Python trong container, lệnh test và lệnh chạy báo cáo, không sửa ngoài `tests/` khi chưa hỏi).
- **Skill `/daily-report`** (`.claude/skills/daily-report/SKILL.md`): chạy pipeline, đọc Excel, tóm tắt 5 dòng tiếng Việt; nếu lỗi thì đọc log và đề xuất nguyên nhân, không tự sửa code.
- **Subagent `test-writer`** (`.claude/agents/test-writer.md`): chỉ đọc code, chỉ ghi vào `tests/`, chạy pytest trong container.

## 5 prompt hiệu quả

| # | Prompt | Vì sao hiệu quả | Kết quả |
|---|---|---|---|
| 1 | "Mình đã xem lại thư mục Level_1\ chứa deepface… Level 2 trong file đề không dùng deepface. Đề yêu cầu tự viết một pipeline báo cáo tự động… trong level2/auto_report/. bạn làm cho tôi bước này" | Nói rõ phạm vi (Level 2 không dùng deepface), đích đến (`level2/auto_report/`) và sản phẩm cần có. | Có đủ 5 module, README, requirements và test. |
| 2 | "Thêm vào cuối CLAUDE.md một mục "Quy tắc riêng" gồm: Luôn trả lời bằng tiếng Việt; Mọi lệnh Python chạy trong container…; Chạy test bằng: docker compose run --rm report pytest -q…" | Liệt kê từng quy tắc cụ thể, có cả câu lệnh chính xác, nên Claude không phải đoán. | CLAUDE.md có 5 quy tắc. Từ đó prompt ngắn như số 3 vẫn chạy đúng. |
| 3 | "chạy test cho tôi" | Rất ngắn nhưng hiệu quả nhờ CLAUDE.md đã ghi sẵn lệnh test. Đây cũng là bằng chứng Claude tuân thủ quy tắc. | Claude tự chạy `docker compose run --rm report pytest -q` thay vì `python -m pytest` trên máy. |
| 4 | "Review @Dockerfile và giải thích từng dòng bằng tiếng Việt: dòng đó làm gì và vì sao cần nó" | Dùng `@file` để đưa đúng file vào ngữ cảnh, và yêu cầu rõ hai ý cho mỗi dòng: làm gì và vì sao. | Có chú thích "Làm gì / Vì sao" ngay trong Dockerfile để ôn vấn đáp. |
| 5 | "hướng dẫn tôi từng lệnh bước 3" | Hỏi theo từng bước nhỏ, nên tự gõ và hiểu từng lệnh thay vì để Claude làm hết. | Tự chạy được `docker compose up --build` và tự kiểm tra `output/`. |

## 1 prompt thất bại

**Prompt:** `cd D:\ThuchanhClaude\level2\auto_report mkdir .claude\skills\daily-report notepad .claude\skills\daily-report\SKILL.md`

**Vì sao thất bại:**
- Đây là 3 lệnh shell dán liền vào khung chat, không có yêu cầu nào. Claude không biết bạn muốn nó chạy lệnh, giải thích lệnh hay viết nội dung skill.
- Sau đó nội dung SKILL.md được chép tay qua một trình soạn thảo định dạng (rich text), nên mọi ký tự markdown bị chèn dấu `\` và `&#x20;`. Dòng `---` thành `\---`, frontmatter hỏng, Claude Code đọc ra description là `\---`. Skill coi như không có description, nên Claude không thể tự gọi nó khi hỏi bằng câu tự nhiên.
- Ngoài ra còn sót một file `SKILL.md` thừa ở thư mục gốc (chỉ chứa `/daily-report`).

**Cách viết tốt hơn:** "Tạo skill dự án `.claude/skills/daily-report/SKILL.md` có frontmatter `name` và `description`. Khi gõ /daily-report thì chạy pipeline hôm nay, đọc file Excel và tóm tắt 5 dòng tiếng Việt; nếu lỗi thì đọc log và đề xuất nguyên nhân, không sửa code." Nếu muốn gõ lệnh shell thì dùng `!lệnh`.

## Bài tập phụ: viết description để Claude tự gọi skill

Thử lần lượt từng cách: sửa `description`, mở phiên mới (`claude`), hỏi "thời tiết hôm nay thế nào?", rồi ghi lại Claude có tự gọi `daily-report` không.

| Cách | Description | Claude tự gọi? |
|---|---|---|
| 1. Ngắn, chung chung | "Tạo báo cáo thời tiết hằng ngày." | *(điền sau khi thử)* |
| 2. Có ngữ cảnh dùng | "Tạo báo cáo thời tiết hằng ngày. Dùng khi người dùng muốn chạy báo cáo, xem báo cáo hôm nay hoặc của một ngày cụ thể." | *(điền sau khi thử)* |
| 3. Có câu hỏi mẫu tự nhiên (bản đang dùng) | "…Dùng khi người dùng gõ /daily-report, hoặc hỏi tự nhiên về thời tiết, nhiệt độ, lượng mưa… ví dụ "thời tiết hôm nay thế nào?"…" | *(điền sau khi thử)* |

Dự đoán: cách 3 hiệu quả nhất, vì Claude chọn skill bằng cách so câu hỏi với description, nên description chứa đúng kiểu câu người dùng sẽ hỏi thì dễ khớp hơn.

## So sánh test của test-writer và test tự viết

*(Điền sau khi chạy: "Dùng subagent test-writer viết test còn thiếu cho analyze.py")*

- Số test mới, những trường hợp nó nghĩ ra mà mình chưa có.
- Kiểm tra `git status` để chắc chắn nó không sửa file ngoài `tests/`.

## Đã học được

- **Docker:** sắp thứ tự lệnh trong Dockerfile để tận dụng cache (copy `requirements.txt` và `pip install` trước, copy code sau). Chú thích trong Dockerfile phải nằm trên dòng riêng bắt đầu bằng `#`; viết `#` ở cuối dòng `COPY` sẽ làm Docker hiểu nhầm đó là tên file.
- **Image và container:** code được copy vào image chứ không mount, nên sửa code xong phải `docker compose build` lại. Riêng `output/` là volume nên file Excel và log nằm trên máy thật.
- **CLAUDE.md** ghi sẵn lệnh và quy tắc giúp prompt ngắn vẫn đúng. Đó là bộ nhớ dự án mà phiên nào cũng đọc.
- **Skill** cần frontmatter hợp lệ. `description` quyết định Claude có tự gọi skill hay không. Nên để Claude tạo file thay vì chép qua trình soạn thảo định dạng.
- **Subagent** có ngữ cảnh riêng và chỉ trả về kết luận, nên hợp với việc lặp lại có giới hạn rõ ràng (chỉ ghi vào `tests/`). Skill thì hợp với một quy trình cố định mình gọi bằng lệnh.
- **pandas:** DataFrame, `drop_duplicates` theo ngày, `interpolate` cho nhiệt độ thiếu, `fillna(0)` cho lượng mưa, z-score để tìm giá trị bất thường.

## Còn thiếu / cần làm tiếp

- [ ] Chạy lại `docker compose build` và `docker compose run --rm report pytest -q` sau khi sửa Dockerfile (cần bật Docker Desktop).
- [ ] Thử `/daily-report` và câu hỏi tự nhiên trong một phiên mới, điền bảng ở trên.
- [ ] Chạy subagent `test-writer` cho `analyze.py`, điền phần so sánh.
- [ ] (Điểm cộng) Hook tự chạy pytest hoặc `ruff format` khi Claude sửa file `.py`.
