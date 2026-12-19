# W6：6 个策略变体

W6 的交付物是「变体池」。基线 `v0_base` 是 W5 那套；另外 5 个各改一处，其中 2 个故意做差，用来检查搜索能不能把它们筛掉。

| 变体 | 改什么 | 预期 | 依据 |
|---|---|---|---|
| `v0_base` | 不变 | 基线 67.5% | W5 结果 |
| `v1_full_obs` | observation 不截断（500 → 无） | B/C 可能变好，token 上升 | B 类要先拉行再算，500 字看不全 |
| `v2_narrow_query` | system prompt 追加：结果被截断就缩小 columns 或分批查 | 可能变好，步数上升 | 不去改截断本身，而是让模型绕开它 |
| `v3_median_tool` | 工具改造：`stats` 的 agg 增加 `median` | B 类中位数题变好 | B 类 13 道题要中位数，`stats` 以前不算 |
| `v4_no_stats` | 去掉 `stats` 工具（负对照） | 明显变差 | 只剩 query，聚合全得手算 |
| `v5_short_obs` | observation 截断改成 80 字（负对照） | 明显变差 | 给模型的信息太少 |

为什么是这几类：W5 的分类型表里 B 最弱（30%），B 又集中在中位数、占比、阈值这些 `stats` 不直接给的操作上；另外 500 字的 observation 截断也可能让 B 看不到完整数据。所以池子里同时放「改上下文」「改 prompt」「改工具」和两个负对照——差异能解释，不是随机的。

## 怎么跑

```
python scripts/run_bench.py --variant v1_full_obs --limit 15
```

每个变体跑完都会在 `data/runs/bench-*.json` 的 summary 里记下 `variant`。W7 的小样本搜索就用 `--variant` 和 `--limit` 组合跑 15 题。

## 冒烟结果（2026-12-19，前 2 题）

只验证链路，不代表准确率。t001 是 B，t002 是 C。

| 变体 | t001 | t002 | avg_steps | 截断 | total_tokens |
|---|---|---|---|---|---|
| v0_base | ✗ | ✓ | 7.0 | 1 | 19308 |
| v1_full_obs | ✓ | ✓ | 3.5 | 0 | 15024 |
| v2_narrow_query | ✗ | ✓ | 7.0 | 1 | 16882 |
| v3_median_tool | ✗ | ✓ | 3.5 | 0 | 3468 |
| v4_no_stats | ✗ | ✓ | 7.0 | 1 | 17100 |
| v5_short_obs | ✗ | ✓ | 10.0 | 2 | 25261 |

6 个变体都跑出了 `variant` 字段，没有运行错误。2 题看不出好坏；`v1_full_obs` 在这 2 题上全对且不截断，和“B 需要完整行”的方向一致，但样本太小，不能当结论。结果文件在 `data/runs/bench-*-w6smoke-*.json`。

## 状态

6 个变体都已在 t001/t002 上冒烟通过；全量对照和小样本搜索还没跑——那是 W7/W8 的事。`tests/test_variants.py` 覆盖 6 个变体、两个负对照、工具屏蔽和 median 工具。
