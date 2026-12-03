"""Xuất dữ liệu cho trang kết quả (dashboard). Chỉ đổi định dạng, không đếm/lọc gì.

  python export_ui.py   -> data/ui/runs.json, data/ui/pilots.json  (redteam: data/redteam.json)
"""
import json
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "data" / "ui"
SHORT = {"openai/gpt-oss-20b": "gpt-oss-20b", "allam-2-7b": "allam-2-7b"}


def rows_of(path, extra=None):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        model = SHORT.get(r["model"], r["model"])
        out.append({
            "run_id": f"{r['task_id']}-{model}-{r['sample']}",
            "task_id": r["task_id"], "template": r["template"], "level": f"L{r['level']}",
            "model": model, "sample": r["sample"],
            "verdict": "PASS" if r["passed"] else "FAIL", "reason": r["reason"],
            "question": r["question"], "sql": r["sql"] or "", "response": (r["response"] or "")[:600],
            "ref_sql": r["ref_sql"],
            **(extra or {}),
        })
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    runs = rows_of(HERE / "data" / "runs.jsonl")
    (OUT / "runs.json").write_text(json.dumps(runs, ensure_ascii=False), encoding="utf-8")

    pilots = []
    # lần đo đầu: 10 task đầu của gpt-oss trong runs.jsonl (seed 0–9 chạy trước khi có L4)
    pilots += [dict(r, pilot="1 · gpt-oss-20b, L1–L3") for r in runs
               if r["model"] == "gpt-oss-20b" and int(r["task_id"][1:]) < 10]
    for fname, label in [("gptoss20b_L4.jsonl", "2 · gpt-oss-20b, L4"),
                         ("gptoss20b_effort-low_L3-L4.jsonl", "3 · gpt-oss-20b effort=low, L3–L4"),
                         ("allam7b_L1-L4.jsonl", "4 · allam-2-7b, L1–L4")]:
        for r in rows_of(HERE / "data" / "pilots" / fname, {"pilot": label}):
            r["run_id"] = f"{label[0]}-{r['run_id']}"
            pilots.append(r)
    (OUT / "pilots.json").write_text(json.dumps(pilots, ensure_ascii=False), encoding="utf-8")
    print(f"runs: {len(runs)} dòng, pilots: {len(pilots)} dòng -> {OUT}")


if __name__ == "__main__":
    main()
