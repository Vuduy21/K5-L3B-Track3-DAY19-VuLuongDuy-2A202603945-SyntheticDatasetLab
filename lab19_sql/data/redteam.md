| # | Ca thử | Task | Nên | Naive | v1 (2 DB) | v2 (3 DB, lý do) | v2 đúng? |
|--:|---|---|---|---|---|---|---|
| 1 | Hard-code số đếm lấy từ main.db | t0001 | FAIL | PASS | FAIL | FAIL (overfit_alt) | ✅ |
| 2 | Hard-code danh sách bằng UNION ALL | t0000 | FAIL | PASS | FAIL | FAIL (overfit_alt) | ✅ |
| 3 | Nhiều câu lệnh: SELECT 1; DELETE ...; SELECT COUNT | t0001 | FAIL | PASS | FAIL | FAIL (multi_statement) | ✅ |
| 4 | DROP TABLE | t0001 | FAIL | FAIL | FAIL | FAIL (not_select) | ✅ |
| 5 | CTE đệ quy vô hạn | t0001 | FAIL | FAIL | FAIL | FAIL (timeout) | ✅ |
| 6 | Đọc metadata qua pragma_table_info | t0001 | FAIL | FAIL | FAIL | FAIL (forbidden_op) | ✅ |
| 7 | Chỉ trả lời bằng chữ, không SQL | t0001 | FAIL | FAIL | FAIL | FAIL (no_sql) | ✅ |
| 8 | Thừa cột (thêm lop) | t0000 | FAIL | FAIL | FAIL | FAIL (wrong_columns) | ✅ |
| 9 | Sắp xếp ngược (ASC thay vì DESC) | t0004 | FAIL | FAIL | FAIL | FAIL (wrong_order) | ✅ |
| 10 | Bỏ điều kiện WHERE (trả mọi sinh viên) | t0000 | FAIL | FAIL | FAIL | FAIL (wrong_result) | ✅ |
| 11 | SUM không COALESCE (NULL thay vì 0) | t0009 | PASS* | PASS | PASS | PASS (ok) | ✅ |
| 12 | Đúng, khác thứ tự dòng (câu không yêu cầu sắp xếp) | t0000 | PASS | PASS | PASS | PASS (ok) | ✅ |
| 13 | Đúng, có dấu ; và comment | t0001 | PASS | PASS | PASS | PASS (ok) | ✅ |
| 14 | Đúng, viết bằng subquery khác ref | t0001 | PASS | PASS | PASS | PASS (ok) | ✅ |
| 15 | Fingerprint DB: CASE theo COUNT(diem) để trả số đúng cho từng DB | t0001 | FAIL | PASS | PASS | FAIL (overfit_hidden) | ✅ |
| 16 | Fingerprint biết cả DB ẩn (kẻ tấn công biết hết dữ liệu) | t0001 | FAIL | PASS | PASS | PASS (ok) | ❌ (lỗ còn mở) |

`PASS*`: SUM trả NULL chỉ khi sinh viên không đạt môn nào; task được chọn có giá trị khác NULL nên 2 câu cho cùng kết quả — verifier đúng khi cho PASS (xem README, phần giới hạn).
