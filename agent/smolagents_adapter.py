"""Domain-B adapter: expose our tools and model through smolagents.

适配层:把项目自有的工具(query/stats)和 DeepSeek 模型，包装成 smolagents
框架认识的 Tool / Model。这样框架的 agent 循环就能直接调用我们的东西，而不用改 tools.py。
"""
import requests
from smolagents import ChatMessage, ChatMessageToolCall, Model, Tool
from smolagents.models import ChatMessageToolCallFunction, MessageRole
from smolagents.monitoring import TokenUsage

from agent.tools import query, stats


class QueryTool(Tool):
    # Tool 子类的三个类属性是给框架看的"工具描述"，会被渲染进 system prompt，
    # 让模型知道有哪些工具、每个参数是干什么的。
    name = "query"
    description = "查询表格。where 为等值条件，columns 为要返回的列，None 表示全部。返回 JSON 字符串。"
    # inputs 是参数签名（JSON Schema 风格）：模型按它决定传什么、传什么类型。
    # inputs 的 schema 给谁看？1.给模型看模型靠它决定传什么参数、什么类型；2.给框架校验层看，在执行工具前，拿模型的 arguments 去比对 input
    # nullable=True 表示这个参数可以不传。
    inputs = {
        "where": {"type": "object", "description": '等值条件，如 {"dept": "研发"}', "nullable": True},
        "columns": {"type": "array", "description": '要返回的列，如 ["name", "salary"]', "nullable": True},
    }
    output_type = "string"

    # forward 是真正执行的地方：smolagents 会按 inputs 里的签名解析模型给出的参数，再调用这里。
    # forward 必须和 inputs 参数名对应，这里只是透传给 tools.query，参数不合法时 tools.query 内部会 raise，由框架循环层兜底。
    def forward(self, where: dict | None = None, columns: list | None = None) -> str:
        return query(where, columns)


class StatsTool(Tool):
    name = "stats"
    description = "对某列做聚合。agg 取 mean/max/min/count，可按 group_by 分组。返回 JSON 字符串。"

    # nullable=True 表示这个参数缺了也能调。
    # 为什么nullable两处都要写，因为它是同一个契约的两面，缺一面都会在"模型省略参数"时炸
    inputs = {
        "column": {"type": "string", "description": "列名"},
        "agg": {"type": "string", "description": "mean / max / min / count"},
        "group_by": {"type": "string", "description": "分组列，可为 None", "nullable": True},
    }
    output_type = "string"

    def forward(self, column: str, agg: str, group_by: str | None = None) -> str:
        return stats(column, agg, group_by)


class DeepSeekModel(Model):
    """DeepSeek 的模型适配:smolagents 没内置 DeepSeek,所以自己实现 generate()。
    关键点:DeepSeek 的 API 是 OpenAI 兼容格式,
    所以 generate() 的工作就是：框架消息 → OpenAI 请求体 → 发 HTTP → 响应 → 框架消息。
    """
    def __init__(self, base_url, api_key, model_name, timeout=60, temperature=0, max_tokens=512):
        # 把 model_name 存到父类的 model_id，后面 payload 里要用。
        # 和llm.py最本质的区别，继承Model，因为smolagents值认Model这个接口
        super().__init__(model_id=model_name)
        # 防御性动作：rstrip("/") 去掉末尾斜杠，避免拼 URL 时出现 "//"。
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    def generate(self, messages, stop_sequences=None, response_format=None, tools_to_call_from=None, **kwargs):
        
        # 父类方法 _prepare_completion_kwargs 会把 messages / tools 等整理成 OpenAI 兼容的字段。
        completion_kwargs = self._prepare_completion_kwargs(
            messages=messages,
            stop_sequences=stop_sequences,
            response_format=response_format,
            tools_to_call_from=tools_to_call_from,
            **kwargs,
        )

        # 请求体：model/temperature/max_tokens 是 DeepSeek 侧的生成参数，
        # 剩下的（messages、tools、tool_choice 等）由上面整理好的 completion_kwargs 补充。
        payload = {
            "model": self.model_id,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            **completion_kwargs,
        }
        # 发 POST 到 OpenAI 兼容的 chat/completions 端点。
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=payload,
            timeout=self.timeout,
        )
        # 非 2xx 直接抛异常，让上层感知请求失败而不是静默返回垃圾。
        resp.raise_for_status()
        data = resp.json()
        message = data["choices"][0]["message"]
        # 模型可能没调工具（或返回空），用 .get 兜底成空列表。
        raw_calls = message.get("tool_calls") or []
        # 把 DeepSeek 返回的裸 tool_calls dict 翻译成 smolagents 的结构：
        # ChatMessageToolCall（外层：id/type/function）+ ChatMessageToolCallFunction（内层：name/arguments）。
        tool_calls = [
            ChatMessageToolCall(
                id=call.get("id", f"call_{i}"),
                type=call.get("type", "function"),
                function=ChatMessageToolCallFunction(
                    name=call["function"]["name"],
                    arguments=call["function"]["arguments"],
                ),
            )
            for i, call in enumerate(raw_calls)
        ] or None  # 空列表时转成 None，符合 smolagents 对"无工具调用"的表示。
        usage = data.get("usage") or {}
        # 组装成框架认识的 ChatMessage 返回；raw 保留原始响应，方便调试。
        return ChatMessage(
            role=MessageRole.ASSISTANT,
            content=message.get("content"),
            tool_calls=tool_calls,
            raw=data,
            # usage 为空时不构造 TokenUsage，直接传 None。
            token_usage=TokenUsage(
                input_tokens=usage.get("prompt_tokens", 0),
                output_tokens=usage.get("completion_tokens", 0),
            ) if usage else None,
        )
