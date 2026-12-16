import pytest

from agent.run import parse_action

BASE = '{"thought": "查一下", "action": "query", "args": {"where": {"dept": "研发"}}}'


def test_plain_json():
    assert parse_action(BASE)["action"] == "query"


def test_code_fence():
    text = "```json\n" + BASE + "\n```"
    assert parse_action(text)["action"] == "query"


def test_noise_around_json():
    text = "好的，我先查询一下：\n" + BASE + "\n希望有帮助。"
    assert parse_action(text)["action"] == "query"


def test_python_literal_none():
    text = '{"action": "query", "args": {"where": {"dept": "研发"}, "columns": None}}'
    action = parse_action(text)
    assert action["args"]["columns"] is None


def test_trailing_comma():
    text = '{"action": "query", "args": {"where": {"dept": "研发"},},}'
    assert parse_action(text)["action"] == "query"


def test_truncated_json_raises():
    text = '{"action": "query", "args": {"where": '
    with pytest.raises(ValueError):
        parse_action(text)


def test_two_objects_take_first():
    text = BASE + '\n然后我再说一句：{"action": "finish"}'
    assert parse_action(text)["action"] == "query"


def test_none_inside_string_is_kept():
    text = '{"thought": "None of these", "action": "query", "args": {},}'
    # 注意尾随逗号：强制走模糊解析路径
    assert parse_action(text)["thought"] == "None of these"
    
def test_none_inside_string_is_kept():
    text = '{"thought": "None of these", "action": "query", "args": {},}'
    # 注意尾随逗号：强制走模糊解析路径
    assert parse_action(text)["thought"] == "None of these"