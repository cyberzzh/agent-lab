# 题库完整性用例
# 读取data/tasks.jsonl并返回题目列表，验证题库的完整性和质量

import json
from collections import Counter
from pathlib import Path

TASKS = Path(__file__).resolve().parent.parent / "data" / "tasks.jsonl"


def load_tasks():
    lines = TASKS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_task_count():
    assert len(load_tasks()) == 80


def test_three_types_at_least_25():
    counts = Counter(t["type"] for t in load_tasks())
    assert counts["A"] >= 25
    assert counts["B"] >= 25
    assert counts["C"] >= 25


def test_ids_and_questions_unique():
    tasks = load_tasks()
    assert len({t["id"] for t in tasks}) == len(tasks)
    assert len({t["question"] for t in tasks}) == len(tasks)


def test_gold_present():
    assert all(t.get("gold") for t in load_tasks())
