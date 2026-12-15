WITH days AS (
 SELECT business_date, sum(group_count) AS groups_n,
   sum(if(outcome IN ('exact','combined','split','repost'),group_count,0)) AS matched,
   sum(if(outcome='missing',group_count,0)) AS missing,
   sum(clearing_cents) AS cleared,sum(posting_cents) AS posted
 FROM workspace.reconiq.scale_daily GROUP BY business_date
), runs AS (
 SELECT * FROM workspace.reconiq.scale_runs ORDER BY recorded_at DESC LIMIT 15
), rejected AS (
 SELECT rejection,count(*) AS records,min(business_date) AS first_day,max(business_date) AS last_day
 FROM workspace.reconiq.scale_quarantine GROUP BY rejection
), outcomes AS (
 SELECT outcome,sum(group_count) AS records,sum(clearing_cents) AS cents
 FROM workspace.reconiq.scale_daily GROUP BY outcome
)
SELECT 'days',to_json(struct(d.*)) FROM days d
UNION ALL SELECT 'runs',to_json(struct(r.*)) FROM runs r
UNION ALL SELECT 'rejected',to_json(struct(q.*)) FROM rejected q
UNION ALL SELECT 'outcomes',to_json(struct(o.*)) FROM outcomes o
