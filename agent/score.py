"""判分：把模型答案和 gold 都归一化之后再比。"""
import math
import re
import unicodedata


def normalize(text) -> str:
    s = unicodedata.normalize("NFKC", str(text)).strip().lower()
    s = s.replace(",", "").replace("，", "")
    s = re.sub(r"\s+", "", s)
    s = s.strip("。.!！")
    if len(s) > 1 and s.endswith("部"):
        s = s[:-1]
    return s


def _to_number(s: str):
    s = s.rstrip("元个人员年")
    try:
        return float(s)
    except ValueError:
        return None


def score(answer, gold) -> bool:
    a, g = normalize(answer), normalize(gold)
    na, ng = _to_number(a), _to_number(g)
    if na is not None and ng is not None:
        return math.isclose(na, ng, rel_tol=0, abs_tol=0.005)
    return a == g
