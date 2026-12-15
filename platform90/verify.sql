-- Independent assertions for a completed 90-day synthetic replay.
WITH bronze AS (
 SELECT count(*) AS n, count(DISTINCT event_id) AS ids FROM workspace.reconiq.scale_bronze
), silver AS (
 SELECT count(*) AS accepted FROM workspace.reconiq.scale_silver
), rejected AS (
 SELECT count(*) AS invalid FROM workspace.reconiq.scale_quarantine WHERE rejection='invalid_amount'
), matches AS (
 SELECT count(DISTINCT business_date) AS days, count(*) AS groups_n,
   count_if(outcome IN ('exact','combined','split','repost')) AS matched,
   count_if(outcome='missing') AS missing,
   count_if(outcome='unlinked') AS unlinked,
   sum(cleared) AS cleared, sum(posted) AS posted
 FROM workspace.reconiq.scale_gold
), daily AS (
 SELECT count_if(missing_n=21) AS spike_days FROM (
  SELECT business_date, count_if(outcome='missing') AS missing_n
  FROM workspace.reconiq.scale_gold GROUP BY business_date
 )
)
SELECT n,ids,accepted,invalid,days,groups_n,matched,missing,unlinked,spike_days,cleared,posted, assert_true(n=ids AND n=accepted+invalid AND invalid=90 AND days=90
 AND groups_n=108090 AND matched=107540 AND missing=190 AND unlinked=90 AND spike_days=5,
 'Scale fixture totals failed') AS verified
FROM bronze CROSS JOIN silver CROSS JOIN rejected CROSS JOIN matches CROSS JOIN daily
