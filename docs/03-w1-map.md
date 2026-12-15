# W1 代码地图：smolagents 的主循环

> 对象：`_refs\src\smolagents\agents.py`（1815 行，**只读了 6 处**，约 200 行）
> 目标：合上代码，能对着这份文档讲 3 分钟。
> 学习副本（带注释）在 `learning_process/`，已 gitignore，不入库。
> 行号均按 `_refs` 原文件计（学习副本多了 43 行注释，按副本报数会偏）。

## 0. 读了哪 6 处

| #   | 位置                                           | 回答了                           |
| --- | -------------------------------------------- | ----------------------------- |
| 1   | `run()` 438                                  | 入口只做准备，循环不在这                  |
| 2   | `_run_stream()` 542–625                      | **循环本体：条件式 while + 四类出口**     |
| 3   | `_step_stream()` 1278–1362（ToolCallingAgent） | 一步怎么走：组装输入 → 生成 → 解析工具调用 → 执行 |
| 4   | `write_memory_to_messages()` 760             | memory → messages，**不截断**     |
| 5   | `_handle_max_steps_reached()` 627            | 步数耗尽 → 强行生成答案，不算错误            |
| 6   | `interrupt()` 756                            | 置 `interrupt_switch = True`   |

跳过：`models.py`(2327) / `tools.py` 全库 / `local_python_executor.py`(71KB) / 序列化 / Gradio。

---

## 1. 循环伪代码

```
run(task):
    memory 里登记一条 TaskStep（任务 + 图片）
    系统提示只编译一次 → memory.system_prompt
    if reset: 清空 memory 和 monitor
    交给 _run_stream

_run_stream：
    step_number = 1；returned_final_answer = False
    while (还没拿到最终答案) 且 (step_number <= max_steps):
        if interrupt_switch: 抛错退出                       ← 出口② 外部中止
        if 配了规划间隔 且 到点: 跑规划步骤，记 memory，流式 yield
        新建 ActionStep（步号、开始时间、图片）
        一步 = 组装 messages → 调模型 → 解析工具调用 → 执行工具 → 得到观察
               （全过程流式 yield，调用方实时看到）
        if 这步给出了最终答案:
            过一遍 final_answer_checks → 标记"已拿到答案"    ← 出口① 成功
        except AgentGenerationError: 抛错退出               ← 出口③ 出错
        except 其他 AgentError: 记进 step.error，继续         ← 不算出口
        finally: 填结束时间 → 回调 → 存 memory → yield → step_number += 1
    循环因步数耗尽而结束
        → provide_final_answer() 用现有信息强行生成答案      ← 出口④ 步数兜底（不算错误）
```

三个要点：计数在每步结束时加；成功靠标记退出而不是 `return`；只有两类错误会真的终止。



## 2. 三个问题

### Q1 循环靠什么退出？

1.正常退出（走 while 条件判断）

（1）拿到最终答案 → `returned_final_answer = True`

在第 584–594 行（关键行 **593**），当 `_step_stream` 产出的 `ActionOutput.is_final_answer` 为真时，置 `returned_final_answer = True`。下一轮回到 while 顶部，`not True` = `False`，循环退出。

（2） 步数耗尽 → `self.step_number > max_steps`

`step_number` 初始为 1，每轮 `finally` 里 `self.step_number += 1`（第 606 行）。当它涨到 `max_steps + 1` 时，`step_number <= max_steps` 为 `False`，循环退出。

退出后还会做一次判断（第 608 行）：

```python
if not returned_final_answer and self.step_number == max_steps + 1:
    final_answer = self._handle_max_steps_reached(task)
```

——也就是「步数耗尽且没答案」时走兜底。



2.异常退出（不靠 while 条件，靠抛异常直接跳出）

这两条路径是从生成器里抛异常，直接把整个函数打断，不等下一轮 while 判断：

（1）被外部中断（第 548–549 行）

```python
if self.interrupt_switch:
    raise AgentError("Agent interrupted.", self.logger)
```

（2）生成阶段实现错误（第 596–598 行）

```python
except AgentGenerationError as e:
    raise e   # 直接 re-raise，跳出循环
```

 3.不是出口的（易混淆）

普通 `AgentError` 不会退出循环第 599–601 行 的 `except AgentError as e: action_step.error = e` 只是把模型错误记下来，然后走 `finally`、`step_number += 1`，继续下一轮

interrupt()只是设了个标志，并不真正打断任何正在执行的代码。生效的时机只有一个：下一轮 `while` 循环走到顶部检查这个标志时。

### Q2 工具调错了会怎样？

工具调错不会让整个 agent 崩溃，而是被当成「这一轮的错误」记录下来、步数 +1、进入下一轮让模型重试。

| 情况                                  | 抛什么                                                                  | 行号        |
| ----------------------------------- | -------------------------------------------------------------------- | --------- |
| 工具名不存在                              | `AgentToolExecutionError`                                            | 1468      |
| 参数不合法（`validate_tool_arguments` 失败） | `AgentToolCallError`                                                 | 1478–1480 |
| 工具内部抛异常                             | `AgentToolExecutionError`（带「Please try again or use another tool」提示） | 1492–1504 |

注意：错误信息末尾专门写了 **"Please try again or use another tool"**，这句话是故意写给模型看的——下一轮它会作为记忆的一部分被喂回模型，提示模型刚才调错了，换个方式再来。

**传播路径**: 一路往上抛

1. `execute_tool_call` 抛出错误（`process_single_tool_call` 里调用它时没有 try/except，直接往上冒）。
2. 冒到 `_step_stream` 的 `for output in self.process_tool_calls(...)` —— 注意这段在生成阶段的 try/except 之外（第 1338 行），所以不会被包装成 `AgentGenerationError`。
3. 冒到 `_run_stream` 的 try 块，被 第 599 行 的 `except AgentError as e:` 捕获。
   **最终结果**：

```python
except AgentError as e:
    action_step.error = e          # ① 把错误记到这个 ActionStep 上
finally:
    self._finalize_step(action_step)
    self.memory.steps.append(action_step)  # ② 存入记忆
    yield action_step
    self.step_number += 1          # ③ 步数 +1
```

不崩溃，错误被吃下来，本轮正常收尾。

进入下一轮：`step_number` 递增，`while` 继续。下一轮 `write_memory_to_messages()` 会把带 `error` 的这个 step 渲染成消息（含那句 "Please try again"），让模型看到错误并重新尝试。

### Q3 messages 有没有截断？

不截断。`write_memory_to_messages()` 把记忆里的所有步骤（`self.memory.steps` 全部）都转成消息，没有任何条数限制，消息列表随步数线性增长。

唯一的截断发生在别处，且是单条内容，不是消息列表：代码和工具的输出内容会用 `truncate_content()` 截断（第 1754 行；另有第 890 行，拼最终答案摘要时也用），防止某一条输出过长撑爆，但消息的总条数不受限制。



## 3. 我的设计 vs smolagents 的设计

| 岔路口            | smolagents 怎么做                                                                                 | 我怎么做                                      | 差在哪（为什么）                                     |
| -------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------- | -------------------------------------------- |
| **history 放哪** | 实例状态 `self.memory`，`run(reset=True)` 每轮默认清空                                                    | `run` 内的局部 list，一次任务用完就丢                  | 我要连跑 80 题 × 6 变体；局部变量不可能串味，也不用记 `reset` 这个开关 |
| **步数到顶**       | `_handle_max_steps_reached` 用现有信息**强行生成答案**，memory 里记一个 `AgentMaxStepsError` 的 step —— 对外算「成功」 | **同样强行 finish**，但给结果打 `truncated=True` 标记 | 我不能让「没做完」混进「做错」：准确率要把超步的题单独拆出来看              |
| **上下文**        | 不截断，靠模型报错兜底（`write_memory_to_messages` 全量拼接）                                                   | 每条 observation 截到 ~500 字；超预算丢最老的          | 80 题里有长表格，爆一次整轮白跑                            |
| **错误分流**       | 致命（`AgentGenerationError`）抛；可恢复（其他 `AgentError`）记进 `step.error` 后继续                            | 同样分两类：致命抛、其余包成 `{"error": ...}` 回灌        | 这条是它对的设计，我沿用                                 |

**一个对不上的地方（要记住）**：smolagents 的「步数耗尽」是一条**成功出口**；我的 01 文档里**没有对应项**（当时把超限归到「防护中止且不退出循环」）。
→ 这就是 `truncated=True` 的由来：**保留它「强行给答案」的做法，但把「没做完」变成可统计的标记。**

我选定的口径：

- **超步不报错**，走 `finish`，但结果里记 `truncated: true`
- **W4 判分**：答对算对，答错算错；`truncated` 单独存字段
- **W5 统计要出三个数**：超步率 / 去掉超步后的准确率 / 超步题里的正确率
- **判据**：基线跑完若超步率 > 10%，说明 `max_steps=6` 太小，调上限而不是改判分

### W2 要点

**留三个口，不抽抽象类**（W2 先写死，W4.5 接第二个执行器时再重构）：

| 口                       | 留给谁                           | 怎么留（W2 就 3 行）           |
| ----------------------- | ----------------------------- | ----------------------- |
| `llm(messages)`         | **W9 换模型**（Claude / DeepSeek） | 纯函数：不读全局、不掺策略           |
| `exec_tool(name, args)` | **W4.5 换执行器**（smolagents）     | 查表 → try/except → 返回字符串 |
| `trace.append(step)`    | **W3 trace / W10 报告**         | 一个 list，每步 append       |

> 不抽 `step()` 抽象方法：它是为两种动作协议准备的，我 W2 只跑一种。**W4.5 真要时再拆。**

**W2 必须带上的三个字段/做法**（都有代码后果）：

| 加什么                                                                                                  | 为什么                                 |
| ---------------------------------------------------------------------------------------------------- | ----------------------------------- |
| **trace 存每步的 `messages`**，不只存最终状态                                                                    | W3 要“凭 trace 复现一次失败”，没有当步的输入就复现不了   |
| **observation 截首尾**（前 250 + 后 250，中间写 `...[truncated N chars]...`），**trace 里存全文**，并记 `obs_truncated` | 直接截尾会把表格的关键行切掉；W5 要能统计“有多少错题是被截断害的” |
| **结果字段**：`answer` / `truncated` / `forced_final` / `steps` / `tokens` / `obs_truncated` / `run_id`   | W4 判分、W5 统计、W9 四维对照都要用              |

**配置层**：`temperature = 0`（否则 W7 的配对检验没有意义）；题目 id 与 `run_id` 绑定。

## 4. 总结

它的循环本质是一个带计数上限的 `while`，加上“致命错误抛、可恢复错误记”的分流；
和我设计的最大差别是它不管上下文、靠模型报错兜底，而我必须在组装 messages 前截断。
