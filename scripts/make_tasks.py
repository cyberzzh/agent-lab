# Generate the 80-task table QA benchmark (fixed seed, harder set).
import csv
import json
import random
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "data" / "table.csv"
OUT = ROOT / "data" / "tasks.jsonl"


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
BY_DEPT = defaultdict(list)
for r in ROWS:
    BY_DEPT[r["dept"]].append(r)


def mean(xs):
    return sum(xs) / len(xs)


def median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def rows_where(**cond):
    return [r for r in ROWS if all(r[k] == v for k, v in cond.items())]


def unique_top(rows, key, maximize=True):
    vals = [r[key] for r in rows]
    assert vals, "empty rows"
    target = max(vals) if maximize else min(vals)
    winners = [r for r in rows if r[key] == target]
    assert len(winners) == 1, f"tie on {key}: {[w['name'] for w in winners]}"
    return winners[0]


def fmt(value):
    if isinstance(value, float):
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return f"{value:.2f}"
    return str(value)


def avg_sal(d):
    return mean([r["salary"] for r in BY_DEPT[d]])


def avg_year(d):
    return mean([r["hire_year"] for r in BY_DEPT[d]])


def dept_median(d):
    return median([r["salary"] for r in BY_DEPT[d]])


def unique_dept(frac_map, maximize=True):
    target = max(frac_map.values()) if maximize else min(frac_map.values())
    winners = [d for d, v in frac_map.items() if v == target]
    assert len(winners) == 1, f"tie on group: {winners}"
    return winners[0]


# 各组平均值必须互不相同（排名类题目的前提）
sal_frac = {d: Fraction(sum(r["salary"] for r in BY_DEPT[d]), len(BY_DEPT[d])) for d in DEPTS}
year_frac = {d: Fraction(sum(r["hire_year"] for r in BY_DEPT[d]), len(BY_DEPT[d])) for d in DEPTS}
assert len(set(sal_frac.values())) == len(DEPTS), "dept avg salary tie"
assert len(set(year_frac.values())) == len(DEPTS), "dept avg year tie"

dept_rank = sorted(DEPTS, key=lambda d: sal_frac[d], reverse=True)
year_rank = sorted(DEPTS, key=lambda d: year_frac[d])
global_mean = mean([r["salary"] for r in ROWS])
global_median = median([r["salary"] for r in ROWS])
global_year = mean([r["hire_year"] for r in ROWS])

tasks = []


def add(kind, question, gold):
    tasks.append({"type": kind, "question": question, "gold": fmt(gold)})


# ============ A：先算阈值/中位数，再在子集里取极值（25） ============
for d in DEPTS:
    rs = BY_DEPT[d]
    dmean = avg_sal(d)
    dmed = dept_median(d)
    above_mean = [r for r in rs if r["salary"] > dmean]
    below_mean = [r for r in rs if r["salary"] < dmean]
    above_med = [r for r in rs if r["salary"] > dmed]
    below_med = [r for r in rs if r["salary"] < dmed]
    add("A", f"{d}部里，薪资高于本部门平均薪资的人中，薪资最高的是谁？只回姓名。",
        unique_top(above_mean, "salary")["name"])
    add("A", f"{d}部里，薪资低于本部门平均薪资的人中，薪资最低的是谁？只回姓名。",
        unique_top(below_mean, "salary", False)["name"])
    add("A", f"{d}部里，薪资高于本部门薪资中位数的人中，薪资最高的是谁？只回姓名。",
        unique_top(above_med, "salary")["name"])
    add("A", f"{d}部里，薪资低于本部门薪资中位数的人中，薪资最低的是谁？只回姓名。",
        unique_top(below_med, "salary", False)["name"])

add("A", "全公司里，薪资高于全公司平均薪资的人中，薪资最高的是谁？只回姓名。",
    unique_top([r for r in ROWS if r["salary"] > global_mean], "salary")["name"])

# ============ B：工具不直接给的计算（中位数、占比、阈值、区间） ============
add("B", "全公司薪资中位数是多少？只回数字。", global_median)
for d in DEPTS:
    add("B", f"{d}部薪资中位数是多少？只回数字。", dept_median(d))
for y in YEARS[:6]:
    add("B", f"{y} 年入职的人薪资中位数是多少？只回数字。", median([r["salary"] for r in rows_where(hire_year=y)]))

total_sal = sum(r["salary"] for r in ROWS)
for d in DEPTS:
    add("B", f"{d}部工资总额占全公司的百分比是多少？只回数字，保留两位小数。",
        round(100 * sum(r["salary"] for r in BY_DEPT[d]) / total_sal, 2))

add("B", "薪资高于 30000 的员工有多少人？只回数字。", sum(1 for r in ROWS if r["salary"] > 30000))
add("B", "薪资低于 20000 的员工有多少人？只回数字。", sum(1 for r in ROWS if r["salary"] < 20000))
add("B", "薪资在 20000 到 30000 之间（含两端）的员工有多少人？只回数字。",
    sum(1 for r in ROWS if 20000 <= r["salary"] <= 30000))
add("B", "薪资高于 40000 的员工有多少人？只回数字。", sum(1 for r in ROWS if r["salary"] > 40000))
add("B", "薪资低于 25000 的员工有多少人？只回数字。", sum(1 for r in ROWS if r["salary"] < 25000))

add("B", "2016 到 2018 年入职的员工平均薪资是多少？只回数字。",
    mean([r["salary"] for r in ROWS if 2016 <= r["hire_year"] <= 2018]))
add("B", "2019 到 2021 年入职的员工平均薪资是多少？只回数字。",
    mean([r["salary"] for r in ROWS if 2019 <= r["hire_year"] <= 2021]))
add("B", "2022 到 2024 年入职的员工平均薪资是多少？只回数字。",
    mean([r["salary"] for r in ROWS if 2022 <= r["hire_year"] <= 2024]))
add("B", "2020 年以前入职的员工平均薪资是多少？只回数字。",
    mean([r["salary"] for r in ROWS if r["hire_year"] < 2020]))
add("B", "2020 年及以后入职的员工平均薪资是多少？只回数字。",
    mean([r["salary"] for r in ROWS if r["hire_year"] >= 2020]))

add("B", "全公司薪资最高与最低相差多少？只回数字。",
    max(r["salary"] for r in ROWS) - min(r["salary"] for r in ROWS))

# ============ C：基于派生量的比较 / 占比 / 差值（25） ============
ratio_gt_mean = {d: Fraction(sum(1 for r in BY_DEPT[d] if r["salary"] > global_mean), len(BY_DEPT[d])) for d in DEPTS}
ratio_gt_30k = {d: Fraction(sum(1 for r in BY_DEPT[d] if r["salary"] > 30000), len(BY_DEPT[d])) for d in DEPTS}
ratio_gt_35k = {d: Fraction(sum(1 for r in BY_DEPT[d] if r["salary"] > 35000), len(BY_DEPT[d])) for d in DEPTS}
ratio_below_own_mean = {d: Fraction(sum(1 for r in BY_DEPT[d] if r["salary"] < avg_sal(d)), len(BY_DEPT[d])) for d in DEPTS}

add("C", "薪资高于全公司平均薪资的员工比例最高的部门是哪个？只回部门名。", unique_dept(ratio_gt_mean, True))
add("C", "薪资高于全公司平均薪资的员工比例最低的部门是哪个？只回部门名。", unique_dept(ratio_gt_mean, False))
add("C", "薪资高于 30000 的员工比例最高的部门是哪个？只回部门名。", unique_dept(ratio_gt_30k, True))
add("C", "薪资高于 35000 的员工比例最低的部门是哪个？只回部门名。", unique_dept(ratio_gt_35k, False))
add("C", "薪资低于本部门平均薪资的员工比例最高的部门是哪个？只回部门名。", unique_dept(ratio_below_own_mean, True))
add("C", "薪资低于本部门平均薪资的员工比例最低的部门是哪个？只回部门名。", unique_dept(ratio_below_own_mean, False))

add("C", "平均薪资高于全公司平均薪资的部门有几个？只回数字。", sum(1 for d in DEPTS if avg_sal(d) > global_mean))
add("C", "平均薪资低于全公司平均薪资的部门有几个？只回数字。", sum(1 for d in DEPTS if avg_sal(d) < global_mean))
add("C", "薪资中位数高于全公司薪资中位数的部门有几个？只回数字。", sum(1 for d in DEPTS if dept_median(d) > global_median))
add("C", "薪资中位数低于全公司薪资中位数的部门有几个？只回数字。", sum(1 for d in DEPTS if dept_median(d) < global_median))

med_diff = {d: abs(dept_median(d) - global_median) for d in DEPTS}
add("C", "哪个部门的薪资中位数与全公司薪资中位数差距最大？只回部门名。", unique_dept(med_diff, True))

diff_from_mean = {d: abs(avg_sal(d) - global_mean) for d in DEPTS}
add("C", "哪个部门的平均薪资与全公司平均薪资差距最大？只回部门名。", unique_dept(diff_from_mean, True))

diff_from_year = {d: abs(avg_year(d) - global_year) for d in DEPTS}
add("C", "哪个部门的平均入职年份与全公司平均入职年份差距最大？只回部门名。", unique_dept(diff_from_year, True))

add("C", "各部门平均薪资的极差是多少？只回数字。",
    max(avg_sal(d) for d in DEPTS) - min(avg_sal(d) for d in DEPTS))
add("C", "全公司平均薪资与全公司薪资中位数的差是多少？只回数字。", abs(global_mean - global_median))
add("C", "平均薪资排名前 3 的部门，员工人数合计是多少？只回数字。",
    sum(len(BY_DEPT[d]) for d in dept_rank[:3]))
add("C", "平均薪资排名后 3 的部门，员工人数合计是多少？只回数字。",
    sum(len(BY_DEPT[d]) for d in dept_rank[-3:]))

depts_with_40k = [d for d in DEPTS if any(r["salary"] > 40000 for r in BY_DEPT[d])]
depts_with_20k = [d for d in DEPTS if any(r["salary"] < 20000 for r in BY_DEPT[d])]
add("C", "薪资高于 40000 的员工来自几个部门？只回数字。", len(depts_with_40k))
add("C", "薪资低于 20000 的员工来自几个部门？只回数字。", len(depts_with_20k))
add("C", "平均薪资最高的部门，员工人数是多少？只回数字。", len(BY_DEPT[dept_rank[0]]))
add("C", "平均入职年份最早和最晚的部门，平均薪资相差多少？只回数字。",
    abs(avg_sal(year_rank[0]) - avg_sal(year_rank[-1])))

# 平均薪资低于全公司平均的部门里，人数最多的
below = [d for d in DEPTS if avg_sal(d) < global_mean]
assert below
max_below = max(below, key=lambda d: len(BY_DEPT[d]))
assert sum(1 for d in below if len(BY_DEPT[d]) == len(BY_DEPT[max_below])) == 1
add("C", "平均薪资低于全公司平均的部门里，员工人数最多的是哪个部门？只回部门名。", max_below)

add("C", "哪个部门的平均薪资与全公司平均薪资差距最小？只回部门名。", unique_dept(diff_from_mean, False))
add("C", "哪个部门的平均入职年份与全公司平均入职年份差距最小？只回部门名。", unique_dept(diff_from_year, False))
range_map = {d: max(r["salary"] for r in BY_DEPT[d]) - min(r["salary"] for r in BY_DEPT[d]) for d in DEPTS}
add("C", "哪个部门内部最高薪资与最低薪资的差距最小？只回部门名。", unique_dept(range_map, False))

# ============ 校验并写出 ============
counts = Counter(t["type"] for t in tasks)
print("counts:", counts)
assert len(tasks) == 80, len(tasks)
assert all(counts[k] >= 25 for k in "ABC"), counts
assert len({t["question"] for t in tasks}) == 80
assert all(t["gold"] for t in tasks)

rng = random.Random(42)
rng.shuffle(tasks)
for i, t in enumerate(tasks, 1):
    t["id"] = f"t{i:03d}"

lines = [json.dumps(t, ensure_ascii=False) for t in tasks]
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"wrote {OUT} ({len(tasks)} tasks)")
print("sample:", lines[0])
