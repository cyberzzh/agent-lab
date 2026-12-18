"""Run the 80 tasks on smolagents' ToolCallingAgent (domain B)."""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from smolagents import LogLevel, ToolCallingAgent
from agent.llm import load_env
from agent.score import score
from agent.smolagents_adapter import DeepSeekModel, QueryTool, StatsTool

TASKS = ROOT / "data" / "tasks.jsonl"
OUTDIR = ROOT / "data" / "runs"


def load_tasks():
    lines = TASKS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", default="")
    ap.add_argument("--max-steps", type=int, default=10)
    ap.add_argument("--resume", default="", help="existing result json; rerun only error rows")
    args = ap.parse_args()

    tasks = load_tasks()
    if args.limit:
        tasks = tasks[: args.limit]

    existing = {}
    if args.resume:
        prev = json.loads(Path(args.resume).read_text(encoding="utf-8"))
        # 只缓存非 error 的行，让 error 行重跑。注意 max_steps_error(截断) 也非 error，会被直接复用、不重跑。
        existing = {r["id"]: r for r in prev["rows"] if r.get("state") != "error"}

    env = load_env()
    model = DeepSeekModel(env["LLM_BASE_URL"], env["LLM_API_KEY"], env["LLM_MODEL"])
    rows = []
    t0 = time.time()
    for i, t in enumerate(tasks, 1):
        if t["id"] in existing:
            rows.append(existing[t["id"]])
            print(f"[{i}/{len(tasks)}] {t['id']} cached", flush=True)
            continue
        # 每题新建一个 agent：smolagents 的 memory 是实例状态，复用同一实例会把上一题的对话/步骤带进来(串题)。
        agent = ToolCallingAgent(
            tools=[QueryTool(), StatsTool()],
            model=model,
            max_steps=args.max_steps,
            verbosity_level=LogLevel.OFF,
            instructions=(
                "你是一个会用工具的 agent。你只能通过工具查数据，不要凭记忆回答。\n"
                "数据表：data/table.csv（列：name, dept, hire_year, salary）。所有问题都查这张表。"
            ),
        )
        try:
            # return_full_result=True 才返回 RunResult(output/state/token_usage/steps)；reset=True 清空 memory。
            res = agent.run(t["question"], return_full_result=True, reset=True)
            answer = str(res.output).strip() if res.output is not None else ""
            correct = score(answer, t["gold"])
            usage = res.token_usage
            tokens = usage.total_tokens if usage else 0
            # res.steps 混着 TaskStep/FinalAnswerStep/ActionStep，只有 ActionStep 有 step_number，用它数动作步数。
            steps = sum(1 for s in res.steps if "step_number" in s)
            # state=success 只表示 loop 正常结束，不等于答对；对错只由上面的 score() 决定。
            rows.append({
                "id": t["id"], "type": t["type"], "question": t["question"], "gold": t["gold"],
                "answer": answer, "correct": correct, "steps": steps, "tokens": tokens,
                "state": res.state, "truncated": res.state == "max_steps_error",
            })
            print(f"[{i}/{len(tasks)}] {t['id']} {t['type']} {'OK' if correct else 'XX'} "
                  f"ans={answer!r} gold={t['gold']!r} steps={steps} tok={tokens} state={res.state}", flush=True)
        except Exception as e:
            rows.append({
                "id": t["id"], "type": t["type"], "question": t["question"], "gold": t["gold"],
                "answer": "", "correct": False, "steps": 0, "tokens": 0,
                "state": "error", "truncated": False, "error": str(e),
            })
            print(f"[{i}/{len(tasks)}] {t['id']} {t['type']} ERR {e}", flush=True)

    n = len(rows)
    summary = {
        "executor": "smolagents ToolCallingAgent",
        "model": env.get("LLM_MODEL", "?"),
        "max_steps": args.max_steps,
        "n": n,
        "accuracy": round(sum(x["correct"] for x in rows) / n, 3),
        "by_type": {},
        "avg_steps": round(sum(x["steps"] for x in rows) / n, 2),
        "truncated": sum(1 for x in rows if x["truncated"]),
        "errors": sum(1 for x in rows if x["state"] == "error"),
        "total_tokens": sum(x["tokens"] for x in rows),
        "elapsed_s": round(time.time() - t0, 1),
    }
    for tp in ("A", "B", "C"):
        sub = [x for x in rows if x["type"] == tp]
        if sub:
            summary["by_type"][tp] = {"n": len(sub), "accuracy": round(sum(x["correct"] for x in sub) / len(sub), 3)}

    OUTDIR.mkdir(parents=True, exist_ok=True)
    tag = ("-" + args.tag) if args.tag else ""
    path = OUTDIR / f"smol-{time.strftime('%Y%m%d-%H%M%S')}{tag}.json"
    path.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("saved:", path)


if __name__ == "__main__":
    main()
