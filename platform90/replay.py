# Databricks notebook source
"""Synthetic replay. Run as a serverless Lakeflow Job, with no external input."""
import json
import time

dbutils.widgets.text("mode", "verify")
dbutils.widgets.text("job_run", "interactive")
mode = dbutils.widgets.get("mode")
job_run = dbutils.widgets.get("job_run")
if not job_run.isdecimal():
    job_run = str(time.time_ns())
sql = spark.sql
sql("CREATE SCHEMA IF NOT EXISTS workspace.reconiq")
sql("USE CATALOG workspace")
sql("USE SCHEMA reconiq")

# COMMAND ----------
# Range boundaries are half-open business days. Each purchase is generated on Spark executors.
def source(lo, hi):
    sql(f"""
    CREATE OR REPLACE TEMP VIEW deliveries AS
    WITH seeds AS (
      SELECT id, id DIV 1200 AS day_no, id % 1200 AS slot,
        date_add(DATE '2026-09-14', CAST(id DIV 1200 AS INT)) AS business_date,
        6000 + pmod(xxhash64(id,42),12000) AS account_id,
        100 + CAST(500 * pow(pmod(xxhash64(id,43),1000000)/1000000.0,3) AS BIGINT) AS merchant_id,
        CAST(1000 + 95000 * pow(pmod(xxhash64(id,44),1000000)/1000000.0,5) AS BIGINT) AS amount
      FROM range({lo*1200},{hi*1200})
    ), classified AS (
      SELECT *, CASE
        WHEN slot=0 OR (day_no BETWEEN 60 AND 64 AND slot BETWEEN 10 AND 29) THEN 'missing'
        WHEN slot=1 THEN 'mismatch' WHEN slot=2 THEN 'duplicate'
        WHEN slot=3 THEN 'split' WHEN slot=4 THEN 'combined' WHEN slot=5 THEN 'repost'
        WHEN slot=6 THEN 'partial' ELSE 'exact' END AS kind,
        CAST(amount DIV 3 AS BIGINT) AS fraction
      FROM seeds
    ), feeds AS (
      SELECT *, array(
        named_struct('side','C','amounts',IF(kind='combined',array(fraction,amount-fraction),array(amount))),
        named_struct('side','P','amounts',CASE kind
          WHEN 'missing' THEN array() WHEN 'mismatch' THEN array(amount-500)
          WHEN 'duplicate' THEN array(amount,amount) WHEN 'split' THEN array(fraction,amount-fraction)
          WHEN 'repost' THEN array(amount,-amount,amount) WHEN 'partial' THEN array(fraction,amount-2*fraction)
          ELSE array(amount) END),
        named_struct('side','O','amounts',IF(slot=7,array(amount),array())),
        named_struct('side','X','amounts',IF(slot=8,array(0L),array()))
      ) AS packets FROM classified
    )
    SELECT business_date,concat(packet.side,'-',id,'-',pos) AS event_id,
      IF(packet.side='C','C','P') AS side,
      concat(IF(packet.side='O','ORPHAN-','TXN-'),id) AS purchase_ref,
      account_id,merchant_id,'USD' AS currency,cents,
      IF(cents<0,concat('P-',id,'-0'),NULL) AS reversal_of
    FROM feeds LATERAL VIEW explode(packets) x AS packet
               LATERAL VIEW posexplode(packet.amounts) y AS pos,cents
    """)


def merge(name, query, keys, lo, hi):
    sql(f"CREATE OR REPLACE TEMP VIEW incoming AS {query}")
    sql(f"CREATE TABLE IF NOT EXISTS {name} USING DELTA AS SELECT * FROM incoming WHERE false")
    join = ' AND '.join(f't.{key}=s.{key}' for key in keys.split())
    sql(f"""MERGE INTO {name} t USING incoming s
        ON {join} AND t.business_date>=date_add(DATE '2026-09-14',{lo})
        AND t.business_date<date_add(DATE '2026-09-14',{hi})
        WHEN NOT MATCHED THEN INSERT *""")


# COMMAND ----------
def process(lo,hi,phase):
    start=time.monotonic()
    source(lo,hi)
    window=f"business_date>=date_add(DATE '2026-09-14',{lo}) AND business_date<date_add(DATE '2026-09-14',{hi})"
    merge('scale_bronze','SELECT * FROM deliveries','business_date event_id',lo,hi)
    loaded=time.monotonic()
    sql(f"""CREATE OR REPLACE TEMP VIEW assessed AS
        SELECT *, CASE WHEN account_id IS NULL OR purchase_ref IS NULL THEN 'missing_identity'
          WHEN currency IS NULL OR currency<>'USD' THEN 'currency'
          WHEN cents IS NULL OR cents=0 THEN 'invalid_amount'
          WHEN cents<0 AND (side='C' OR reversal_of IS NULL) THEN 'negative_without_link'
          END AS rejection
        FROM scale_bronze WHERE {window}""")
    merge('scale_quarantine','SELECT * FROM assessed WHERE rejection IS NOT NULL','business_date event_id',lo,hi)
    merge('scale_silver','SELECT * EXCEPT(rejection) FROM assessed WHERE rejection IS NULL','business_date event_id',lo,hi)
    cleaned=time.monotonic()
    # One group per reference including unmatched postings. Do not join detail to detail.
    match=f"""
    WITH links AS (
      SELECT business_date,account_id,currency,purchase_ref,merchant_id,
        count_if(side='C') nc, count_if(side='P') np,
        sum(IF(side='C',cents,0)) cleared, sum(IF(side='P',cents,0)) posted,
        count_if(cents<0) negatives,
        count(DISTINCT IF(side='P',cents,NULL)) distinct_posts,
        count(DISTINCT IF(side='C',cents,NULL)) distinct_clears,
        collect_list(named_struct('eid',event_id,'amount',cents,'side',side,'rev',reversal_of)) AS evidence
      FROM scale_silver WHERE {window}
      GROUP BY business_date,account_id,currency,purchase_ref,merchant_id
    )
    SELECT *, CASE WHEN nc=0 THEN 'unlinked' WHEN np=0 THEN 'missing'
      WHEN greatest(nc,np)>4 OR (nc>1 AND np>1) THEN 'ambiguous'
      WHEN negatives>0 THEN IF(negatives=1 AND np=3 AND nc=1 AND cleared=posted AND
        exists(evidence,a -> a.amount<0 AND exists(evidence,b ->
          b.side='P' AND b.eid=a.rev AND b.amount=-a.amount)), 'repost','reversal_review')
      WHEN nc=1 AND np=1 THEN IF(cleared=posted,'exact','mismatch')
      WHEN distinct_posts<np OR distinct_clears<nc THEN 'duplicate'
      WHEN cleared<>posted THEN IF(posted<cleared,'partial','excess')
      WHEN nc=1 THEN 'split' ELSE 'combined' END AS outcome
    FROM links"""
    merge('scale_gold',match,'business_date account_id currency purchase_ref merchant_id',lo,hi)
    matched=time.monotonic()
    # Verify row conservation, side-specific signed amounts and fixture labels for every day.
    check=sql(f"""
    WITH raw AS (
      SELECT business_date,count(*) raw_n,count(DISTINCT event_id) unique_n,
        sum(IF(side='C',cents,0)) raw_c,sum(IF(side='P',cents,0)) raw_p
      FROM scale_bronze WHERE {window} GROUP BY business_date
    ), rejects AS (
      SELECT business_date,count(*) rejected,count_if(rejection='invalid_amount') invalid
      FROM scale_quarantine WHERE {window} GROUP BY business_date
    ), checks AS (
      SELECT business_date,sum(nc+np) valid_n,sum(cleared) c,sum(posted) p,
        count_if(outcome IN ('exact','combined','split','repost')) matched_groups,
        count_if(outcome IN ('exact','combined','split','repost') AND cleared<>posted) bad,
        count_if(outcome<>CASE WHEN purchase_ref LIKE 'ORPHAN-%' THEN 'unlinked'
          WHEN CAST(split_part(purchase_ref,'-',2) AS BIGINT)%1200=0 OR
            (datediff(business_date,DATE '2026-09-14') BETWEEN 60 AND 64 AND
            CAST(split_part(purchase_ref,'-',2) AS BIGINT)%1200 BETWEEN 10 AND 29) THEN 'missing'
          -- Two partial fragments are equal exactly when the original cents divide by three.
          -- The same conservative duplicate rule as Engine 2.0 takes precedence.
          WHEN CAST(split_part(purchase_ref,'-',2) AS BIGINT)%1200=6 AND cleared%3=0 THEN 'duplicate'
          ELSE coalesce(element_at(map(1,'mismatch',2,'duplicate',3,'split',4,'combined',5,'repost',6,'partial'),
             CAST(CAST(split_part(purchase_ref,'-',2) AS BIGINT)%1200 AS INT)),'exact') END) wrong,
        count(*) groups_n
      FROM scale_gold WHERE {window} GROUP BY business_date
    )
    SELECT count(*) days,sum(raw_n) events,sum(rejected) quarantined,sum(groups_n) groups_n,
      sum(matched_groups) matched,sum(c) clearing_cents,sum(p) posting_cents,
      count_if(raw_n=unique_n AND raw_n=valid_n+rejected AND rejected=1 AND invalid=1
      AND c=raw_c AND p=raw_p AND bad=0 AND wrong=0 AND groups_n=1201) passed
    FROM raw JOIN rejects USING(business_date) JOIN checks USING(business_date)
    """).first().asDict()
    if check['passed']!=hi-lo or check['days']!=hi-lo:
        raise ValueError(str(check))
    elapsed=time.monotonic()-start
    sql(f"""INSERT INTO scale_runs VALUES ('{job_run}','{phase}',current_timestamp(),{lo},{hi},
        {check['events']},{check['quarantined']},{check['matched']},{check['groups_n']},
        {check['clearing_cents']},{check['posting_cents']},{loaded-start},{cleaned-loaded},
        {matched-cleaned},{elapsed})""")
    print(phase,check,elapsed)
    return check


sql("""CREATE TABLE IF NOT EXISTS scale_runs(
 job_run STRING, phase STRING, recorded_at TIMESTAMP, start_day INT, end_exclusive INT,
 events BIGINT, quarantined BIGINT, matched BIGINT, groups_n BIGINT,
 clearing_cents BIGINT, posting_cents BIGINT, ingest_seconds DOUBLE, quality_seconds DOUBLE,
 match_seconds DOUBLE, elapsed_seconds DOUBLE) USING DELTA""")
if mode=='verify':
    history=process(0,89,'history')
    daily=process(89,90,'increment')
    replay=process(89,90,'retry')
    if replay!=daily:
        raise ValueError('Retry changed the final day')
elif mode=='daily':
    daily=process(89,90,'increment')
else:
    raise ValueError('Expected verify or daily')
sql("""CREATE OR REPLACE VIEW scale_daily AS
 SELECT business_date,outcome,count(*) group_count,sum(nc) clearing_rows,sum(np) posting_rows,
 sum(cleared) clearing_cents,sum(posted) posting_cents
 FROM scale_gold GROUP BY business_date,outcome""")
dbutils.notebook.exit(json.dumps(daily))
