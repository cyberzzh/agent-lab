#全部返回JSON字符串（为了能让LLM当observation读，结构化，可序列化）
#工具自己只负责干活，参数不合法就 raise，异常由循环层包装成 observation。（工具不管容错，错了就上抛）
#返回的 JSON 一律 ensure_ascii=False(中文不转义)

import csv
import json
from pathlib import Path

#确定数据集的路径
# resolve() 拿绝对路径：无论从哪个目录启动脚本都能找到表，不依赖当前工作目录
DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "table.csv"

# 读整张表，返回 list[dict]
def _load_rows() -> list[dict]:
    # newline="" 是 Windows 读 CSV 的标准写法，防止 \r\n 被二次解析
    with open(DATA_PATH, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))  # 转 list，否则返回的是用完即弃的惰性迭代器

# 按等值条件筛行、按列挑字段。
def query(where: dict | None = None, columns: list | None = None) -> str:
    rows = _load_rows()
    # 取表头（列名）；空表时 rows[0] 会 IndexError，用空列表兜底
    fields = list(rows[0].keys()) if rows else []

    # 过滤行
    if where:
        # 只校验列名、不校验值，列名不合法就 raise
        for key in where:
            if key not in fields:
                raise ValueError(f"unknown column: {key}")
        # all(...)：where 里多个条件同时成立
        # str(v)：条件值也转字符串再比，因为CSV 存的全是字符串，不需要纠结传int还是str
        rows = [r for r in rows if all(r[k] == str(v) for k, v in where.items())]

    # 挑列、投影
    if columns:
        # 同样先验列名，不合法就 raise
        for col in columns:
            if col not in fields:
                raise ValueError(f"unknown column: {col}")
        # 每行 dict 裁剪成只保留指定列，拼成一张新表
        rows = [{col: r[col] for col in columns} for r in rows]

    # count 是给模型看的命中几行，省得它自己去数 rows 长度（工具返回字段密度决定 agent 效率）
    return json.dumps({"count": len(rows), "rows": rows}, ensure_ascii=False)

# 对某一列做聚合
def stats(column: str, agg: str, group_by: str | None = None) -> str:
    rows = _load_rows()
    fields = list(rows[0].keys()) if rows else []

    # 三段前置校验：列名 / 聚合类型 / 分组列名，全都不合法就 raise
    if column not in fields:
        raise ValueError(f"unknown column: {column}")
    # agg 白名单枚举，防止传入任意函数名
    if agg not in ("mean", "max", "min", "count"):
        raise ValueError(f"unknown agg: {agg}")
    if group_by is not None and group_by not in fields:
        raise ValueError(f"unknown column: {group_by}")

    # 核心归约函数：对一组行算出一个数
    def reduce_rows(rs: list[dict]):
        # count 直接数行数、不碰值 → 对任何列哪怕 name 这种文本列，都能 count
        if agg == "count":
            return len(rs)
        try:
            # 其他三种聚合都先 int() 化
            vals = [int(r[column]) for r in rs]
        except (TypeError, ValueError):
            # 对中文求 mean 时 int() 抛错 → 转成更友好的提示
            raise ValueError(f"column {column} is not numeric")
        if agg == "mean":
            # round(...,2)：避免浮点小数尾巴，30200.0 化为 30200.0000000004）
            return round(sum(vals) / len(vals), 2)
        if agg == "max":
            return max(vals)
        return min(vals)

    # 无分组：对全体行做一次归约
    if group_by is None:
        return json.dumps({"value": reduce_rows(rows)}, ensure_ascii=False)

    # 有分组：按 group_by 列的值分桶，再对每桶归约
    groups: dict[str, list[dict]] = {}
    for r in rows:
        # setdefault：该分组第一次出现时建空桶，之后往里塞行
        groups.setdefault(r[group_by], []).append(r)
    return json.dumps(
        {"groups": {name: reduce_rows(rs) for name, rs in groups.items()}},
        ensure_ascii=False,
    )


def finish(answer: str) -> str:
    # 真正的最终答案应由循环层从模型本轮输出里取，而不是从工具参数里拿——这是 W2 之前的占位 stub
    return json.dumps({"done": True}, ensure_ascii=False)


# 两个注册表
# TOOLS：名字 → 函数对象，给“执行层”用（exec_tool 查这张表然后调用）
TOOLS = {"query": query, "stats": stats, "finish": finish}

# TOOL_SPECS：名字 → 描述 + 参数类型，给“提示词层”用（渲染进 system prompt，告诉模型有哪些工具、参数是啥）
TOOL_SPECS = {
    "query": {
        "desc": "查询表格。where 为等值条件（如 {\"dept\":\"研发\"}),columns 为要返回的列,None 表示全部",
        "args": {"where": "dict|null", "columns": "list|null"},
    },
    "stats": {
        "desc": "对某列做聚合。agg 取 mean/max/min/count,可选按 group_by 分组",
        "args": {"column": "str", "agg": "str", "group_by": "str|null"},
    },
    "finish": {
        "desc": "给出最终答案并结束任务",
        "args": {"answer": "str"},
    },
}


if __name__ == "__main__":
    # 手动的冒烟测试：文件能单独跑，不依赖循环层
    print(query({"dept": "研发"}))                  # 筛出研发部全部行
    print(stats("salary", "max", group_by="dept"))  # 每个部门的最高工资
    print(query(columns=["name", "salary"]))        # 只留 name、salary 两列
