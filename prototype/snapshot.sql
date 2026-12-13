WITH postings AS (
 SELECT run_id, clearing_id, sort_array(collect_list(posted_cents)) posts
 FROM workspace.reconiq.v1_n120_s42_silver_link GROUP BY run_id, clearing_id
)
SELECT to_json(struct(g.*, p.posts, b.expected_rows, b.received_rows, b.received_cents,
 date_format(from_utc_timestamp(g.as_of,'America/Chicago'),'HH:mm') AS local_time,
 date_format(from_utc_timestamp(g.as_of,'America/Chicago'),'MMM d, yyyy') AS local_day))
FROM workspace.reconiq.v1_n120_s42_gold_transaction_360 g
JOIN postings p USING(run_id, clearing_id)
JOIN workspace.reconiq.v1_n120_s42_silver_batch b
 ON g.run_id=b.run_id AND g.batch_id=b.batch_id
ORDER BY g.run_id, g.purchase_ref
LIMIT 361
