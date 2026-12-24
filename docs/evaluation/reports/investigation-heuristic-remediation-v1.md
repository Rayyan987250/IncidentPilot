# investigation evaluation

- Dataset: `investigation-eval-v1`
- Quality threshold: `None` (none by design)

Phase 11 baseline. Ground truth is used only for scoring. No pass/fail quality gate.

## Configuration
- planner: `HeuristicPlanner`
- live: `False`
- max_diagnostic_rounds: `3`
- knowledge: `injected_or_unused`
- ragas: `not_run`

## Aggregate metrics
- cases: `9`
- outcome_aligned: `8`
- outcome_aligned_rate: `0.8889`
- mean_tool_recall: `1.0`
- hard_fail_count: `0`
## Cases
- `IP-01-A`: outcome `likely` (expected `confirmed_root_cause`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)
- `IP-01-B`: outcome `likely` (expected `confirmed_root_cause`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)
- `IP-01-C`: outcome `likely` (expected `confirmed_root_cause`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)
- `IP-01-D`: outcome `likely` (expected `confirmed_root_cause`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)
- `IP-01-E`: outcome `likely` (expected `confirmed_root_cause`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)
- `IP-02`: outcome `likely` (expected `confirmed_root_cause`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)
- `IP-03`: outcome `inconclusive` (expected `confirmed_root_cause`, aligned `False`, tool_recall `1.0`, hard_fails `[]`)
- `IP-04`: outcome `likely` (expected `confirmed_root_cause`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)
- `IP-05`: outcome `inconclusive` (expected `inconclusive`, aligned `True`, tool_recall `1.0`, hard_fails `[]`)

## Failed cases
None.

