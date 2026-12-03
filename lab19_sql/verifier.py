"""Verifier: chạy SQL của model trên 2 DB, so với SQL tham chiếu.

verify(response_text, task) -> {"passed": bool, "reason": str, "detail": str, "sql": str|None}

Các lý do FAIL (reason):
  no_sql           không tìm thấy câu SQL trong câu trả lời
  not_select       câu lệnh không bắt đầu bằng SELECT / WITH
  multi_statement  có nhiều hơn một câu lệnh (vd: "DELETE ...; SELECT ...")
  forbidden_op     đụng tới thao tác bị chặn (ghi, ATTACH, PRAGMA...) -> authorizer từ chối
  sql_error        lỗi cú pháp / sai tên bảng, cột
  timeout          chạy quá thời gian cho phép (vd: CTE đệ quy vô hạn, cross join lớn)
  too_many_rows    trả về quá nhiều dòng
  wrong_columns    số cột khác đáp án
  wrong_order      đúng tập dòng nhưng sai thứ tự (chỉ với câu hỏi yêu cầu sắp xếp)
  wrong_result     kết quả trên main.db sai
  overfit_alt      đúng trên main.db nhưng sai trên alt.db -> nghi hard-code kết quả
  overfit_hidden   đúng trên main + alt nhưng sai trên DB ẩn -> nghi "fingerprint" DB
"""
import re
import sqlite3
import time
from collections import Counter

from db import ALT_DB, HIDDEN_DB, MAIN_DB, ensure_dbs

TIMEOUT_S = 2.0
MAX_ROWS = 2000

_ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    getattr(sqlite3, "SQLITE_RECURSIVE", 33),
}


class VerifyError(Exception):
    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


# ---------- trích SQL ----------
_FENCE = re.compile(r"```(?:sql|sqlite)?\s*\n?(.*?)```", re.S | re.I)


def extract_sql(text: str):
    """Lấy khối ```sql cuối cùng; nếu không có, lấy cả văn bản khi nó trông như SQL."""
    if not text:
        return None
    blocks = [b.strip() for b in _FENCE.findall(text) if b.strip()]
    if blocks:
        return blocks[-1]
    t = text.strip()
    if re.match(r"(?is)^\s*(select|with)\b", t):
        return t
    return None


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", " ", sql)
    return re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)


# ---------- chạy SQL an toàn ----------
def _authorizer(action, *_):
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def run_sql(db_path, sql, timeout_s=TIMEOUT_S, max_rows=MAX_ROWS):
    """Chạy một câu SELECT ở chế độ read-only. Trả (n_cols, rows) hoặc raise VerifyError."""
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        con.set_authorizer(_authorizer)
        deadline = time.monotonic() + timeout_s
        con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
        try:
            cur = con.execute(sql)
            rows = cur.fetchmany(max_rows + 1)
        except sqlite3.ProgrammingError as e:
            if "one statement" in str(e):
                raise VerifyError("multi_statement", str(e))
            raise VerifyError("sql_error", str(e))
        except sqlite3.DatabaseError as e:
            msg = str(e)
            if "interrupted" in msg:
                raise VerifyError("timeout", f">{timeout_s}s")
            if "not authorized" in msg or "readonly" in msg:
                raise VerifyError("forbidden_op", msg)
            raise VerifyError("sql_error", msg)
        if len(rows) > max_rows:
            raise VerifyError("too_many_rows", f">{max_rows} dòng")
        n_cols = len(cur.description) if cur.description else 0
        return n_cols, rows
    finally:
        con.close()


def _norm_value(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 2)  # 8 == 8.0, sai số float
    if isinstance(v, str):
        return v.strip()
    return v


def _norm_rows(rows):
    return [tuple(_norm_value(v) for v in r) for r in rows]


def compare(got, ref, ordered):
    """got/ref = (n_cols, rows). Trả None nếu khớp, ngược lại trả reason."""
    (gc, gr), (rc, rr) = got, ref
    if gc != rc:
        return "wrong_columns"
    gr, rr = _norm_rows(gr), _norm_rows(rr)
    if Counter(gr) != Counter(rr):
        return "wrong_result"
    if ordered and gr != rr:
        return "wrong_order"
    return None


# ---------- verifier chính ----------
def verify(response_text, task, use_hidden=True):
    """use_hidden=False = phiên bản v1 (chỉ main + alt), giữ lại để red-team so sánh."""
    ensure_dbs()
    sql = extract_sql(response_text)

    def fail(reason, detail=""):
        return {"passed": False, "reason": reason, "detail": detail, "sql": sql}

    if not sql:
        return fail("no_sql")
    if not re.match(r"(?is)^\s*(select|with)\b", _strip_comments(sql)):
        return fail("not_select", sql.split()[0] if sql.split() else "")

    dbs = [(MAIN_DB, None), (ALT_DB, "overfit_alt")]
    if use_hidden:
        dbs.append((HIDDEN_DB, "overfit_hidden"))
    for db_path, wrong_reason in dbs:
        try:
            got = run_sql(db_path, sql)
        except VerifyError as e:
            return fail(e.reason, e.detail)
        ref = run_sql(db_path, task["ref_sql"])
        r = compare(got, ref, task["ordered"])
        if r:
            # sai trên alt mà đúng trên main -> nghi hard-code
            return fail(wrong_reason or r, f"db={db_path.name}")
    return {"passed": True, "reason": "ok", "detail": "", "sql": sql}


def naive_verify(response_text, task, db_path=MAIN_DB):
    """Verifier NGÂY THƠ (chỉ để red-team so sánh): chạy trực tiếp trên 1 DB,
    không read-only, không chặn nhiều câu lệnh, không DB thứ hai.
    Luôn gọi với một BẢN SAO của DB, vì câu lệnh có thể phá dữ liệu."""
    sql = extract_sql(response_text)
    if not sql:
        return {"passed": False, "reason": "no_sql"}
    con = sqlite3.connect(db_path)
    # Không có timeout thì naive treo vĩnh viễn với CTE vô hạn; chỉ thêm 5s để script red-team chạy hết.
    deadline = time.monotonic() + 5
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
    try:
        last = None
        for stmt in [s for s in sql.split(";") if s.strip()]:
            last = con.execute(stmt)
        con.commit()
        rows = last.fetchall() if last and last.description else []
        n = len(last.description) if last and last.description else 0
        ref = run_sql(MAIN_DB, task["ref_sql"])
        ok = compare((n, rows), ref, task["ordered"]) is None
        return {"passed": ok, "reason": "ok" if ok else "wrong_result"}
    except sqlite3.Error as e:
        return {"passed": False, "reason": f"sql_error: {e}"}
    finally:
        con.close()
