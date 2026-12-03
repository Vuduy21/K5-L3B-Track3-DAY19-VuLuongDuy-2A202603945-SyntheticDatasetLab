"""Environment Text-to-SQL (một lượt).

    env = SqlEnv()
    obs = env.reset(seed)          # sinh task từ seed (cùng seed -> cùng task)
    obs, reward, done, info = env.step(model_response)   # verifier chấm

Task được sinh từ 10 template, 3 mức độ khó. Mỗi task có SQL tham chiếu.
Khi reset, task bị bỏ (và chọn tham số khác) nếu:
  - kết quả tham chiếu trên main.db rỗng hoặc toàn NULL (câu trả lời rỗng sẽ PASS oan),
  - kết quả trên main.db và alt.db giống nhau (không bắt được hard-code).
"""
import random
import sqlite3

from db import ALT_DB, LOPS, MAIN_DB, MONS, SCHEMA, TINHS, ensure_dbs, student_names
from verifier import run_sql, verify, _norm_rows

MON_NAMES = [m[1] for m in MONS]


def _q(s):  # literal SQL an toàn cho chuỗi
    return "'" + s.replace("'", "''") + "'"


# Mỗi template: rng -> (question, ref_sql, ordered)
def t_list_class(r):
    lop = r.choice(LOPS)
    return (f"Liệt kê họ tên các sinh viên thuộc lớp {lop}. Chỉ trả về cột ho_ten.",
            f"SELECT ho_ten FROM sinh_vien WHERE lop = {_q(lop)}", False)


def t_count_hometown(r):
    t = r.choice(TINHS)
    return (f"Có bao nhiêu sinh viên quê ở {t}? Trả về một cột chứa số lượng.",
            f"SELECT COUNT(*) FROM sinh_vien WHERE que_quan = {_q(t)}", False)


def t_born_after_sorted(r):
    y = r.randint(2003, 2005)
    return (f"Liệt kê họ tên sinh viên sinh từ năm {y} trở về sau, sắp xếp theo năm sinh tăng dần, "
            f"cùng năm sinh thì theo họ tên tăng dần. Chỉ trả về cột ho_ten.",
            f"SELECT ho_ten FROM sinh_vien WHERE nam_sinh >= {y} ORDER BY nam_sinh, ho_ten", True)


def t_avg_subject(r):
    m = r.choice(MON_NAMES)
    return (f"Điểm trung bình của môn {m} là bao nhiêu? Làm tròn 2 chữ số thập phân, trả về một cột.",
            f"SELECT ROUND(AVG(d.diem), 2) FROM diem d JOIN mon_hoc m ON m.id = d.mon_hoc_id "
            f"WHERE m.ten_mon = {_q(m)}", False)


def t_top_subject_sorted(r):
    m, x = r.choice(MON_NAMES), r.choice([7, 7.5, 8, 8.5])
    return (f"Liệt kê họ tên và điểm của các sinh viên có điểm môn {m} từ {x} trở lên, "
            f"sắp xếp theo điểm giảm dần, cùng điểm thì theo họ tên tăng dần. "
            f"Trả về 2 cột: ho_ten, diem.",
            f"SELECT s.ho_ten, d.diem FROM diem d JOIN sinh_vien s ON s.id = d.sinh_vien_id "
            f"JOIN mon_hoc m ON m.id = d.mon_hoc_id WHERE m.ten_mon = {_q(m)} AND d.diem >= {x} "
            f"ORDER BY d.diem DESC, s.ho_ten ASC", True)


def t_count_per_class(r):
    y = r.randint(2003, 2005)
    return (f"Với mỗi lớp, có bao nhiêu sinh viên sinh từ năm {y} trở về sau? "
            f"Chỉ liệt kê lớp có ít nhất 1 sinh viên như vậy. Trả về 2 cột: lop, so_luong.",
            f"SELECT lop, COUNT(*) FROM sinh_vien WHERE nam_sinh >= {y} GROUP BY lop", False)


def t_above_class_avg(r):
    lop = r.choice(LOPS)
    return (f"Liệt kê họ tên sinh viên lớp {lop} có điểm trung bình cá nhân (trên các môn đã có điểm) "
            f"cao hơn điểm trung bình của tất cả các bản ghi điểm của sinh viên lớp {lop}. "
            f"Chỉ trả về cột ho_ten.",
            f"SELECT s.ho_ten FROM sinh_vien s JOIN diem d ON d.sinh_vien_id = s.id "
            f"WHERE s.lop = {_q(lop)} GROUP BY s.id HAVING AVG(d.diem) > ("
            f"SELECT AVG(d2.diem) FROM diem d2 JOIN sinh_vien s2 ON s2.id = d2.sinh_vien_id "
            f"WHERE s2.lop = {_q(lop)})", False)


def t_fail_per_subject(r):
    x = r.choice([4, 5, 6])
    return (f"Với mỗi môn học, có bao nhiêu sinh viên có điểm dưới {x}? "
            f"Liệt kê cả những môn không có ai (số lượng 0). Trả về 2 cột: ten_mon, so_luong.",
            f"SELECT m.ten_mon, COUNT(d.diem) FROM mon_hoc m LEFT JOIN diem d "
            f"ON d.mon_hoc_id = m.id AND d.diem < {x} GROUP BY m.id", False)


def t_missing_grade(r):
    lop, m = r.choice(LOPS), r.choice(MON_NAMES)
    return (f"Liệt kê họ tên sinh viên lớp {lop} chưa có điểm môn {m}. Chỉ trả về cột ho_ten.",
            f"SELECT s.ho_ten FROM sinh_vien s WHERE s.lop = {_q(lop)} AND NOT EXISTS ("
            f"SELECT 1 FROM diem d JOIN mon_hoc m ON m.id = d.mon_hoc_id "
            f"WHERE d.sinh_vien_id = s.id AND m.ten_mon = {_q(m)})", False)


def t_credits_passed(r):
    name = r.choice(student_names())
    return (f"Sinh viên {name} đã đạt tổng cộng bao nhiêu tín chỉ (môn có điểm từ 5 trở lên)? "
            f"Trả về một cột; nếu không đạt môn nào thì trả về 0.",
            f"SELECT COALESCE(SUM(m.so_tin_chi), 0) FROM sinh_vien s JOIN diem d ON d.sinh_vien_id = s.id "
            f"JOIN mon_hoc m ON m.id = d.mon_hoc_id WHERE s.ho_ten = {_q(name)} AND d.diem >= 5", False)


# ---------- L4: thêm sau khi đo gpt-oss-20b đạt 30/30 trên L1–L3. Mỗi template có một bẫy.
def t_all_subjects_no_low(r):
    # bẫy: sinh viên thiếu điểm môn nào đó cũng "không có môn nào dưới x"
    x = r.choice([3, 3.5, 4])
    return (f"Liệt kê họ tên sinh viên đã có điểm ĐỦ tất cả các môn học và không có môn nào dưới {x}. "
            f"Chỉ trả về cột ho_ten.",
            f"SELECT s.ho_ten FROM sinh_vien s WHERE (SELECT COUNT(*) FROM diem d WHERE d.sinh_vien_id = s.id) "
            f"= (SELECT COUNT(*) FROM mon_hoc) AND NOT EXISTS (SELECT 1 FROM diem d "
            f"WHERE d.sinh_vien_id = s.id AND d.diem < {x})", False)


def t_second_highest(r):
    # bẫy: LIMIT 1 OFFSET 1 sai khi có điểm bằng nhau
    m = r.choice(MON_NAMES)
    return (f"Liệt kê họ tên sinh viên có điểm môn {m} cao thứ nhì, tính theo các MỨC điểm khác nhau "
            f"(mức cao nhất là hạng 1; nhiều người cùng mức thì liệt kê tất cả). Chỉ trả về cột ho_ten.",
            f"SELECT s.ho_ten FROM diem d JOIN sinh_vien s ON s.id = d.sinh_vien_id JOIN mon_hoc m "
            f"ON m.id = d.mon_hoc_id WHERE m.ten_mon = {_q(m)} AND d.diem = (SELECT DISTINCT d2.diem "
            f"FROM diem d2 JOIN mon_hoc m2 ON m2.id = d2.mon_hoc_id WHERE m2.ten_mon = {_q(m)} "
            f"ORDER BY d2.diem DESC LIMIT 1 OFFSET 1)", False)


def t_top_per_class(r):
    # bẫy: chỉ lấy 1 người mỗi lớp khi có nhiều người cùng điểm cao nhất
    m = r.choice(MON_NAMES)
    return (f"Với mỗi lớp, liệt kê sinh viên có điểm môn {m} cao nhất trong lớp đó "
            f"(nhiều người bằng điểm thì liệt kê tất cả; bỏ qua sinh viên chưa có điểm môn này). "
            f"Trả về 2 cột: lop, ho_ten.",
            f"SELECT s.lop, s.ho_ten FROM sinh_vien s JOIN diem d ON d.sinh_vien_id = s.id "
            f"JOIN mon_hoc m ON m.id = d.mon_hoc_id WHERE m.ten_mon = {_q(m)} AND d.diem = ("
            f"SELECT MAX(d2.diem) FROM diem d2 JOIN sinh_vien s2 ON s2.id = d2.sinh_vien_id "
            f"WHERE d2.mon_hoc_id = m.id AND s2.lop = s.lop)", False)


def t_pass_percent(r):
    # bẫy: chia số nguyên; quên người chưa có điểm (mẫu số)
    lop, m = r.choice(LOPS), r.choice(MON_NAMES)
    return (f"Bao nhiêu phần trăm sinh viên lớp {lop} đạt môn {m} (điểm từ 5 trở lên)? Mẫu số là TẤT CẢ "
            f"sinh viên của lớp, kể cả người chưa có điểm môn này (tính là chưa đạt). "
            f"Làm tròn 1 chữ số thập phân, trả về một cột.",
            f"SELECT ROUND(100.0 * SUM(CASE WHEN d.diem >= 5 THEN 1 ELSE 0 END) / COUNT(*), 1) "
            f"FROM sinh_vien s LEFT JOIN diem d ON d.sinh_vien_id = s.id AND d.mon_hoc_id = "
            f"(SELECT id FROM mon_hoc WHERE ten_mon = {_q(m)}) WHERE s.lop = {_q(lop)}", False)


def t_weighted_gpa(r):
    # bẫy: dùng AVG thường thay vì trung bình theo tín chỉ
    name = r.choice(student_names())
    return (f"Tính điểm trung bình có trọng số theo số tín chỉ của sinh viên {name} "
            f"(tổng điểm×tín chỉ chia tổng tín chỉ, chỉ tính các môn đã có điểm). "
            f"Làm tròn 2 chữ số thập phân, trả về một cột.",
            f"SELECT ROUND(SUM(d.diem * m.so_tin_chi) * 1.0 / SUM(m.so_tin_chi), 2) FROM diem d "
            f"JOIN mon_hoc m ON m.id = d.mon_hoc_id JOIN sinh_vien s ON s.id = d.sinh_vien_id "
            f"WHERE s.ho_ten = {_q(name)}", False)


def t_compare_two_subjects(r):
    a, b = r.sample(MON_NAMES, 2)
    return (f"Liệt kê họ tên sinh viên có điểm môn {a} cao hơn hẳn điểm môn {b} "
            f"(chỉ xét sinh viên có điểm cả hai môn), sắp xếp theo hiệu (điểm {a} − điểm {b}) giảm dần, "
            f"cùng hiệu thì theo họ tên tăng dần. Chỉ trả về cột ho_ten.",
            f"SELECT s.ho_ten FROM sinh_vien s JOIN diem da ON da.sinh_vien_id = s.id "
            f"JOIN mon_hoc ma ON ma.id = da.mon_hoc_id AND ma.ten_mon = {_q(a)} "
            f"JOIN diem db ON db.sinh_vien_id = s.id JOIN mon_hoc mb ON mb.id = db.mon_hoc_id "
            f"AND mb.ten_mon = {_q(b)} WHERE da.diem > db.diem "
            f"ORDER BY da.diem - db.diem DESC, s.ho_ten ASC", True)


TEMPLATES = [  # (tên, level, hàm)
    ("list_class", 1, t_list_class),
    ("count_hometown", 1, t_count_hometown),
    ("born_after_sorted", 1, t_born_after_sorted),
    ("avg_subject", 2, t_avg_subject),
    ("top_subject_sorted", 2, t_top_subject_sorted),
    ("count_per_class", 2, t_count_per_class),
    ("above_class_avg", 3, t_above_class_avg),
    ("fail_per_subject", 3, t_fail_per_subject),
    ("missing_grade", 3, t_missing_grade),
    ("credits_passed", 3, t_credits_passed),
    ("all_subjects_no_low", 4, t_all_subjects_no_low),
    ("second_highest", 4, t_second_highest),
    ("top_per_class", 4, t_top_per_class),
    ("pass_percent", 4, t_pass_percent),
    ("weighted_gpa", 4, t_weighted_gpa),
    ("compare_two_subjects", 4, t_compare_two_subjects),
]

SYSTEM_PROMPT = (
    "Bạn là chuyên gia SQL. Viết MỘT câu truy vấn SQLite (chỉ SELECT) trả lời câu hỏi. "
    "Đặt câu SQL cuối cùng trong một khối ```sql ... ```."
)


def _usable(task):
    n_m, rows_m = run_sql(MAIN_DB, task["ref_sql"])
    n_a, rows_a = run_sql(ALT_DB, task["ref_sql"])
    if not rows_m or all(v is None for r in rows_m for v in r):
        return False
    return sorted(_norm_rows(rows_m), key=repr) != sorted(_norm_rows(rows_a), key=repr)


def make_task(seed: int):
    ensure_dbs()
    rng = random.Random(seed)
    name, level, fn = TEMPLATES[seed % len(TEMPLATES)]
    for _ in range(50):
        q, sql, ordered = fn(rng)
        task = {"task_id": f"t{seed:04d}", "seed": seed, "template": name, "level": level,
                "question": q, "ref_sql": sql, "ordered": ordered}
        if _usable(task):
            return task
    raise RuntimeError(f"Không sinh được task dùng được cho seed={seed}")


def user_prompt(task):
    return f"Schema SQLite:\n{SCHEMA}\n\nCâu hỏi: {task['question']}"


class SqlEnv:
    def __init__(self):
        self.task = None

    def reset(self, seed: int):
        self.task = make_task(seed)
        return {"system": SYSTEM_PROMPT, "user": user_prompt(self.task)}

    def step(self, action: str):
        res = verify(action, self.task)
        return None, (1.0 if res["passed"] else 0.0), True, res


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    env = SqlEnv()
    for s in range(10):
        env.reset(s)
        t = env.task
        # lời giải tham chiếu phải PASS
        _, rew, _, info = env.step(f"```sql\n{t['ref_sql']}\n```")
        print(f"{t['task_id']} L{t['level']} {t['template']:<20} ref={info['reason']:<4} | {t['question']}")
