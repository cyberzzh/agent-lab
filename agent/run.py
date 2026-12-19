import json
import re
import time
import uuid
from copy import deepcopy

from agent.llm import llm            # 模型层：发 messages、收 {content, usage}
from agent.tools import TOOL_SPECS, TOOLS  # 工具层：两个注册表，描述给提示词、函数给执行

# observation 单条最大长度。超过就截首尾，防上下文爆掉
OBS_LIMIT = 500

# 截断超长结果
# limit 做成入参而非写死 OBS_LIMIT，是变体池的注入点：v1_full_obs 传 None（不截）、v5_short_obs 传 80（截更短）
def truncate_obs(text: str, limit: int | None = OBS_LIMIT):
    # 没超长就不动，第二个返回值 False 表示「没截」
    if limit is None or len(text) <= limit:
        return text, False
    # 前一半 + 后一半，中间写 ...[truncated N chars]...
    head = limit // 2
    tail = limit - head
    omitted = len(text) - head - tail  # 被切掉的字数
    # 截首尾而不是只截尾，表格的关键行可能在中间，截尾会把它切没
    return f"{text[:head]}\n...[truncated {omitted} chars]...\n{text[-tail:]}", True


# 把模型的脏输出里不严格合法的部分修成合法 JSON。
# 做两件事：去掉尾随逗号、把 Python 字面量 None/True/False 换成 null/true/false。
# 用逐字符状态机，跳过字符串内部，避免误改字符串里的内容。
def _fuzzy_fix_json(text: str) -> str:
    out = []
    i = 0   
    n = len(text)
    in_str = False    # 是否在双引号字符串内
    esc = False       # 上一个字符是否是转义符
    keywords = {"None": "null", "True": "true", "False": "false"}

    while i < n:
        ch = text[i]

        # 字符串内部：原样保留，只跟踪转义和闭合
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue

        # 尾随逗号：逗号后面（跳过空白）直接是 } 或 ] 时，把这个逗号删掉
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue

        # Python 字面量替换：只在不是标识符一部分时替换（避免命中 "Nonex" 这类）
        matched = False
        for kw, js in keywords.items():
            if text.startswith(kw, i):
                before_ok = i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")
                after = i + len(kw)
                after_ok = after >= n or not (text[after].isalnum() or text[after] == "_")
                if before_ok and after_ok:
                    out.append(js)
                    i += len(kw)
                    matched = True
                    break
        if matched:
            continue

        out.append(ch)
        i += 1
    return "".join(out)


#从模型输出里抠出 JSON 对象，也就是把脏文本洗干净
def parse_action(content: str) -> dict:

    #去首尾留白
    text = content.strip()
    # 去掉首尾的 ```json / ``` 代码围栏，模型经常自作主张加
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    # 找第一个 { 的位置，JSON 从这里开始，前面的话术全部忽略
    idx = text.find("{")
    if idx < 0:
        raise ValueError("no JSON object in model output")  #没有就报错
    candidate = text[idx:]

    # 先按严格 JSON 解析，这是最精确的路径（null/true/false 都能正确处理）
    try:
        obj, _ = json.JSONDecoder().raw_decode(candidate)
        return obj
    except ValueError:
        pass

    # 严格解析失败 → 宽松修复（尾随逗号、None/True/False）后再试一次
    obj, _ = json.JSONDecoder().raw_decode(_fuzzy_fix_json(candidate))
    return obj



# 组装系统提示,把 TOOL_SPECS 渲染进 system prompt，告诉模型：有哪些工具、参数是什么,拼成一个prompt
# tool_specs / extra_prompt 是变体池的注入点：v3/v4 换工具表、v2 追加提示词（默认走全局 TOOL_SPECS）
def build_system_prompt(tool_specs: dict | None = None, extra_prompt: str = "") -> str:
    specs = tool_specs or TOOL_SPECS
    lines = [
        "你是一个会用工具的 agent。你只能通过工具查数据.不要凭记忆回答。",  # 强制走工具，防模型瞎编
        "数据表：data/table.csv（列：name, dept, hire_year, salary）。所有问题都查这张表。",
        "",
        "可用工具：",
    ]
    # 逐个工具写一行：名字 + 描述 + 参数表（TOOL_SPECS 的用途就在这里）
    for name, spec in specs.items():
        lines.append(f"- {name}: {spec['desc']} 参数: {json.dumps(spec['args'], ensure_ascii=False)}")
    lines += [
        "",
        "每一步只输出一个 JSON 对象，不要输出其他文字：",  # 约定输出格式，方便 parse_action 解析
        '{"thought": "一句话", "action": "工具名", "args": {...}}',
        '得到答案时用 action="finish", args={"answer": "..."}。',
    ]

    # 变体追加提示放在这里，为了v2_narrow_query
    if extra_prompt:
        lines += ["", extra_prompt]
    return "\n".join(lines)



#查 TOOLS 表执行工具。不让异常外泄
#smolagents的核心结论，工具报错是observation，不是error出口，不上抛，回灌模型换个方法继续
def exec_tool(name: str, args: dict, tool_funcs: dict | None = None) -> str:
    # tool_funcs 是变体池的注入点：v3/v4 会替换整张工具表（默认走全局 TOOLS）
    funcs = tool_funcs or TOOLS
    # 工具名不存在 → 返回 error（而不是 KeyError 崩溃），对应工具报错是 observation 不是 error
    if name not in funcs:
        return json.dumps({"error": f"unknown tool: {name}"}, ensure_ascii=False)
    try:
        return funcs[name](**args)  # 查表 → 展开参数调用
    except Exception as e:
        # 工具内部抛的任何异常，包括 tools.py 里的 ValueError 都兜成 error 字符串回灌给模型
        return json.dumps({"error": str(e)}, ensure_ascii=False)


#主循环
#组装上下文 → 调模型 → 解析动作 → 执行工具 → 回灌，直到 finish 或步数耗尽。
def run(task: str, max_steps: int = 10, strategy: dict | None = None) -> dict:

    # 变体池的注入接口：strategy（dict）里最多 4 个 key，其余照默认。
    # tool_specs 换工具描述表(v3/v4)、tools 换工具函数表(v3/v4)、
    # extra_prompt 追加提示(v2)、obs_limit 控制观察截断(v1/v5)。空 dict = v0 对照组。
    strategy = strategy or {}
    tool_specs = strategy.get("tool_specs")
    tool_funcs = strategy.get("tools")
    extra_prompt = strategy.get("extra_prompt", "")
    obs_limit = strategy.get("obs_limit", OBS_LIMIT)

    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]  # 生成唯一id

    # 初始化上下文：系统提示 + 用户任务
    messages = [
        {"role": "system", "content": build_system_prompt(tool_specs, extra_prompt)}, #系统提示只拼一次
        {"role": "user", "content": task},                    #用户任务
    ]
    trace = []             # 每步的完整记录，W3 要凭它复现失败
    total_tokens = 0       # 累计 token 用量
    seen = set()           # 已试过的 (工具名, 参数) 集合，用来挡死循环
    obs_truncated = False  # 全程是否有过 observation 被截断，有就是True，截断是必要的，但要留个标记


    for step in range(1, max_steps + 1):
        # 1. 调模型
        out = llm(messages)                 # 无状态纯函数：吃 messages，吐 {content, usage}
        content = out["content"]            # 模型的回复文本，JSON
        usage = out.get("usage") or {}
        total_tokens += usage.get("total_tokens") or 0      # 累加token
        # deepcopy(messages)：快照模型这步看到的完整上下文，存进 trace，否则事后无法复现
        entry = {"step": step, "messages": deepcopy(messages), "content": content, "usage": usage}

        # 2. 解析模型输出的动作
        try:
            #成功：拿到 name(工具名) 和 args(参数) 
            action = parse_action(content)
            name = action.get("action")
            args = action.get("args") or {}
        except Exception as e:
            # 解析失败：记进 trace，回灌一条“格式不对请重来”，continue 进入下一轮，不算致命错误
            entry.update({"action": None, "args": None, "observation": f"parse error: {e}"})
            trace.append(entry)
            messages.append({"role": "assistant", "content": content})
            messages.append({
                "role": "user",
                "content": 'Observation: 无法解析你的输出。请只输出一个 JSON 对象：{"thought": "...", "action": "...", "args": {...}}',
            })
            continue

        # 3. 命中 finish：唯一成功出口，直接返回结果
        if name == "finish":
            #answer 是从 args["answer"] 里取的，最终答案从模型输出的参数里拿，而不是从工具函数返回值里拿
            #tools.py 里 finish() 那个 answer 参数没用上，原因就在这里
            answer = str(args.get("answer", ""))
            entry.update({"action": name, "args": args, "observation": "finished"})
            trace.append(entry)
            return {
                "run_id": run_id,
                "answer": answer,
                "truncated": False,       # 没超步，正常完成
                "forced_final": False,    # 不是被逼着给答案
                "steps": step,
                "tokens": total_tokens,
                "obs_truncated": obs_truncated,
                "trace": trace,
            }

        # 4. 死循环检测：同样的工具名, 参数已经试过 → 拒绝并提示换方法   
        key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))  # sort_keys 保证参数顺序无关
        if key in seen:
            # 第二次相同调用：不真执行，直接回灌「试过了，换个方法或 finish」
            observation = json.dumps(
                {"error": "already tried this exact call; try another tool or different args, or finish"},
                ensure_ascii=False,
            )
            was_truncated = False
        else:
            # 第一次：记下这个调用，真执行
            seen.add(key)
            observation = exec_tool(name, args, tool_funcs)          # 执行，任何错都变成 {"error": ...} 字符串
            observation, was_truncated = truncate_obs(observation, limit=obs_limit)  # 截首尾防爆
        obs_truncated = obs_truncated or was_truncated    # 一旦截过一次，全程标记就为 True

        # 5. 记录 + 回灌，进入下一轮
        entry.update({"action": name, "args": args, "observation": observation, "obs_truncated": was_truncated})
        trace.append(entry)
        #把模型输出和工具结果都追加进 messages，作为下一轮模型的输入
        messages.append({"role": "assistant", "content": content})   # 模型这步的输出
        messages.append({"role": "user", "content": f"Observation: {observation}"})  # 工具结果回灌
       
    # 步数用尽：不再循环，强行要一次答案（对应 smolagents 的 _handle_max_steps_reached）
    messages.append({
        "role": "user",
        "content": '已达到步数上限。现在只能调用 finish,给出你能给出的最好答案:只输出 {"action": "finish", "args": {"answer": "..."}}',
    })
    forced_final = False   # 记录这次强行要答案到底成没成
    answer = ""
    try:
        out = llm(messages)
        content = out["content"]
        usage = out.get("usage") or {}
        total_tokens += usage.get("total_tokens") or 0
        action = parse_action(content)
        if action.get("action") == "finish":
            answer = str((action.get("args") or {}).get("answer", ""))
            forced_final = True   # 逼出了答案
        trace.append({
            "step": max_steps + 1,
            "messages": deepcopy(messages),
            "content": content,
            "usage": usage,
            "action": action.get("action"),
            "args": action.get("args"),
            "observation": "forced finish",
            "obs_truncated": False,
        })
    except Exception:
        # 强行要答案失败了→ forced_final 保持 False，answer 留空
        forced_final = False

    return {
        "run_id": run_id,
        "answer": answer,
        "truncated": True,          # 走到这里说明超步了，标记没做完——和做错区分开
        "forced_final": forced_final,  # 超步后是否真的逼出了答案
        "steps": max_steps,
        "tokens": total_tokens,
        "obs_truncated": obs_truncated,
        "trace": trace,
    }

#把一次 run 的结果落盘成 JSON 文件，返回文件路径
def save_trace(result: dict, task: str) -> str:
    path = f"data/runs/task-{time.strftime('%Y%m%d-%H%M%S')}.json"  # 时间戳做文件名，避免覆盖
    from pathlib import Path

    Path(path).parent.mkdir(parents=True, exist_ok=True)            # 目录不存在就建
    Path(path).write_text(json.dumps({"task": task, **result}, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    # 冒烟测试：跑一个真实任务，打印结果摘要 + 每步走查
    task = "data/table.csv 里，研发部薪资最高的人是谁？只回姓名。"
    result = run(task)
    print({k: v for k, v in result.items() if k != "trace"})        # 打印除 trace 外的所有字段
    for item in result["trace"]:
        print(f"step {item['step']}: {item['action']} {item['args']} -> {str(item['observation'])[:80]}")
