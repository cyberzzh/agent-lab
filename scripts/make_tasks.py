# Generate the 80-task table QA benchmark (fixed seed).
import csv
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "data" / "table.csv" # 读取员工表
OUT = ROOT / "data" / "tasks.jsonl" # 输出写入task.jsonl

DEPTS = []
YEARS = []


def load_rows():
    rows = []
    with open(TABLE, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({
                "name": r["name"],
                "dept": r["dept"],
                "hire_year": int(r["hire_year"]),
                "salary": int(r["salary"]),
            })
    return rows


ROWS = load_rows()
DEPTS = sorted({r["dept"] for r in ROWS})
YEARS = sorted({r["hire_year"] for r in ROWS})

# 工具函数
# 按条件筛选行
def rows_where(**cond):
    return [r for r in ROWS if all(r[k] == v for k, v in cond.items())]

# 取某字段最大或最小值对应的记录，并用assert保持结果唯一
def unique_top(rows, key, maximize=True):
    vals = [r[key] for r in rows]
    target = max(vals) if maximize else min(vals)
    winners = [r for r in rows if r[key] == target]
    assert len(winners) == 1, f"tie on {key}: {[w['name'] for w in winners]}" # 保持结果唯一
    return winners[0]

# 分组
def group_by(rows, key):
    groups = {}
    for r in rows:
        groups.setdefault(r[key], []).append(r)
    return groups

# 统一答案格式为字符串
def fmt(value):
    if isinstance(value, float):
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return f"{value:.2f}"
    return str(value)


tasks = []

# 加一道题的函数
def add(kind, question, gold):
    tasks.append({"type": kind, "question": question, "gold": fmt(gold)})


# A: 定位，答案是人名（28）
for dept in DEPTS:
    rs = rows_where(dept=dept)
    add("A", f"{dept}部薪资最高的人是谁？只回姓名。", unique_top(rs, "salary")["name"])
    add("A", f"{dept}部薪资最低的人是谁？只回姓名。", unique_top(rs, "salary", False)["name"])
    add("A", f"{dept}部入职最早的人是谁？只回姓名。", unique_top(rs, "hire_year", False)["name"])
    add("A", f"{dept}部入职最晚的人是谁？只回姓名。", unique_top(rs, "hire_year")["name"])

for year in YEARS:
    rs = rows_where(hire_year=year)
    add("A", f"{year} 年入职的人里薪资最高的是谁？只回姓名。", unique_top(rs, "salary")["name"])
    add("A", f"{year} 年入职的人里薪资最低的是谁？只回姓名。", unique_top(rs, "salary", False)["name"])

# B: 聚合，答案是数字（27）
for dept in DEPTS:
    rs = rows_where(dept=dept)
    add("B", f"{dept}部平均薪资是多少？只回数字。", sum(r["salary"] for r in rs) / len(rs))
    add("B", f"{dept}部薪资最高是多少？只回数字。", max(r["salary"] for r in rs))
    add("B", f"{dept}部薪资最低是多少？只回数字。", min(r["salary"] for r in rs))

for year in YEARS:
    rs = rows_where(hire_year=year)
    add("B", f"{year} 年入职的有多少人？只回数字。", len(rs))
    add("B", f"{year} 年入职的人平均薪资是多少？只回数字。", sum(r["salary"] for r in rs) / len(rs))

add("B", "全公司平均薪资是多少？只回数字。", sum(r["salary"] for r in ROWS) / len(ROWS))
add("B", "全公司薪资最高是多少？只回数字。", max(r["salary"] for r in ROWS))
add("B", "全公司薪资最低是多少？只回数字。", min(r["salary"] for r in ROWS))

# C: 分组比较 / 计数（25）
by_dept = group_by(ROWS, "dept")
avg = {d: sum(r["salary"] for r in rs) / len(rs) for d, rs in by_dept.items()}
global_avg = sum(r["salary"] for r in ROWS) / len(ROWS)


def pick_dept(fn, maximize=True):
    vals = {d: fn(rs) for d, rs in by_dept.items()}
    target = max(vals.values()) if maximize else min(vals.values())
    winners = [d for d, v in vals.items() if v == target]
    assert len(winners) == 1, f"tie on group: {winners}"
    return winners[0]


def avg_salary(rs):
    return sum(r["salary"] for r in rs) / len(rs)


def avg_year(rs):
    return sum(r["hire_year"] for r in rs) / len(rs)


add("C", "哪个部门的平均薪资最高？只回部门名。", pick_dept(avg_salary, True))
add("C", "哪个部门的平均薪资最低？只回部门名。", pick_dept(avg_salary, False))
add("C", "哪个部门的薪资最高值最高？只回部门名。", pick_dept(lambda rs: max(r["salary"] for r in rs), True))
add("C", "哪个部门的薪资最高值最低？只回部门名。", pick_dept(lambda rs: max(r["salary"] for r in rs), False))
add("C", "哪个部门的薪资最低值最高？只回部门名。", pick_dept(lambda rs: min(r["salary"] for r in rs), True))
add("C", "哪个部门的薪资最低值最低？只回部门名。", pick_dept(lambda rs: min(r["salary"] for r in rs), False))
add("C", "哪个部门的最高与最低薪资差距最大？只回部门名。",
    pick_dept(lambda rs: max(r["salary"] for r in rs) - min(r["salary"] for r in rs), True))
add("C", "哪个部门的最高与最低薪资差距最小？只回部门名。",
    pick_dept(lambda rs: max(r["salary"] for r in rs) - min(r["salary"] for r in rs), False))

ranked = sorted(avg, key=lambda d: avg[d], reverse=True)
add("C", "平均薪资第二高的部门是哪个？只回部门名。", ranked[1])
add("C", "平均薪资第三高的部门是哪个？只回部门名。", ranked[2])

add("C", "平均薪资低于全公司平均的部门有几个？只回数字。", sum(1 for d in DEPTS if avg[d] < global_avg))
add("C", "平均薪资高于全公司平均的部门有几个？只回数字。", sum(1 for d in DEPTS if avg[d] > global_avg))
add("C", "平均薪资超过 20000 的部门有几个？只回数字。", sum(1 for d in DEPTS if avg[d] > 20000))
add("C", "平均薪资低于 20000 的部门有几个？只回数字。", sum(1 for d in DEPTS if avg[d] < 20000))

add("C", "哪个部门的平均入职年份最早？只回部门名。", pick_dept(avg_year, False))
by_year = sorted(DEPTS, key=lambda d: avg_year(by_dept[d]))
add("C", "平均入职年份第二早的部门是哪个？只回部门名。", by_year[1])

for year in YEARS:
    add("C", f"{year} 年入职的人分布在几个部门？只回数字。", len({r["dept"] for r in rows_where(hire_year=year)}))

r2020 = rows_where(hire_year=2020)
add("C", "2020 年入职的人里薪资最高的是哪个部门？只回部门名。", unique_top(r2020, "salary")["dept"])
add("C", "2020 年入职的人里薪资最低的是哪个部门？只回部门名。", unique_top(r2020, "salary", False)["dept"])
add("C", "研发部与产品部的平均薪资相差多少？只回数字。", avg["研发"] - avg["产品"])

# ---- checks + shuffle + write ----
assert len(tasks) == 80, len(tasks)
counts = Counter(t["type"] for t in tasks)
assert all(counts[t] >= 25 for t in ("A", "B", "C")), counts
assert len({t["question"] for t in tasks}) == 80
assert all(t["gold"] for t in tasks)

rng = random.Random(42)
rng.shuffle(tasks)
for i, t in enumerate(tasks, 1):
    t["id"] = f"t{i:03d}"

lines = [json.dumps(t, ensure_ascii=False) for t in tasks]
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"wrote {OUT} ({len(tasks)} tasks, {dict(counts)})")
print("sample:", lines[0])
