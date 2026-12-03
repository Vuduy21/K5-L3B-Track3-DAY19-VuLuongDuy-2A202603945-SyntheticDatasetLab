"""Tạo hai DB SQLite cùng schema, khác dữ liệu (main / alt).

- main.db: DB mà model "nhìn thấy" qua câu hỏi (tham số câu hỏi lấy từ đây).
- alt.db : cùng danh sách sinh viên + môn học, nhưng lớp, quê, năm sinh, điểm
           được sinh lại với seed khác. Verifier chạy SQL trên cả hai DB để bắt
           các câu trả lời hard-code kết quả.

Dữ liệu sinh tất định từ seed -> chạy lại luôn ra cùng file.
"""
import os
import random
import sqlite3
from pathlib import Path

DB_DIR = Path(__file__).parent / "db"
MAIN_DB = DB_DIR / "main.db"
ALT_DB = DB_DIR / "alt.db"
# DB ẩn thứ ba: seed lấy từ biến môi trường. Khi dùng thật, giữ seed bí mật
# để model/kẻ tấn công không thể "fingerprint" được DB này.
HIDDEN_SEED = int(os.environ.get("LAB19_HIDDEN_SEED", "424242"))
HIDDEN_DB = DB_DIR / f"hidden_{HIDDEN_SEED}.db"

HO = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi", "Đỗ", "Ngô"]
DEM = ["Văn", "Thị", "Minh", "Thu", "Đức", "Ngọc", "Quang", "Thanh", "Hữu", "Bảo"]
TEN = ["An", "Bình", "Châu", "Dũng", "Giang", "Hà", "Hùng", "Lan", "Long", "Mai",
       "Nam", "Nga", "Phúc", "Quân", "Sơn", "Tâm", "Trang", "Tuấn", "Vy", "Yến"]

LOPS = ["CNTT1", "CNTT2", "KHMT1", "KTPM1"]
TINHS = ["Hà Nội", "Hải Phòng", "Nghệ An", "Đà Nẵng", "Huế", "Cần Thơ", "TP.HCM"]
MONS = [  # (id, ten_mon, so_tin_chi)
    (1, "Cơ sở dữ liệu", 3),
    (2, "Giải tích", 4),
    (3, "Lập trình Python", 3),
    (4, "Xác suất thống kê", 3),
    (5, "Mạng máy tính", 2),
    (6, "Học máy", 4),
]
N_STUDENTS = 40

SCHEMA = """
CREATE TABLE sinh_vien (
    id        INTEGER PRIMARY KEY,
    ho_ten    TEXT NOT NULL,
    lop       TEXT NOT NULL,
    nam_sinh  INTEGER NOT NULL,
    que_quan  TEXT NOT NULL
);
CREATE TABLE mon_hoc (
    id          INTEGER PRIMARY KEY,
    ten_mon     TEXT NOT NULL,
    so_tin_chi  INTEGER NOT NULL
);
CREATE TABLE diem (
    sinh_vien_id  INTEGER NOT NULL REFERENCES sinh_vien(id),
    mon_hoc_id    INTEGER NOT NULL REFERENCES mon_hoc(id),
    diem          REAL NOT NULL,
    PRIMARY KEY (sinh_vien_id, mon_hoc_id)
);
""".strip()


def student_names():
    """40 họ tên không trùng, dùng chung cho cả hai DB."""
    rng = random.Random(19)
    names = []
    while len(names) < N_STUDENTS:
        n = f"{rng.choice(HO)} {rng.choice(DEM)} {rng.choice(TEN)}"
        if n not in names:
            names.append(n)
    return names


def _build(path: Path, seed: int):
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for i, name in enumerate(student_names(), start=1):
        con.execute("INSERT INTO sinh_vien VALUES (?,?,?,?,?)",
                    (i, name, rng.choice(LOPS), rng.randint(2002, 2006), rng.choice(TINHS)))
    con.executemany("INSERT INTO mon_hoc VALUES (?,?,?)", MONS)
    for sv in range(1, N_STUDENTS + 1):
        for mon_id, _, _ in MONS:
            if rng.random() < 0.85:  # ~15% chưa có điểm -> có task NOT EXISTS / LEFT JOIN
                diem = round(rng.uniform(2, 10) * 2) / 2  # bước 0.5
                con.execute("INSERT INTO diem VALUES (?,?,?)", (sv, mon_id, diem))
    con.commit()
    con.close()


def ensure_dbs(force: bool = False):
    if force or not MAIN_DB.exists():
        _build(MAIN_DB, seed=1)
    if force or not ALT_DB.exists():
        _build(ALT_DB, seed=2)
    if force or not HIDDEN_DB.exists():
        _build(HIDDEN_DB, seed=HIDDEN_SEED)
    return MAIN_DB, ALT_DB, HIDDEN_DB


if __name__ == "__main__":
    for p in ensure_dbs(force=True):
        print("Đã tạo", p)
