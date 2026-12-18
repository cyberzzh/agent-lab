# W4.5 域 B：smolagents ToolCallingAgent

## 设置

- 同一批 80 题、同一张 120 行表，`deepseek-chat`，`max_steps=10`（smolagents 默认 20，这里对齐自建基线）
- 运行环境：`_refs\.venv`（Python 3.12.3，smolagents 1.27.0.dev0）
- 适配器 `agent/smolagents_adapter.py`：`query` / `stats` 包成 `Tool`，`DeepSeekModel` 包成 smolagents 的 `Model`
- 每道题新建一个 `ToolCallingAgent`，`run(reset=True)`，无人干预

## 结果

| 指标 | 自建 harness | smolagents ToolCallingAgent |
|---|---|---|
| 准确率 | 67.5% (54/80) | 56.2% (45/80) |
| A 多跳 | 100% (25/25) | 100% (25/25) |
| B 计算 | 30% (9/30) | 20% (6/30) |
| C 比较 | 80% (20/25) | 56% (14/25) |
| 平均步数 | 5.72 | 2.98 |
| 总 token | 423,361 | 557,196 |
| 撞步数上限 | 16 | 0 |
| 运行错误 | 0 | 0 |

逐题对齐：两边都答对 43 题，都答错 24 题（B 19、C 5）；自建独家答对 11 题（B 5、C 6），smolagents 独家答对 2 题（B 2）。

## 差异

1. **步数少不等于便宜。** smolagents 一个 step 里能发多个工具调用（实测一次并发三个 `query`），所以 2.98 步看起来比 5.72 步少；但它把完整的 observation 和工具描述都带进上下文，总 token 557k，比自建 harness 的 423k 多 32%。自建 harness 一次只发一个动作，observation 截到 500 字。
2. **失败形态不同。** 自建 harness 的 26 道错题里，10 道撞了 10 步上限、16 道做完但答错（另有 6 道撞上限仍答对）；smolagents 全部结束（0 截断），但有 35 道答错。它的 `state=success` 只代表调用了 `final_answer`，不代表答案对。
3. **差距集中在 B/C。** A 类两边都 100%；自建独家答对的 11 题全部是 B/C。B 类两边都最弱（30% / 20%）——工具缺中位数 / 占比 / 阈值这些操作，是两边共同的天花板。

## 结论

- G4 通过：域 B 接上，80 题零人工干预跑完。
- 自建 harness 准确率更高，但步数更多、16 道没在预算内做完；smolagents 更快给答案，但错得更多。
- 第一轮 smolagents 跑第 41–76 题时遇到 DeepSeek `402 Payment Required`，用 `--resume` 只重跑 error 行补齐；最终 80 行全部 `state=success`。耗时：首轮 260.5 s + 续跑 154.1 s。

## 文件

- `agent/smolagents_adapter.py`
- `scripts/run_smolagents.py`
- `data/runs/smol-20261218-011630-deepseek-120.json`

```
..\_refs\.venv\Scripts\python.exe scripts\run_smolagents.py --max-steps 10 --tag deepseek-120
```
