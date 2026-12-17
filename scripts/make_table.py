"""Generate a 120-row synthetic employee table (deterministic)."""
import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "table.csv"

rng = random.Random(2026)

SURNAMES = "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
GIVEN = "伟芳娜敏静丽强磊军洋勇艳杰涛明超霞平刚文斌宇浩欣悦婷琳鹏飞博晨楠琪瑞宁涵"

names = []
seen = set()
while len(names) < 120:
    n = rng.choice(SURNAMES) + rng.choice(GIVEN)
    if n not in seen:
        seen.add(n)
        names.append(n)

depts = ["研发"] * 28 + ["产品"] * 24 + ["设计"] * 20 + ["运营"] * 18 + ["市场"] * 16 + ["财务"] * 14
rng.shuffle(depts)

years = [rng.randint(2015, 2024) for _ in range(120)]
salaries = rng.sample(range(15000, 55001, 250), 120)

with open(OUT, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["name", "dept", "hire_year", "salary"])
    for name, dept, year, salary in zip(names, depts, years, salaries):
        w.writerow([name, dept, year, salary])

print(f"wrote {OUT} (120 rows)")
