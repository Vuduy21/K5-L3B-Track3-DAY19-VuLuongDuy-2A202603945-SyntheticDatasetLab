# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên thành viên: Vũ Lương Duy - MSSV :2A202603945
- Lớp: L3B
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được): thư mục [`lab19_sql/`](lab19_sql/) trong repo này, bắt đầu từ [`lab19_sql/README.md`](lab19_sql/README.md)
- Task nhóm chọn: Text-to-SQL tiếng Việt trên SQLite (DB quản lý sinh viên), verifier so kết quả trên 3 DB

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

Vai do nhóm tự chia theo hai phần của lab:

- **Environment:** task, `reset` / action / `step`, chỗ model làm việc.
- **Verifier:** code trả PASS hoặc FAIL kèm lý do, và một ca đã thử lừa verifier (kết quả, và cách vá nếu lách được).
- **Dataset và README:** số lượt sinh, số giữ, vài mẫu bị loại kèm lý do, giới hạn còn thiếu.

| STT | Họ và tên | MSSV | Vai |
| --: | --------- | ---- | --- |
|   1 | Vũ Lương Duy | 2A202603945 | Environment, Verifier, Dataset và README |
|   2 |           |      |     |
|   3 |           |      |     |

## Cá nhân

Mỗi thành viên tự viết một mục bên dưới (chép mẫu, đổi tiêu đề thành họ tên không dấu và MSSV, ví dụ `## NguyenVanAn-20241234`).

## VuLuongDuy-<MSSV>

### Phần việc phụ trách

Làm một mình nên phụ trách cả hai phần:
- **Phần 1 (environment, verifier):** `lab19_sql/db.py`, `env.py`, `verifier.py`, `redteam.py`.
- **Phần 2 (sinh, chấm, lọc):** `generate.py`, `stats.py`, thư mục `data/`, `README.md`.

### Đóng góp cụ thể

- **Task:** Text-to-SQL tiếng Việt trên SQLite (sinh viên, môn học, điểm), 16 template chia 4 mức khó.
- **Verifier:**
  - Chỉ chấp nhận một câu `SELECT` hoặc `WITH`.
  - Chạy read-only, có authorizer, timeout 2 giây.
  - So kết quả (multiset, hoặc theo thứ tự khi câu hỏi yêu cầu sắp xếp) với SQL tham chiếu trên 3 DB khác dữ liệu.
- **Thử lừa verifier:** 16 ca.
  - Hard-code kết quả và `SELECT 1; DELETE…; SELECT` lừa được verifier naive. Đã vá bằng cách chặn nhiều câu lệnh, bật read-only và chạy trên DB thứ hai.
  - Fingerprint DB bằng `CASE WHEN COUNT(diem)=…` lừa được cả bản 2 DB. Đã vá bằng DB ẩn thứ ba.
  - Fingerprint khi biết cả DB ẩn vẫn lách được. Đây là lỗ còn mở, đã ghi trong README.
- **Dataset:**
  - Sinh 192 lượt: gpt-oss-20b 96 lượt, allam-2-7b 96 lượt.
  - 105 lượt PASS, giữ 75 lượt sau khi bỏ trùng, loại 87 lượt.
  - Lý do loại chính: `sql_error` 37, `wrong_result` 26, `no_sql` 17.
  - Tạo được 30 cặp DPO.
  - Lần đo đầu, gpt-oss đạt 30/30 PASS, nên đã thêm template L4 và thêm model yếu.
- **AI coding assistant:** có dùng Claude Code để dựng code và chạy thử (đã ghi trong README).Tôi tự kiểm tra kết quả và kiểm thử lại bằng các câu SQL.

### Bằng chứng

- Code và dữ liệu: [`lab19_sql/`](lab19_sql/). Toàn bộ lượt chạy, kể cả câu trả lời thô, nằm ở `lab19_sql/data/runs.jsonl`.
- Tính lại số liệu: `cd lab19_sql && python stats.py` (in lại 192 sinh / 105 PASS / 75 giữ / 87 loại).
- Tính lại red-team: `cd lab19_sql && python redteam.py`.
- Kiểm tra lời giải tham chiếu: `cd lab19_sql && python env.py`.
- Mã commit: `311cd7c` (code, dữ liệu, README).
