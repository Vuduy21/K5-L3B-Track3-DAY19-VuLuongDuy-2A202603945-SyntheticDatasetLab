"""Lọc + đếm từ file runs. Mọi con số trong README lấy từ output của script này.

  python stats.py                          # mặc định data/runs.jsonl
  python stats.py --runs data/runs_mock.jsonl

Ghi ra (cùng thư mục với file runs, tiền tố theo tên file):
  kept.jsonl       lượt PASS, đã bỏ SQL trùng lặp trong cùng task
  rejected.jsonl   mọi lượt FAIL, kèm reason
  dpo_pairs.jsonl  task có cả PASS lẫn FAIL -> 1 cặp (chosen, rejected) mỗi task
  stats.json       toàn bộ số liệu
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path


def norm_sql(s):
    s = re.sub(r"--[^\n]*", " ", s or "")
    return re.sub(r"\s+", " ", s).strip().rstrip(";").strip().lower()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=str(Path(__file__).parent / "data" / "runs.jsonl"))
    args = ap.parse_args()
    runs_path = Path(args.runs)
    rows = [json.loads(l) for l in runs_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    prefix = "" if runs_path.stem == "runs" else runs_path.stem.replace("runs", "").strip("_") + "_"
    outdir = runs_path.parent

    # lượt api_error đã được chạy lại thành công thì bỏ dòng lỗi cũ
    ok_keys = {(r["task_id"], r["sample"], r["model"]) for r in rows if r["reason"] != "api_error"}
    rows = [r for r in rows
            if r["reason"] != "api_error" or (r["task_id"], r["sample"], r["model"]) not in ok_keys]
    api_err = [r for r in rows if r["reason"] == "api_error"]
    graded = [r for r in rows if r["reason"] != "api_error"]
    passed = [r for r in graded if r["passed"]]
    failed = [r for r in graded if not r["passed"]]

    # lọc trùng: mỗi task giữ mỗi SQL (chuẩn hoá) một lần
    seen, kept, dup = set(), [], 0
    for r in passed:
        key = (r["task_id"], norm_sql(r["sql"]))
        if key in seen:
            dup += 1
            continue
        seen.add(key)
        kept.append(r)

    by_task = defaultdict(list)
    for r in graded:
        by_task[r["task_id"]].append(r)
    cat = Counter()
    pairs = []
    for tid, rs in by_task.items():
        p = [r for r in rs if r["passed"]]
        f = [r for r in rs if not r["passed"]]
        if p and f:
            cat["mixed"] += 1
            pairs.append({"task_id": tid, "question": rs[0]["question"],
                          "chosen": p[0]["sql"], "rejected": f[0]["sql"] or f[0]["response"],
                          "rejected_reason": f[0]["reason"]})
        elif p:
            cat["all_pass"] += 1
        else:
            cat["all_fail"] += 1

    by_level = defaultdict(lambda: [0, 0])
    by_tpl = defaultdict(lambda: [0, 0])
    by_model_level = defaultdict(lambda: [0, 0])
    fail_by_model = defaultdict(Counter)
    for r in graded:
        mk = r["model"] + (f" (effort={r['reasoning_effort']})" if r.get("reasoning_effort") else "")
        by_model_level[(mk, "all")][0] += r["passed"]
        by_model_level[(mk, "all")][1] += 1
        by_model_level[(mk, f"L{r['level']}")][0] += r["passed"]
        by_model_level[(mk, f"L{r['level']}")][1] += 1
        if not r["passed"]:
            fail_by_model[mk][r["reason"]] += 1
        by_level[r["level"]][0] += r["passed"]
        by_level[r["level"]][1] += 1
        by_tpl[r["template"]][0] += r["passed"]
        by_tpl[r["template"]][1] += 1

    stats = {
        "runs_file": str(runs_path.name),
        "models": sorted({r["model"] for r in rows}),
        "n_tasks": len(by_task),
        "n_generated": len(rows),
        "n_api_error": len(api_err),
        "n_graded": len(graded),
        "n_pass": len(passed),
        "n_fail": len(failed),
        "pass_rate": round(len(passed) / len(graded), 3) if graded else None,
        "n_duplicate_pass_removed": dup,
        "n_kept": len(kept),
        "fail_reasons": dict(Counter(r["reason"] for r in failed).most_common()),
        "task_categories": dict(cat),
        "n_dpo_pairs": len(pairs),
        "pass_rate_by_level": {f"L{k}": f"{v[0]}/{v[1]}" for k, v in sorted(by_level.items())},
        "pass_rate_by_model": {
            m: {lv: f"{v[0]}/{v[1]}" for (mm, lv), v in sorted(by_model_level.items()) if mm == m}
            for m in sorted({mm for mm, _ in by_model_level})},
        "fail_reasons_by_model": {m: dict(c.most_common()) for m, c in fail_by_model.items()},
        "pass_rate_by_template": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_tpl.items())},
    }

    def dump(name, items):
        with (outdir / f"{prefix}{name}").open("w", encoding="utf-8") as fh:
            for it in items:
                fh.write(json.dumps(it, ensure_ascii=False) + "\n")

    dump("kept.jsonl", kept)
    dump("rejected.jsonl", failed)
    dump("dpo_pairs.jsonl", pairs)
    (outdir / f"{prefix}stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("\nVài mẫu bị loại:")
    shown = set()
    for r in failed:
        if r["reason"] in shown:
            continue
        shown.add(r["reason"])
        sql = (r["sql"] or (r["response"] or "")[:80]).replace("\n", " ")
        print(f"- [{r['reason']}] {r['task_id']}: {sql[:160]}")


if __name__ == "__main__":
    main()
