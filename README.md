# agent-lab

从零写一个 agent：工具循环 → 自建评测 → 用统计检验判断「变好」是不是真的。
目标不是用框架把 demo 调通，而是能说清一个 agent 为什么好、好多少、是不是运气。

核心代码只用 Python 标准库。

## 目录

- [现在做到哪](#现在做到哪)
- [怎么跑](#怎么跑)
- [几个设计决定](#几个设计决定)
- [还没做的](#还没做的)
- [环境备忘](#环境备忘)

## 现在做到哪

有一个能跑的最小 agent。

- `agent/tools.py`：`query` / `stats` / `finish` 三个工具，全部返回 JSON 字符串
- `agent/llm.py`：OpenAI 兼容的模型调用，读 `.env`，返回 `{content, usage}`
- `agent/run.py`：10 步循环，步数上限、相同调用拒绝、observation 截首尾、工具报错回灌、超步强制交答案、结果落盘
- `agent/replay.py`：读一份 trace，打印每步的 action/args/observation，失败的那一步还会打印模型原始输出
- `tests/test_parse.py`：8 个解析用例（裸 JSON、代码块、前后废话、`None`、尾随逗号、截断、字符串里的 None 等）
- `data/tasks.jsonl`：80 道固定题（A 多跳 25 / B 计算 30 / C 比较 25），表和题由 `scripts/make_table.py`（120 行）+ `scripts/make_tasks.py`（固定 seed）生成
- `agent/score.py`：判分（NFKC 归一、去空格逗号、数字容差、部门名去「部」后缀）
- `tests/test_score.py`、`tests/test_tasks.py`：判分与题库完整性检查（共 27 个测试）
- `scripts/run_bench.py`：80 题全跑，输出 `data/runs/bench-*.json`；当前基线 67.5%（A 100 / B 30 / C 80，`max_steps=10`），见 `docs/bench-history.md`
- `agent/smolagents_adapter.py` + `scripts/run_smolagents.py`：域 B，把同一套工具和模型接到 smolagents 的 `ToolCallingAgent`；80 题跑出 56.2%，对比见 `docs/04-domain-b.md`
- `agent/variants.py`：W6 的 6 个策略变体（含 2 个负对照，`docs/05-variants.md`）；`scripts/run_bench.py --variant` 选择

真模型跑过一道题（本机 Ollama `qwen2.5:7b`）：

```
问题   data/table.csv 里，研发部薪资最高的人是谁？只回姓名。
结果   王强，3 步，1076 tokens
过程   第 1 步模型把 JSON 写成了 "columns": None，解析失败；
       回灌一条格式提示后，第 2 步改对，第 3 步 finish
```

W0/W1 的产出在 `docs/`：`01-architecture.md`（读 OpenClaw 文档写下的五问、主循环图、三条边界、取舍）和 `03-w1-map.md`（读 smolagents 源码的代码地图和设计对比）。

## 怎么跑

Python 3.10+。运行只用标准库，跑测试需要 pytest。

```
copy .env.example .env
```

`.env` 里填一个 OpenAI 兼容端点，两种都行：

```
# DeepSeek
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-...
LLM_MODEL=deepseek-chat

# 本机 Ollama（不需要真 key）
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen2.5:7b
```

然后：

```
python -m agent.run                                               # 跑一道题，打印结果和每步
python -m pytest -q                                               # 27 个测试
python -m agent.replay data/runs/task-20261216-160641.json        # 回放一份 trace
python scripts/make_table.py                                      # 重新生成 120 行表
python scripts/make_tasks.py                                      # 重新生成 80 道题（seed 固定）
python scripts/run_bench.py                                       # 跑 80 题，打印准确率
python scripts/run_bench.py --variant v1_full_obs --limit 15      # 跑一个策略变体的小样本
..\_refs\.venv\Scripts\python.exe scripts\run_smolagents.py --max-steps 10  # 域 B（要 _refs 的 venv）
```

## 几个设计决定

- 模型调用和工具执行各自是一个函数（`llm` / `exec_tool`），循环只负责调度，换模型或换执行器不用改循环
- 死循环有两道：步数上限，以及相同的 `(tool, args)` 第二次直接拒绝
- 工具报错不算退出，转成 `{"error": ...}` 回灌给模型，让它换方法
- observation 超过 500 字就截首尾；trace 存完整内容
- 走到步数上限不报错，强行要一次最终答案，并打 `truncated=True`，评测时可以把「没做完」和「做错」分开看
- 每次运行有 `run_id`，结果里有 answer / steps / tokens / obs_truncated 等字段

## 还没做的

- 6 个变体的小样本搜索、配对 bootstrap / McNemar / 多重比较
- 模型对照（Claude vs DeepSeek）和最后的报告

## 环境备忘

- smolagents 源码在 `../_refs`，独立 venv，不进本仓库；主循环在 `_refs/src/smolagents/agents.py:438`（`run()` → `_run_stream()` 542）
- 装 smolagents 踩过两个坑：pip 卡在版本自检 → 加 `--disable-pip-version-check`；Python 3.12 的 venv 没带 setuptools → 先装 `setuptools wheel` 再 `pip install --no-build-isolation -e .`
- `pyproject.toml` 只有一行 pytest 配置（`pythonpath = ["."]`），让 `from agent.run import ...` 在 pytest 里能找到
