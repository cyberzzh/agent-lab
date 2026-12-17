#判分函数：把模型答案和 gold 都归一化之后再比。
import math
import re
import unicodedata

# 把脏答案洗干净
def normalize(text) -> str:
    s = unicodedata.normalize("NFKC", str(text)).strip().lower()
    s = s.replace(",", "").replace(",", "")
    s = re.sub(r"\s+", "", s)
    s = s.strip("。.!!")
    if len(s) > 1 and s.endswith("部"):
        s = s[:-1]
    return s

# 尝试把字符串转成数字
def _to_number(s: str):
    s = s.rstrip("元个人员年")  #去掉末尾的单位
    try:
        return float(s)
    except ValueError:
        return None

# 核心判分
def score(answer, gold) -> bool:
    a, g = normalize(answer), normalize(gold) # 两边都归一化
    na, ng = _to_number(a), _to_number(g)     # 两边都尝试转数字

    #分流，两个都是数字用math.isclose比较，否则，字符精确比较
    if na is not None and ng is not None:
        return math.isclose(na, ng, rel_tol=0, abs_tol=0.005)
    return a == g
