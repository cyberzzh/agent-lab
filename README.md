# agent-lab

从零手写的 agent 骨架：工具循环 + 自建 benchmark + 用统计检验判定「变强是不是真的」。

> 定位：AI 应用层（Agent / 评测），不做模型层（CUDA / 算子 / 分布式训练）。
> 自己的核心代码零第三方依赖，纯 Python 标准库——这是刻意的，为了每一行都能讲清。
> 外部执行器（smolagents）单独装在 `_refs` 里，不混进本项目。

## 当前状态

**W0 完成（架构调研）→ W1 进行中（读代码）。**

| 阶段 | 交付物 | 状态 |
|---|---|---|
| W0 读架构 | [`docs/01-architecture.md`](docs/01-architecture.md) | ✅ |
| W1 读代码 | smolagents `run()` 代码地图 | 🚧 |
| W2 写循环 | ≤200 行 harness，跑通 1 个任务 | ⬜ |
| W3 容错 | JSON 解析器 + trace 落盘 | ⬜ |
| W4 造题 | 80 个表格问答任务 + 判分函数 | ⬜ |
| W4.5 域 B | 同一批 80 题跑在 smolagents 的 `ToolCallingAgent` 上 | ⬜ |
| W5 基线 | 笨基线落在 40–70%（硬门槛） | ⬜ |
| W6–W8 搜索 | 变体池 + RSI 搜索 + 显著性检验 | ⬜ |
| W9 对照 | 自建 harness vs smolagents，Claude vs DeepSeek | ⬜ |
| W10 交付 | 10 页报告 + 30 秒 demo | ⬜ |

## 目录

```
agent-lab/
├── docs/
│   └── 01-architecture.md    # W0 交付物：文档来源 + 五问 + 主循环 + 边界 + 取舍
├── agent/                    # W1 起往这里写代码（现在空）
├── data/                     # W4 起放任务与结果（现在空）
├── .env.example              # 真模型配置模板
└── README.md
```

外部参考（**不在本仓库**）：`../_refs` = smolagents 源码 + 独立 venv。

## 怎么跑

W2 之后补。届时：

```bash
python -m agent.run --task 1     # 零依赖，标准库即可
```

## 环境备忘（重装时看这里）

| 项 | 值 |
|---|---|
| 参考执行器 | `_refs\.venv`，Python 3.12.3，smolagents `1.27.0.dev0`（editable 装法） |
| 主循环位置 | `_refs\src\smolagents\agents.py:438` `run()` → `:542` `_run_stream()` |
| 两种 agent | `ToolCallingAgent`(1217) 结构化调用 ／ `CodeAgent`(1507) 写 Python 代码 |

**装 smolagents 的两个坑**（Python 3.12 的 venv 没有 setuptools）：

```powershell
.venv\Scripts\python.exe -m pip install -U setuptools wheel --disable-pip-version-check -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python.exe -m pip install --no-build-isolation -e . --disable-pip-version-check -i https://pypi.tuna.tsinghua.edu.cn/simple
```

`--disable-pip-version-check` 不能少：否则 pip 会卡在「检查自己有没有新版本」。

## 进展

每周日更新三行：**做了什么 / 数字变化 / 下周做什么**。

- **2026-12-12**：仓库建立。
- **2026-12-13**：W0 完成——五问 + 主循环图（5 处改动）+ 三条边界 + 四模块取舍 + 三个开放问题；G1 通过（smolagents 可装、可用，`ToolCallingAgent` 与 80 题同构）。数字：无（还没跑过模型）。
