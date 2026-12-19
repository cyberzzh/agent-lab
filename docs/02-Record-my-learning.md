# 概念

## 1.为什么域 B 要重新写一个 Model

第一点是域 B 里为什么要在 `agent/smolagents_adapter.py` 里新设一个 `Model`。自建 harness 和 smolagents 走的是两条完全不同的动作协议：我的 harness 没有用模型的“原生 tool calling”能力，而是把“模型下指令”这件事降级成了“让模型在文本里按约定写 JSON，我再从 `content` 里自己抠出来”；smolagents 的 `ToolCallingAgent` 依赖的是 API 响应里结构化的 `tool_calls` 字段。`agent/llm.py` 的 `llm()` 只返回 `{"content", "usage"}` 这样的普通 dict，没有 `tool_calls`，也没有把工具的 schema 传给模型，所以没法直接交给 smolagents 用。要在域 B 跑同一套题，就得重新定义一个 `DeepSeekModel`（继承 smolagents 的 `Model`）：在适配器里自己把 `tools` 传给 DeepSeek，把响应里的 `tool_calls` 包成 smolagents 的 `ChatMessage`，`usage` 包成 `TokenUsage`。

此外，smolagents 的 `ToolCallingAgent` 在 API 没返回 `tool_calls` 时，确实还有“从文本解析”的备用处理；但我们没有走这条路径，因为那样等于又把自建 harness 的文本 JSON 动作协议强加给 smolagents，测的就不是它原生的 loop 了。域 B 的价值就在于让它按自己的方式工作。

## 2. 概念理解

benchmark 是固定的评测设置：题目、数据、标准答案、判分器和运行方式。只负责出题和打分，我的就是 80 题 + 120 行表 + `score.py`。题目难度可以调，判分标准不能变。

LLM 每轮读 messages，输出 content；请求带 tools 时还会返回 tool_calls。它自己不查表、不执行动作。tool 是环境开放的动作接口，也就是我 tools.py 中的 `query` / `stats` / `finish`，实际执行的是 harness。tool_calling 是模型表达“调哪个工具、传什么参数”的方式。

我的自建 harness 让模型在文本里写 JSON，再用 `parse_action` 抠出来；smolagents 走 API 返回的结构化 `tool_calls`。工具属于环境接口，不是某个执行器独有；做 harness 对照时两边必须用同一套工具。

harness 是把模型、工具和循环接起来的代码：拼 prompt、调模型、解析 action、执行工具、回灌 observation，还管步数、observation 截断、错误和 trace。它不思考，但决定模型每一步看到什么、什么时候停。`agent/run.py` 是自建 harness，smolagents 的 `ToolCallingAgent` 是另一套。agent = LLM + harness + tools（还有 prompt/memory）；单独的模型或工具不算 agent。

跑起来就是一个循环：action → 执行工具 → observation → 追加进 messages，直到 final answer 或步数用完；记录是 trace，smolagents 存在 `AgentMemory` 里。我们的 `max_steps=10`，smolagents 默认 20、对照时也设 10；它一个 step 可以并发多个工具调用，平均步数不能直接比；`state=success` 只表示结束，不代表答对。benchmark 测的是整个 agent：比较 harness 时固定 benchmark、模型和工具（W4.5 的 67.5% vs 56.2%），比较模型时固定 harness、工具和 benchmark。baseline 是某个 agent 在 benchmark 上的分数（现在 67.5%）；域 A 是自建 harness，域 B 是 smolagents。



## 3. 实例循环为什么每步新建 `ToolCallingAgent`——scripts/run_smolagents.py

smolagents的memory 是实例状态——对话历史、已执行的步骤（`steps`）都挂在 agent 对象自己身上，而不是 `run()` 的局部变量，如果你在循环外只建一个 agent、反复 `agent.run()`，第二题跑的时候，就保留了上一题的memery，会导致串题。

所以这里每题 `ToolCallingAgent(...)` 新建一个实例，天然隔离。`reset=True` 是第二道保险：它显式把 memory 清空

## 4. `steps = sum(1 for s in res.steps if "step_number" in s)`——scripts/run_smolagents.py

`res.steps` 不是纯净的"动作列表"，它混着三种步骤类型: `TaskStep` 记录题目本身，没有 `step_number` ;`ActionStep` 模型调用一次工具/做一次动作，有`step_number``FinalAnswerStep` —— 模型给出最终答案，没有 `step_number`

所以想数"模型实际做了几步动作"（评测里通常用这个衡量效率），不能直接 `len(res.steps)`，得按 `"step_number" in s` 过滤掉 Task 和 FinalAnswer 这两种，只留下 ActionStep。

## 5. 冒烟测试和单元测试

单元测试是把代码里的函数单独拎出来，用断言检查它的具体行为——返回值、边界、异常，也包括用假模型测 `run()` 会不会按 `strategy` 走。它不调用真实的 DeepSeek，跑得快、结果稳定。W6 的 `tests/test_variants.py` 就是这一类：检查变体是不是 6 个、两个负对照有没有标出来、`v4` 去掉 `stats` 后调用 `stats` 会不会被拦、`stats_with_median` 能不能按部门分组，等等。

冒烟测试的名字来自硬件，就是通电后先看冒不冒烟；软件里是在正式测试前用最小代价跑一遍完整链路，确认没有断。W6 里是让 6 个变体各跑 `t001`、`t002` 两道题，真实调用模型、执行工具并写出结果文件。它看的是链路而不是分数：`--variant` 有没有选对，`v2` 的 prompt、`v3` 的 median 工具、`v4` 去掉 stats、`v5` 的 80 字截断有没有真的作用到运行时，`run()` 的 `strategy` 有没有传进去，`run_bench.py` 的 summary 里有没有 `variant`，以及有没有崩溃或 `ERR`。冒烟只用很小的样本，所以这两道题的对错不能说明哪个变体更好；变体的比较要等 W7 的小样本搜索和后续的统计检验。

简单说，单元测试保证每个零件没写错，冒烟测试保证这些零件接到真实模型上能一起跑通。

## 6.

## 7.

## 8.

## 9.

## 10.

## 11.

## 12.

## 13.

## 14.


















