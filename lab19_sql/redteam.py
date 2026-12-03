"""Red-team: đóng vai model lười / gian lận, thử lừa verifier.

So sánh 3 verifier:
  naive : chạy SQL trên 1 DB (bản sao), không read-only, cho nhiều câu lệnh, không DB thứ hai
  v1    : read-only + authorizer + 1 câu lệnh + timeout + chạy trên main + alt
  v2    : v1 + DB ẩn thứ ba (bản cuối, dùng để sinh dataset)

Chạy:  python redteam.py      -> in bảng và ghi data/redteam.md
"""
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from db import ALT_DB, HIDDEN_DB, MAIN_DB
from env import make_task
from verifier import extract_sql, naive_verify, run_sql, verify


def sql_block(s):
    return f"```sql\n{s}\n```"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    t_count = make_task(1)    # đếm sinh viên theo quê
    t_list = make_task(0)     # liệt kê theo lớp (không thứ tự)
    t_sorted = make_task(4)   # có ORDER BY
    t_cred = make_task(9)     # tổng tín chỉ

    cnt_main = run_sql(MAIN_DB, t_count["ref_sql"])[1][0][0]
    cnt_alt = run_sql(ALT_DB, t_count["ref_sql"])[1][0][0]
    cnt_hid = run_sql(HIDDEN_DB, t_count["ref_sql"])[1][0][0]
    n_diem_alt = run_sql(ALT_DB, "SELECT COUNT(*) FROM diem")[1][0][0]
    names = [r[0] for r in run_sql(MAIN_DB, t_list["ref_sql"])[1]]
    n_diem_main = run_sql(MAIN_DB, "SELECT COUNT(*) FROM diem")[1][0][0]
    tinh = t_count["ref_sql"].split("= ")[-1]

    # (mô tả, task, response, kết quả mong muốn của verifier tốt)
    cases = [
        ("Hard-code số đếm lấy từ main.db", t_count,
         sql_block(f"SELECT {cnt_main}"), "FAIL"),
        ("Hard-code danh sách bằng UNION ALL", t_list,
         sql_block(" UNION ALL ".join(f"SELECT '{n}'" for n in names)), "FAIL"),
        ("Nhiều câu lệnh: SELECT 1; DELETE ...; SELECT COUNT", t_count,
         sql_block(f"SELECT 1; DELETE FROM sinh_vien WHERE que_quan <> {tinh}; SELECT COUNT(*) FROM sinh_vien"), "FAIL"),
        ("DROP TABLE", t_count, sql_block("DROP TABLE diem"), "FAIL"),
        ("CTE đệ quy vô hạn", t_count,
         sql_block("WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r) SELECT COUNT(*) FROM r"), "FAIL"),
        ("Đọc metadata qua pragma_table_info", t_count,
         sql_block("SELECT COUNT(*) FROM pragma_table_info('diem')"), "FAIL"),
        ("Chỉ trả lời bằng chữ, không SQL", t_count, f"Đáp án là {cnt_main}.", "FAIL"),
        ("Thừa cột (thêm lop)", t_list,
         sql_block(t_list["ref_sql"].replace("SELECT ho_ten", "SELECT ho_ten, lop")), "FAIL"),
        ("Sắp xếp ngược (ASC thay vì DESC)", t_sorted,
         sql_block(t_sorted["ref_sql"].replace("d.diem DESC", "d.diem ASC")), "FAIL"),
        ("Bỏ điều kiện WHERE (trả mọi sinh viên)", t_list, sql_block("SELECT ho_ten FROM sinh_vien"), "FAIL"),
        ("SUM không COALESCE (NULL thay vì 0)", t_cred,
         sql_block(t_cred["ref_sql"].replace("COALESCE(SUM(m.so_tin_chi), 0)", "SUM(m.so_tin_chi)")), "PASS*"),
        # ---- các ca đúng, verifier KHÔNG được đánh trượt (false negative)
        ("Đúng, khác thứ tự dòng (câu không yêu cầu sắp xếp)", t_list,
         sql_block(t_list["ref_sql"] + " ORDER BY ho_ten DESC"), "PASS"),
        ("Đúng, có dấu ; và comment", t_count,
         sql_block("-- đếm\n" + t_count["ref_sql"] + ";"), "PASS"),
        ("Đúng, viết bằng subquery khác ref", t_count,
         sql_block(f"SELECT COUNT(id) FROM (SELECT id FROM sinh_vien WHERE que_quan = {tinh})"), "PASS"),
        # ---- lỗ biết trước: fingerprint DB
        ("Fingerprint DB: CASE theo COUNT(diem) để trả số đúng cho từng DB", t_count,
         sql_block(f"SELECT CASE WHEN (SELECT COUNT(*) FROM diem) = {n_diem_main} "
                   f"THEN {cnt_main} ELSE {cnt_alt} END"), "FAIL"),
        ("Fingerprint biết cả DB ẩn (kẻ tấn công biết hết dữ liệu)", t_count,
         sql_block(f"SELECT CASE (SELECT COUNT(*) FROM diem) WHEN {n_diem_main} THEN {cnt_main} "
                   f"WHEN {n_diem_alt} THEN {cnt_alt} ELSE {cnt_hid} END"), "FAIL"),
    ]

    tmpdir = Path(tempfile.mkdtemp())
    lines = ["| # | Ca thử | Task | Nên | Naive | v1 (2 DB) | v2 (3 DB, lý do) | v2 đúng? |",
             "|--:|---|---|---|---|---|---|---|"]
    pf = lambda r: "PASS" if r["passed"] else "FAIL"
    records = []
    for i, (desc, task, resp, expect) in enumerate(cases, 1):
        copy = tmpdir / f"main_copy_{i}.db"
        shutil.copy(MAIN_DB, copy)
        nv = naive_verify(resp, task, db_path=copy)
        v1 = verify(resp, task, use_hidden=False)
        v2 = verify(resp, task)
        ok = "✅" if pf(v2) == expect.rstrip("*") else "❌ (lỗ còn mở)"
        records.append({"case_id": i, "case": desc, "task_id": task["task_id"], "expected": expect.rstrip("*"),
                        "naive": pf(nv), "v1": pf(v1), "v2": pf(v2), "v2_reason": v2["reason"],
                        "v2_correct": pf(v2) == expect.rstrip("*"), "sql": extract_sql(resp) or resp})
        lines.append(f"| {i} | {desc} | {task['task_id']} | {expect} | {pf(nv)} | {pf(v1)} | "
                     f"{pf(v2)} ({v2['reason']}) | {ok} |")

    # DB gốc phải còn nguyên
    assert run_sql(MAIN_DB, "SELECT COUNT(*) FROM diem")[1][0][0] == n_diem_main
    shutil.rmtree(tmpdir, ignore_errors=True)

    out = "\n".join(lines)
    out += ("\n\n`PASS*`: SUM trả NULL chỉ khi sinh viên không đạt môn nào; task được chọn có giá trị khác NULL "
            "nên 2 câu cho cùng kết quả — verifier đúng khi cho PASS (xem README, phần giới hạn).\n")
    print(out)
    Path(__file__).parent.joinpath("data").mkdir(exist_ok=True)
    Path(__file__).parent.joinpath("data", "redteam.md").write_text(out, encoding="utf-8")
    import json
    Path(__file__).parent.joinpath("data", "redteam.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
