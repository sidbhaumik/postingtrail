-- Keep both sides independent. Never fan out amounts through a candidate join.
SELECT 'clearing',to_json(struct(c.*)) FROM workspace.reconiq.v1_n120_s42_bronze_clearing c
UNION ALL
SELECT 'posting',to_json(struct(p.*)) FROM workspace.reconiq.v1_n120_s42_bronze_posting p
UNION ALL
SELECT 'manifest',to_json(struct(m.*)) FROM workspace.reconiq.v1_n120_s42_manifest m
UNION ALL
SELECT 'runs',to_json(struct(r.*)) FROM workspace.reconiq.v1_n120_s42_runs r
UNION ALL
SELECT 'benchmark',to_json(named_struct('run_id',run_id,'n',count(*),'cents',sum(amount_cents),
 'matched',count_if(policy_id='OPS-101')))
FROM workspace.reconiq.v1_n120_s42_gold_result GROUP BY run_id
