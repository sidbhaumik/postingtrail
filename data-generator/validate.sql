WITH labels AS (
 SELECT id+104829 txn, run_id,
 CASE id WHEN 0 THEN array('DATA-204','OPS-203','OPS-101')[run_id-1]
 WHEN 1 THEN 'OPS-205' WHEN 2 THEN 'OPS-206' WHEN 3 THEN 'OPS-203'
 WHEN 4 THEN 'OPS-201' ELSE 'OPS-101' END expected
 FROM range({n}) CROSS JOIN (VALUES (1),(2),(3)) r(run_id)
), checked AS (
 SELECT l.run_id, count(*) total,count(distinct txn) unique_items,
 count_if(g.policy_id='OPS-101') matched,
 count_if(NOT (g.policy_id <=> expected)) failed,
 sum(amount_cents) cents,
 max(if(txn=104829,g.policy_id,null)) sample_policy
 FROM labels l LEFT JOIN {prefix}gold_transaction_360 g
 ON g.run_id=l.run_id AND g.purchase_ref=concat('TXN-',txn)
 GROUP BY l.run_id
)
SELECT run_id,total,matched,sample_policy,cents,
 if(total={n} AND unique_items={n} AND failed=0
 AND matched={n}-if(run_id=3,4,5)
 AND cents=(SELECT sum(amount_cents) FROM {prefix}bronze_clearing)
 AND (SELECT count_if(verified) FROM {prefix}silver_batch)=5,
 'PASS',raise_error('Replay validation failed')) status
FROM checked ORDER BY run_id
