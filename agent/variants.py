"""W6 strategy variants for the RSI search."""

#消融实验（ablation）的变体池。定义了6个策略变体，往agent主循环run.py里注入不同配置，对比改变某个变量对结果的影响
import json
import statistics
from collections import defaultdict

from agent.tools import TOOL_SPECS, TOOLS, query, stats


def stats_with_median(column, agg, group_by=None):
    if agg != "median":
        return stats(column, agg, group_by)

    rows = json.loads(query())["rows"]
    fields = list(rows[0].keys()) if rows else []
    if column not in fields:
        raise ValueError(f"unknown column: {column}")
    if group_by is not None and group_by not in fields:
        raise ValueError(f"unknown column: {group_by}")

    def med(rs):
        try:
            vals = [int(r[column]) for r in rs]
        except (TypeError, ValueError):
            raise ValueError(f"column {column} is not numeric")
        return statistics.median(vals)

    if group_by is None:
        return json.dumps({"value": med(rows)}, ensure_ascii=False)

    groups = defaultdict(list)
    for r in rows:
        groups[r[group_by]].append(r)
    return json.dumps({"groups": {name: med(rs) for name, rs in groups.items()}}, ensure_ascii=False)


MEDIAN_SPEC = {
    "desc": "对某列做聚合。agg 取 mean/max/min/count/median，可选按 group_by 分组",
    "args": {"column": "str", "agg": "str", "group_by": "str|null"},
}

NARROW_QUERY_PROMPT = (
    "如果 query 的结果太长或被截断（出现 ...[truncated N chars]...），"
    "先缩小 columns，或按 where 条件分几次查，不要拿不完整的行去算数字。"
)

#来源：run.py从strategy（dict行参，负责把变体配置传进主循环）里读到的几个key：tool_specs 工具描述表（告诉模型有哪些）；tools 工具函数表（执行）；
# extra_prompt 追加到system prompt尾部的一段提示词；obs_limit 单条observation截断的字符上限。

# 六个变体
VARIANTS = {
    "v0_base": {},                                               #空dict，对照组
    "v1_full_obs": {"obs_limit": None},                          #obversion完全不截断
    "v2_narrow_query": {"extra_prompt": NARROW_QUERY_PROMPT},    #改prompt
    "v3_median_tool": {                                          #给stats工具新增median聚合
        "tool_specs": {**TOOL_SPECS, "stats": MEDIAN_SPEC},
        "tools": {**TOOLS, "stats": stats_with_median},
    },
    "v4_no_stats": {                                             #两张表里删掉stats工具，让模型只能用query算（TOOL_SPECS 和 TOOLS）
        "tool_specs": {k: v for k, v in TOOL_SPECS.items() if k != "stats"},
        "tools": {k: v for k, v in TOOLS.items() if k != "stats"},
    },
    "v5_short_obs": {"obs_limit": 80},                           #比默认截的更短，模拟上下文受限的情况
}

#坏策略名单（复对照）
BAD_VARIANTS = {"v4_no_stats", "v5_short_obs"}
