# 概念

## 1.为什么域 B 要重新写一个 Model

第一点是域 B 里为什么要在 `agent/smolagents_adapter.py` 里新设一个 `Model`。自建 harness 和 smolagents 走的是两条完全不同的动作协议：我的 harness 没有用模型的“原生 tool calling”能力，而是把“模型下指令”这件事降级成了“让模型在文本里按约定写 JSON，我再从 `content` 里自己抠出来”；smolagents 的 `ToolCallingAgent` 依赖的是 API 响应里结构化的 `tool_calls` 字段。`agent/llm.py` 的 `llm()` 只返回 `{"content", "usage"}` 这样的普通 dict，没有 `tool_calls`，也没有把工具的 schema 传给模型，所以没法直接交给 smolagents 用。要在域 B 跑同一套题，就得重新定义一个 `DeepSeekModel`（继承 smolagents 的 `Model`）：在适配器里自己把 `tools` 传给 DeepSeek，把响应里的 `tool_calls` 包成 smolagents 的 `ChatMessage`，`usage` 包成 `TokenUsage`。

此外，smolagents 的 `ToolCallingAgent` 在 API 没返回 `tool_calls` 时，确实还有“从文本解析”的备用处理；但我们没有走这条路径，因为那样等于又把自建 harness 的文本 JSON 动作协议强加给 smolagents，测的就不是它原生的 loop 了。域 B 的价值就在于让它按自己的方式工作。

## 2. 概念理解

benchmark 是固定的评测设置：题目、数据、标准答案、判分器和运行方式。只负责出题和打分，我的就是 80 题 + 120 行表 + `score.py`。判分标准变，题目难度选择合适的。

LLM每轮读 messages，输出 content；请求带 tools 时还会返回 tool_calls。它自己不查表、不执行动作。tool 是环境开放的动作接口，也就是我 tools.py 中的 `query` / `stats` / `finish`，实际执行的是 harness。tool_calling 是模型表达“调哪个工具、传什么参数”的方式

我的自建 harness 让模型在文本里写 JSON，再用 `parse_action` 抠出来；smolagents 走 API 返回的结构化 `tool_calls` 工具属于环境接口，不是某个执行器独有；做 harness 对照时两边必须用同一套工具。

harness 是把模型、工具和循环接起来的代码：拼 prompt、调模型、解析 action、执行工具、回灌 observation，还管步数、observation 截断、错误和 trace。它不思考，但决定模型每一步看到什么、什么时候停。`agent/run.py` 是自建 harness，smolagents 的 `ToolCallingAgent` 是另一套。agent = LLM + harness + tools（还有 prompt/memory）；单独的模型或工具不算 agent。

跑起来就是一个循环：action → 执行工具 → observation → 追加进 messages，直到 final answer 或步数用完；记录是 trace，smolagents 存在 `AgentMemory` 里。我们的 `max_steps=10`，smolagents 默认 20、对照时也设 10；它一个 step 可以并发多个工具调用，平均步数不能直接比；`state=success` 只表示结束，不代表答对。benchmark 测的是整个 agent：比较 harness 时固定 benchmark、模型和工具（W4.5 的 67.5% vs 56.2%），比较模型时固定 harness、工具和 benchmark。baseline 是某个 agent 在 benchmark 上的分数（现在 67.5%）；域 A 是自建 harness，域 B 是 smolagents。
