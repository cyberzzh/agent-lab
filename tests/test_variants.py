import json

import agent.run as agent_run
from agent.run import build_system_prompt, exec_tool, truncate_obs
from agent.variants import BAD_VARIANTS, VARIANTS, stats_with_median


def test_six_variants_two_bad():
    assert len(VARIANTS) == 6
    assert len(BAD_VARIANTS) == 2
    assert BAD_VARIANTS <= set(VARIANTS)


def test_variant_prompts():
    assert "truncated" in build_system_prompt(
        VARIANTS["v2_narrow_query"].get("tool_specs"),
        VARIANTS["v2_narrow_query"].get("extra_prompt", ""),
    )
    assert "stats" not in build_system_prompt(VARIANTS["v4_no_stats"]["tool_specs"], "")
    assert "median" in build_system_prompt(VARIANTS["v3_median_tool"]["tool_specs"], "")


def test_truncate_obs_limit():
    text = "x" * 1000
    assert truncate_obs(text, None) == (text, False)
    short, flag = truncate_obs(text, 80)
    assert flag and len(short) < len(text)


def test_no_stats_variant_blocks_stats():
    err = exec_tool("stats", {"column": "salary", "agg": "mean"}, VARIANTS["v4_no_stats"]["tools"])
    assert "unknown tool" in json.loads(err)["error"]


def test_median_tool():
    result = json.loads(stats_with_median("salary", "median", "dept"))
    assert len(result["groups"]) == 6
    assert all(isinstance(v, (int, float)) for v in result["groups"].values())


def test_run_accepts_strategy(monkeypatch):
    monkeypatch.setattr(
        agent_run,
        "llm",
        lambda messages: {
            "content": '{"thought": "x", "action": "finish", "args": {"answer": "42"}}',
            "usage": {},
        },
    )
    result = agent_run.run("q", strategy=VARIANTS["v2_narrow_query"])
    assert result["answer"] == "42"
    assert "truncated" in result["trace"][0]["messages"][0]["content"]
