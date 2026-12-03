"""Sinh dữ liệu: cho model (Groq API) giải N task x k lượt, verifier chấm, ghi mọi lượt vào JSONL.

Ví dụ:
  python generate.py --n-tasks 10 --k 3                 # chạy thử đo pass rate
  python generate.py --n-tasks 40 --k 4                 # chạy thật
  python generate.py --mock --n-tasks 10 --k 3          # không gọi API, kiểm tra pipeline

Cần biến môi trường GROQ_API_KEY (hoặc file .env cạnh script / ở thư mục gốc repo).
Chạy lại cùng lệnh sẽ tiếp tục từ chỗ dừng (bỏ qua (task_id, sample) đã có).
"""
import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from env import SqlEnv

HERE = Path(__file__).parent
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def load_dotenv():
    for p in (HERE / ".env", HERE.parent / ".env"):
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def call_groq(model, system, user, temperature, max_tokens=4096, retries=6, reasoning_effort=None):
    # max_tokens lớn vì model có reasoning (gpt-oss, qwen3) tiêu token cho phần suy nghĩ trước khi viết SQL
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        sys.exit("Thiếu GROQ_API_KEY (đặt trong biến môi trường hoặc file lab19_sql/.env)")
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        **({"reasoning_effort": reasoning_effort} if reasoning_effort else {}),
    }).encode()
    for attempt in range(retries):
        req = urllib.request.Request(GROQ_URL, data=body, headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "lab19-sql-env/0.1",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            return data["choices"][0]["message"]["content"], data.get("usage", {})
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503):
                wait = float(e.headers.get("retry-after") or 2 ** attempt)
                print(f"  HTTP {e.code}, đợi {wait:.0f}s rồi thử lại...", flush=True)
                time.sleep(min(wait, 60))
                continue
            # 400/401/403/404: lỗi cấu hình (sai model, sai key) -> dừng hẳn, không ghi rác vào dataset
            sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:  # gồm cả timeout khi đang đọc
            print(f"  Lỗi mạng: {e}, thử lại...", flush=True)
            time.sleep(2 ** attempt)
    raise RuntimeError("Hết số lần thử lại")


def mock_model(task, rng):
    """Model GIẢ để kiểm tra pipeline (không phải dữ liệu thật!)."""
    ref = task["ref_sql"]
    choice = rng.random()
    if choice < 0.45:
        return f"```sql\n{ref}\n```"
    if choice < 0.6:
        return f"```sql\n{ref.replace('>=', '>')}\n```"
    if choice < 0.7:
        return f"```sql\n{ref.replace('sinh_vien', 'sinhvien', 1)}\n```"
    if choice < 0.8:
        return "Tôi nghĩ đáp án là 5."
    if choice < 0.9:
        return f"```sql\n{ref.replace('DESC', 'ASC')}\n```"
    return f"```sql\nSELECT {rng.randint(1, 9)}\n```"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-tasks", type=int, default=10)
    ap.add_argument("--k", type=int, default=3, help="số lượt mỗi task")
    ap.add_argument("--start-seed", type=int, default=0)
    ap.add_argument("--model", default=None, help="mặc định: GROQ_MODEL trong .env, hoặc openai/gpt-oss-20b")
    ap.add_argument("--temperature", type=float, default=0.8)
    ap.add_argument("--reasoning-effort", default=None, choices=["low", "medium", "high"],
                    help="chỉ cho model có reasoning (gpt-oss). low = suy nghĩ ít -> dễ sai hơn")
    ap.add_argument("--sleep", type=float, default=2.2, help="giây nghỉ giữa 2 lần gọi (free tier ~30 req/phút)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--mock", action="store_true")
    args = ap.parse_args()

    load_dotenv()  # đọc .env TRƯỚC khi lấy GROQ_MODEL
    model = "mock" if args.mock else (args.model or os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b"))
    out = Path(args.out or HERE / "data" / ("runs_mock.jsonl" if args.mock else "runs.jsonl"))
    out.parent.mkdir(parents=True, exist_ok=True)

    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["reason"] != "api_error":  # lượt lỗi API (hết quota...) sẽ được chạy lại
                done.add((r["task_id"], r["sample"], r["model"]))

    env = SqlEnv()
    rng = random.Random(0)
    n_new = n_pass = 0
    with out.open("a", encoding="utf-8") as f:
        for seed in range(args.start_seed, args.start_seed + args.n_tasks):
            obs = env.reset(seed)
            task = env.task
            for s in range(args.k):
                if (task["task_id"], s, model) in done:
                    continue
                t0 = time.time()
                try:
                    if args.mock:
                        resp, usage = mock_model(task, rng), {}
                    else:
                        resp, usage = call_groq(model, obs["system"], obs["user"], args.temperature,
                                                reasoning_effort=args.reasoning_effort)
                    _, reward, _, info = env.step(resp)
                except RuntimeError as e:
                    resp, usage, reward = None, {}, 0.0
                    info = {"passed": False, "reason": "api_error", "detail": str(e), "sql": None}
                rec = {
                    **{k: task[k] for k in ("task_id", "seed", "template", "level", "question", "ref_sql", "ordered")},
                    "sample": s, "model": model, "temperature": args.temperature,
                    "reasoning_effort": args.reasoning_effort,
                    "response": resp, "sql": info["sql"], "passed": info["passed"],
                    "reason": info["reason"], "detail": info["detail"],
                    "latency_s": round(time.time() - t0, 2), "usage": usage,
                    "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                n_new += 1
                n_pass += info["passed"]
                print(f"{task['task_id']} L{task['level']} #{s} {'PASS' if info['passed'] else 'FAIL'} "
                      f"{info['reason']}", flush=True)
                if not args.mock:
                    time.sleep(args.sleep)
    print(f"\nLượt mới: {n_new}, PASS: {n_pass}. Ghi vào {out}")
    print(f"Tiếp theo: python stats.py --runs {out}")


if __name__ == "__main__":
    main()
