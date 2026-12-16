import json
import sys
from pathlib import Path

# run.py的 save_trace() 把 一次运行写成JSON文件，含trace
# 读run.py 存下来的trace JSON文件，把agent每一步干了啥打印出来

def main(path: str) -> None:
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    # 头部摘要
    print(f"task: {data.get('task')}")
    print(
        f"run_id: {data.get('run_id', '-')}  answer: {data.get('answer')}  "
        f"steps: {data.get('steps')}  tokens: {data.get('tokens')}  "
        f"truncated: {data.get('truncated')}"
    )

    for step in data["trace"]:
        args = json.dumps(step.get("args"), ensure_ascii=False)
        print(f"\n[{step.get('step')}] action={step.get('action')}  args={args}")
        print(f"    obs: {step.get('observation')}")
        if step.get("action") is None:
            print(f"    raw: {step.get('content')}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python -m agent.replay <trace.json>")
        raise SystemExit(1)
    main(sys.argv[1])