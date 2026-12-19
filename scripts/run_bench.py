"""Run all 80 tasks and print accuracy."""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.llm import load_env
from agent.run import run
from agent.score import score
from agent.variants import VARIANTS  # 变体池（消融实验的 6 个策略）

TASKS = ROOT / "data" / "tasks.jsonl"
OUTDIR = ROOT / "data" / "runs"


def load_tasks():
    lines = TASKS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only run the first N tasks")
    ap.add_argument("--tag", default="", help="optional tag in the output filename")
    ap.add_argument("--max-steps", type=int, default=10, help="max loop steps per task")
    ap.add_argument("--variant", default="v0_base", choices=sorted(VARIANTS), help="strategy variant")  # 从变体池选一个策略
    args = ap.parse_args()

    strategy = VARIANTS[args.variant]  # 变体配置 dict，注入 run() 的主循环

    tasks = load_tasks()
    if args.limit:
        tasks = tasks[: args.limit]

    model = load_env().get("LLM_MODEL", "?")
    rows = []
    t0 = time.time()
    for i, t in enumerate(tasks, 1):
        err = None
        for attempt in range(2):
            try:
                r = run(t["question"], max_steps=args.max_steps, strategy=strategy)
                err = None
                break
            except Exception as e:
                err = e
                time.sleep(2)

        if err is not None:
            rows.append({
                "id": t["id"], "type": t["type"], "question": t["question"], "gold": t["gold"],
                "answer": "", "correct": False, "steps": 0, "tokens": 0,
                "truncated": False, "forced_final": False, "obs_truncated": False,
                "run_id": None, "error": str(err),
            })
            print(f"[{i}/{len(tasks)}] {t['id']} {t['type']} ERR {err}", flush=True)
            continue

        correct = score(r["answer"], t["gold"])
        rows.append({
            "id": t["id"], "type": t["type"], "question": t["question"], "gold": t["gold"],
            "answer": r["answer"], "correct": correct, "steps": r["steps"],
            "tokens": r["tokens"], "truncated": r["truncated"],
            "forced_final": r["forced_final"], "obs_truncated": r["obs_truncated"],
            "run_id": r["run_id"],
        })
        mark = "OK" if correct else "XX"
        print(f"[{i}/{len(tasks)}] {t['id']} {t['type']} {mark} ans={r['answer']!r} gold={t['gold']!r} "
              f"steps={r['steps']} tok={r['tokens']} trunc={r['truncated']}", flush=True)

    n = len(rows)
    summary = {
        "model": model,
        "variant": args.variant,
        "max_steps": args.max_steps,
        "n": n,
        "accuracy": round(sum(x["correct"] for x in rows) / n, 3),
        "by_type": {},
        "avg_steps": round(sum(x["steps"] for x in rows) / n, 2),
        "truncated": sum(1 for x in rows if x["truncated"]),
        "total_tokens": sum(x["tokens"] for x in rows),
        "elapsed_s": round(time.time() - t0, 1),
    }
    for tp in ("A", "B", "C"):
        sub = [x for x in rows if x["type"] == tp]
        if sub:
            summary["by_type"][tp] = {"n": len(sub), "accuracy": round(sum(x["correct"] for x in sub) / len(sub), 3)}

    OUTDIR.mkdir(parents=True, exist_ok=True)
    tag = ("-" + args.tag) if args.tag else ""
    path = OUTDIR / f"bench-{time.strftime('%Y%m%d-%H%M%S')}{tag}.json"
    path.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("saved:", path)


if __name__ == "__main__":
    main()
