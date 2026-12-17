# 九个判分用例
# 用来验证 agent/run.py中score(answer, glod)中的判分逻辑

from agent.score import score

def test_numeric_float():
    assert score("38000.0", "38000")


def test_thousands_separator():
    assert score("38,000", "38000")


def test_fullwidth_digits():
    assert score("３８０００", "38000")


def test_int_vs_float():
    assert score("30200", "30200.0")


def test_dept_suffix():
    assert score("研发部", "研发")


def test_whitespace():
    assert score("王强 ", "王强")


def test_wrong_answer():
    assert not score("王强", "李娜")


def test_numeric_tolerance_not_too_loose():
    assert not score("30200.01", "30200")


def test_unit_suffix():
    assert score("30600元", "30600")
