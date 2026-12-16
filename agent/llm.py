"""LLM client for OpenAI-compatible endpoints (stdlib only)."""
# agent 唯一的模型调用层，无状态纯函数 llm(messages) → {content, usage}
# 只用标准库(urllib)手写 HTTP.

#llm.py 负责「把 messages 发出去、把回复收回来」，
# 用纯标准库实现了一个 OpenAI 兼容的客户端，是 agent 唯一跟外部模型打交道的地方。
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

# 用来定位 .env 配置文件
ROOT = Path(__file__).resolve().parent.parent
   
def load_env(path=None) -> dict:
    # 默认读根目录的 .env；不依赖 python-dotenv，手写一个极简版
    path = Path(path) if path else ROOT / ".env"
    cfg = {}
    # 文件不存在就返回空 dict，不报错——让缺失交给后面的 llm() 校验兜底
    if not path.exists():
        return cfg
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        # 跳过空行、# 注释行、以及没有 = 的行
        if not line or line.startswith("#") or "=" not in line:
            continue
        # split("=", 1)：只按第一个 = 切，避免把值里的 = 切坏
        key, value = line.split("=", 1)
        # 去掉值两端的引号，支持 KEY="abc" 或 KEY='abc' 的写法
        cfg[key.strip()] = value.strip().strip('"').strip("'")
    return cfg

# 取env配置，校验配置，拼请求，发出一次llm聊天请求
def llm(messages: list[dict]) -> dict:
    """Send a chat completion request.
    Returns {"content": str, "usage": dict}.
    """
    cfg = load_env()

    # 取配置：优先级 .env 文件 > 系统环境变量 > 空/默认值
    base = cfg.get("LLM_BASE_URL") or os.environ.get("LLM_BASE_URL", "")
    key = cfg.get("LLM_API_KEY") or os.environ.get("LLM_API_KEY", "")
    model = cfg.get("LLM_MODEL") or os.environ.get("LLM_MODEL", "")
    timeout = float(cfg.get("LLM_TIMEOUT") or 60)        # 请求超时，默认 60 秒

    #大模型说话，本质上是在一个字一个字地猜。temperature 越高，模型越天马行空但越不稳定；
    # temperature=0，贪心策略，模型最死板但每次结果一模一样。
    temperature = float(cfg.get("LLM_TEMPERATURE") or 0)  # 默认 0：评测要确定性，否则 W7 配对检验没意义

    # 三个必需项缺一个就直接报错，不让你发出一个必坏请求
    if not base or not key or not model:
        raise ValueError("LLM_BASE_URL / LLM_API_KEY / LLM_MODEL missing (check .env)")

    # 拼请求体，OpenAI 兼容格式
    payload = {
        "model": model,
        "messages": messages,        # 调用方传进来的对话历史，纯函数不掺任何策略
        "temperature": temperature,
        "max_tokens": int(cfg.get("LLM_MAX_TOKENS") or 512),  # 未配置则默认 512
    }

    req = urllib.request.Request(
        # rstrip("/")：去掉 base 末尾可能多写的斜杠，再拼上标准端点。这是拼OpenAI兼容的端点
        base.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",  # Bearer 认证
        },
        method="POST",
    )

    # 发出请求
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # HTTP 错误：把服务端返回的正文前 500 字带上，方便排查（而不是只看到个 403）
        detail = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e

    # 抽结果：OpenAI 格式 → 我们约定的 {"content", "usage"}
    message = body["choices"][0]["message"]
    # or ""：content 可能为 None（被截断/返回 tool_calls 时），兜底成空串避免上层拿 None 炸掉
    return {"content": message.get("content") or "", "usage": body.get("usage", {})}


if __name__ == "__main__":
    # 冒烟测试：直接跑本文件，验证能连上模型、能收到回复整条链路
    out = llm([{"role": "user", "content": "只回复两个字：你好"}])
    print(out)
