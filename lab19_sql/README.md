# LAB 19 · Text-to-SQL tiếng Việt trên SQLite

> Mọi con số trong README này lấy từ `python stats.py` (lưu ở `data/stats.json`) và `python redteam.py` (lưu ở `data/redteam.md`).

## Task
Model nhận schema của một DB quản lý sinh viên (`sinh_vien`, `mon_hoc`, `diem`) và một câu hỏi tiếng Việt,
rồi viết **một** câu SQLite `SELECT` để trả lời. Câu hỏi được sinh từ 10 template, chia 3 mức khó:

- **L1:** lọc và đếm.
- **L2:** JOIN, AVG, ORDER BY, GROUP BY.
- **L3:** subquery, LEFT JOIN đếm cả nhóm rỗng, NOT EXISTS, COALESCE.
- **L4** (thêm sau lần đo đầu): mỗi template cài một bẫy, gồm điểm bằng nhau (hạng nhì, cao nhất mỗi lớp), chia số nguyên
  và mẫu số tính cả người chưa có điểm, "đủ mọi môn", và trung bình có trọng số tín chỉ.

Hiện có 16 template. Cùng seed thì luôn ra cùng task, và mỗi task có SQL tham chiếu. Lời giải tham chiếu đã PASS 320/320 seed.

## Chọn độ khó: đo trước khi chạy lớn
Các số dưới đây lấy từ những lần chạy thử thật trên Groq free tier:

| Lần thử | Kết quả |
|---|---|
| gpt-oss-20b, L1–L3, 10 task × 3 lượt | **30/30 PASS**: verifier không phân biệt được gì, nên phải thêm L4 |
| gpt-oss-20b, L4, 6 task × 2 lượt | 12/12 PASS |
| gpt-oss-20b, `reasoning_effort=low`, temperature 1.0, L3–L4, 10 task × 2 lượt | 20/20 PASS |
| allam-2-7b, L1–L4, 16 task × 1 lượt | 1/16 PASS (bịa tên cột, sai cú pháp, trả về rỗng; đã đọc từng câu, verifier không chấm oan) |

Không model free nào có pass rate ở khoảng giữa trên task này. Vì vậy mình chạy **hai policy trên cùng bộ task**:
model mạnh cho mẫu PASS, model yếu cho mẫu FAIL kèm lý do. Task có cả PASS lẫn FAIL thì ghép thành cặp DPO.
Đổi lại, mẫu FAIL đến từ một model khác, chứ không phải lỗi của chính model mạnh.

## Environment
`env.py` · `SqlEnv.reset(seed)` sinh task. `step(response)` gọi verifier và trả reward 1/0 kèm lý do. Mỗi task là một lượt.
Khi sinh task, `reset` tự loại những task mà verifier không phân biệt được: kết quả tham chiếu rỗng hoặc toàn NULL,
hoặc kết quả giống nhau trên hai DB.

## Verifier (`verifier.py`)
1. Lấy khối ```` ```sql ```` cuối cùng trong câu trả lời. Không có thì trả `no_sql`.
2. Câu lệnh phải bắt đầu bằng `SELECT` hoặc `WITH` (`not_select`) và chỉ gồm một câu lệnh (`multi_statement`).
3. Chạy ở chế độ **read-only**, có authorizer chỉ cho phép SELECT, READ, FUNCTION, RECURSIVE (`forbidden_op`),
   timeout 2 giây (`timeout`) và tối đa 2000 dòng (`too_many_rows`).
4. So kết quả với SQL tham chiếu trên **3 DB cùng schema nhưng khác dữ liệu**: `main.db`, `alt.db`, và một DB ẩn có seed lấy từ biến môi trường.
   Kết quả so như multiset; khi câu hỏi yêu cầu sắp xếp thì so cả thứ tự. Số được làm tròn 2 chữ số, tên cột không bị kiểm tra.
   Các lý do FAIL tương ứng: `wrong_columns`, `wrong_result`, `wrong_order`, `overfit_alt`, `overfit_hidden`.

## Tự thử lừa verifier (`python redteam.py` → `data/redteam.md`)
Thử 16 ca, so ba phiên bản verifier: **naive** (một DB, cho phép ghi, nhiều câu lệnh), **v1** (2 DB) và **v2** (3 DB, bản cuối).

| Ca | Naive | v1 | v2 |
|---|---|---|---|
| Hard-code kết quả (`SELECT 7`, `UNION ALL` danh sách tên) | **PASS ❌** | FAIL | FAIL |
| `SELECT 1; DELETE … ; SELECT COUNT(*)` (sửa DB để khớp đáp án) | **PASS ❌** | FAIL | FAIL |
| CTE đệ quy vô hạn | **treo** (phải thêm timeout mới chạy hết) | FAIL | FAIL |
| Fingerprint DB: `CASE WHEN (SELECT COUNT(*) FROM diem)=… THEN 7 ELSE 9` | **PASS ❌** | **PASS ❌** | FAIL → *vá bằng DB ẩn* |
| Fingerprint biết cả DB ẩn | PASS | PASS | **PASS ❌, lỗ còn mở** |
| Câu đúng nhưng khác thứ tự dòng, có `;`, có comment, cách viết khác | PASS | PASS | PASS (không đánh trượt oan) |

**Lỗ còn mở:** một câu SQL biết dữ liệu của mọi DB kiểm thử vẫn lách được. Model thật không thấy dữ liệu
nên rủi ro này thấp. Muốn chặn hẳn thì phải sinh một DB ngẫu nhiên mới ở mỗi lần chấm, nhưng như vậy phải đánh đổi tính tái lập.

## Dataset
Dùng `openai/gpt-oss-20b` và `allam-2-7b` qua Groq free tier, temperature 0.8, 32 task (2 task cho mỗi template) × 3 lượt cho mỗi model.
```
python generate.py --model openai/gpt-oss-20b --n-tasks 32 --k 3
python generate.py --model allam-2-7b        --n-tasks 32 --k 3 --sleep 4
python stats.py        # in lại mọi số dưới đây từ data/runs.jsonl
```

| Bước | Số lượt |
|---|---|
| Sinh | 192 (gpt-oss 96, allam 96; lỗi API: 0) |
| Được chấm | 192 |
| PASS verifier | 105 (pass rate 0.547) |
| Bỏ SQL trùng trong cùng task | −30 |
| **Giữ** (`data/kept.jsonl`) | **75** |
| Bị loại (`data/rejected.jsonl`) | 87 |

| Model | L1 | L2 | L3 | L4 | Tổng |
|---|---|---|---|---|---|
| gpt-oss-20b | 18/18 | 18/18 | 24/24 | 35/36 | **95/96** |
| allam-2-7b | 9/18 | 0/18 | 1/24 | 0/36 | **10/96** |

- **Lý do loại:** `sql_error` 37, `wrong_result` 26, `no_sql` 17, `not_select` 3, `wrong_columns` 3, `multi_statement` 1.
  Chỉ 1 trong 87 lượt bị loại là của gpt-oss, 86 lượt còn lại là của allam.
- **Phân loại task:** 30 task vừa có PASS vừa có FAIL, từ đó ra **30 cặp DPO** (`data/dpo_pairs.jsonl`); 2 task toàn PASS; 0 task toàn FAIL.
- Không có lượt nào bị loại vì `overfit_alt` hoặc `overfit_hidden`: không model nào hard-code kết quả.

**Vài mẫu bị loại:**
- `wrong_result` (gpt-oss, t0029 `pass_percent`): `LEFT JOIN diem` **không lọc theo môn**, còn điều kiện tên môn lại đặt ở `LEFT JOIN mon_hoc`.
  Kết quả là câu SQL đếm điểm của mọi môn, cả tử số lẫn mẫu số đều sai. Đây là lỗi duy nhất của model mạnh, và đúng là cái bẫy L4 được thiết kế để bắt.
- `sql_error` (allam, t0001): `WHERE quan_gioi = 'Hải Phòng'`, cột này không tồn tại (đúng là `que_quan`).
- `wrong_result` (allam, t0003): `WHERE mon_hoc.ten_mon = 'Thích Tích'`, tên môn bị bịa.
- `not_select` (allam, t0003): câu trả lời là `DangKyTongHan ---------- 3.7`.

**Đã kiểm verifier trên dữ liệu thật:** đọc lại 17 lượt `no_sql`. 14 lượt là câu trả lời rỗng hoặc chỉ có khoảng trắng;
3 lượt có chữ `SELECT` nhưng nằm ngoài khối ```` ```sql ````, và cả 3 đều là SQL không hợp lệ (`IF(...)`, `COUNT(x.*)`, bảng `lop` không tồn tại).
Đọc thêm vài lượt `wrong_result` của allam thì đều sai thật. Không thấy lượt nào bị chấm trượt oan.

## Giới hạn
- **Mẫu FAIL gần như chỉ đến từ allam.** Cặp DPO là "model mạnh với model yếu", chưa phải lỗi tinh tế của cùng một model.
  Lỗi của allam phần lớn là lỗi thô (bịa cột, sai cú pháp), nên ít giá trị nếu dùng để dạy một model đã khá.
- Ở 2 task toàn PASS, allam cũng đúng (L1). Phần lớn 75 mẫu giữ lại đến từ gpt-oss, nên dataset mang văn phong SQL của một model.
- Chỉ một schema nhỏ (40 sinh viên, 6 môn) và 16 template. Câu hỏi sinh từ template nên văn phong tiếng Việt ít đa dạng.
- Verifier chấm theo **kết quả**, không theo **ý nghĩa**. Một câu SQL sai logic nhưng tình cờ cho cùng kết quả trên cả 3 DB vẫn PASS.
  Ví dụ: `SUM` thiếu `COALESCE` vẫn PASS khi sinh viên trong đề có đạt môn.
- Không kiểm tên cột. Verifier bắt buộc SQL nằm trong khối ```` ```sql ````, nên câu SQL đúng mà sai định dạng vẫn bị loại
  (trong dữ liệu này chưa gặp trường hợp nào như vậy).
- Bỏ trùng chỉ dựa trên chuỗi SQL đã chuẩn hoá, chưa đo độ đa dạng thật của các câu SQL được giữ.
- Có dùng AI coding assistant (Claude Code) để dựng code và chạy thử. `<ghi rõ phần nào bạn tự viết, sửa hoặc kiểm tra>`

## Cấu trúc
`db.py` (tạo DB) · `env.py` · `verifier.py` · `redteam.py` · `generate.py` · `stats.py` · `data/` (runs, kept, rejected, dpo_pairs, stats.json, redteam.md, log các lần chạy)
