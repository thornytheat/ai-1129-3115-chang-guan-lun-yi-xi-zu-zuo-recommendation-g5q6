# 业务模块与边界测试

领域 `AI/ML` · 子方向 `搜索与推荐`。

## 功能模块

| 编号 | 业务子包 | 职责 | 核心文件 | 测试 |
|---|---|---|---|---|
| M1 | access_request | 无障碍组座申请约束与归一化 | `src/seatpair/access_request/parsing.py` | `tests/test_access_request.py` |
| M2 | performance_inventory | 按查询时间重建版本与隔离脏行 | `src/seatpair/performance_inventory/mapping.py` | `tests/test_performance_inventory.py` |
| M3 | seat_graph | 关键词和业务结构多路检索 | `src/seatpair/seat_graph/matching.py` | `tests/test_seat_graph.py` |
| M4 | companion_admission | 业务硬约束与裁决理由 | `src/seatpair/companion_admission/rules.py` | `tests/test_companion_admission.py` |
| M5 | sightline_balance | 业务价值重排和结果摘要 | `src/seatpair/sightline_balance/scoring.py` | `tests/test_sightline_balance.py` |
| M6 | seating_receipt | 批内守恒、基线对比与结果复核 | `src/seatpair/seating_receipt/metrics.py` | `tests/test_seating_receipt.py` |

## 风险与验证

| 编号 | 业务风险 | 处理位置 | 测试 |
|---|---|---|---|
| TRAP-45 | 全角、组合字符使查询证据偏移 | `src/seatpair/access_request/parsing.py` | `tests/test_access_request.py::test_original_offsets` |
| TRAP-42 | 未来版本污染索引 | `src/seatpair/seat_graph/matching.py` | `tests/test_seat_graph.py::test_session_uses_historical_index` |
| TRAP-25 | 同一版本冲突时任取一条 | `src/seatpair/performance_inventory/mapping.py` | `tests/test_performance_inventory.py::test_conflicting_revisions_are_isolated` |
| TRAP-23 | 生效窗口端点双算 | `src/seatpair/performance_inventory/mapping.py` | `tests/test_performance_inventory.py::test_exact_effective_end_belongs_to_next_window` |
| TRAP-50 | 把关键词与业务原始得分直接相加 | `src/seatpair/seat_graph/matching.py` | `tests/test_seat_graph.py::test_rank_fusion_is_scale_invariant` |
| TRAP-43 | 无正例单据评估除零 | `src/seatpair/seating_receipt/metrics.py` | `tests/test_seating_receipt.py::test_empty_truth_kept_as_separate_slice` |
| TRAP-53 | 回放顺序改变单据得分 | `src/seatpair/seating_receipt/metrics.py` | `tests/test_seating_receipt.py::test_batch_does_not_change_short_request` |
