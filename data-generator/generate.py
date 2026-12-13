"""Run with Python 3.12 and databricks-connect 17.3.x."""
import argparse
import ast
from pathlib import Path
from databricks.connect import DatabricksSession

parser = argparse.ArgumentParser()
parser.add_argument('--profile', required=True)
parser.add_argument('--size', type=int, default=120)
parser.add_argument('--seed', type=int, default=42)
args = parser.parse_args()
n, seed = args.size, args.seed
if not 120 <= n <= 100000 or not 0 <= seed <= 2147483647:
    parser.error('size must be 120..100000 and seed 0..2147483647')
spark = DatabricksSession.builder.profile(args.profile).serverless(True).getOrCreate()
sql = spark.sql
schema = 'workspace.reconiq'
sql('CREATE SCHEMA IF NOT EXISTS ' + schema)
prefix = schema + f'.v1_n{n}_s{seed}_'
print('Destination', prefix, flush=True)

def table(name, query):
    print(name, flush=True)
    sql(f'CREATE TABLE IF NOT EXISTS {prefix}{name} USING DELTA AS ' + query)

accounts = n // 2
merchants = max(10, n // 100)
table('customer', f"""
SELECT id+3000 customer_id, concat('Demo customer ',id+3000) display_alias
FROM range({accounts})""")
table('account', f"""
SELECT customer_id+3000 account_id, customer_id, 'USD' currency FROM {prefix}customer""")
table('card', f"""
SELECT account_id+10000 card_id, account_id,
format_string('%04d',pmod(account_id-6000+4829,10000)) suffix FROM {prefix}account""")
table('merchant', f"""
SELECT id+100 merchant_id,
CASE WHEN id<10 THEN array('Acme Electronics','Lakeview Market','Summit Outfitters',
'Union Rail','Juniper Cafe','Atlas Books','Hudson Hotel','Park Pharmacy','Bluebird Air','Northside Fuel')[id]
ELSE concat('Demo merchant ',id) END merchant_name,
array('Electronics','Grocery','Sporting goods','Transit','Cafe','Books','Hotel','Pharmacy','Airline','Fuel')[id%10] category
FROM range({merchants})""")
table('bronze_authorization', f"""
SELECT concat('AUTH-',104829+id) authorization_id, concat('TXN-',104829+id) purchase_ref,
16000+id%{accounts} card_id,
100+IF(id<10,id,cast(pow(pmod(xxhash64(id,{seed},1),1000000)/1000000.0,3)*{merchants} AS BIGINT)) merchant_id,
'USD' currency, 'Approved' decision,
CASE WHEN id<5 THEN array(84999,12980,24500,6300,1875)[id]
ELSE cast(round(500+70000*pow(pmod(xxhash64(id,{seed},2),1000000)/1000000.0,5)) AS BIGINT) END amount_cents,
timestampadd(SECOND,cast(pmod(xxhash64(id,{seed},3),86400) AS INT),timestamp '2026-12-10 06:00:00Z') event_at
FROM range({n})""")
table('bronze_clearing', f"""
SELECT replace(purchase_ref,'TXN','CLR') clearing_id,purchase_ref,account_id,card_id,merchant_id,
currency,amount_cents,date '2026-12-12' business_date,
if(purchase_ref='TXN-104829','P17','P18') batch_id,
if(purchase_ref='TXN-104833',timestamp '2026-12-12 18:00:00Z',timestamp '2026-12-12 13:30:00Z') cutoff
FROM {prefix}bronze_authorization JOIN {prefix}card USING(card_id)""")
table('bronze_posting', f"""
SELECT concat('POST-',purchase_ref,'-',seq) posting_id,account_id,purchase_ref,currency,batch_id,
amount_cents-if(purchase_ref='TXN-104830',500,0) amount_cents,
if(batch_id='P17',3,1) first_run
FROM {prefix}bronze_clearing
LATERAL VIEW explode(if(purchase_ref='TXN-104831',array(1,2),array(1))) t AS seq
WHERE purchase_ref NOT IN ('TXN-104832','TXN-104833')""")
table('runs', f"""
SELECT run_id,as_of,{seed} seed,{n} purchase_count FROM VALUES
(1,timestamp '2026-12-12 14:00:00Z'),(2,timestamp '2026-12-12 16:00:00Z'),
(3,timestamp '2026-12-12 17:30:00Z') AS r(run_id,as_of)""")
table('manifest', f"""
WITH totals AS (SELECT sum(amount_cents) cents FROM {prefix}bronze_clearing)
SELECT run_id,'P18' batch_id,{n-2} expected_rows,cents-84999-500+24500-6300-1875 expected_cents
FROM {prefix}runs CROSS JOIN totals
UNION ALL SELECT * FROM VALUES (1,'P17',NULL,NULL),(2,'P17',0,0),(3,'P17',1,84999)""")

# Read only the static sample document tuples, without executing JavaScript.
source = (Path(__file__).resolve().parents[1]/'prototype/policies.js').read_text()
policies = ast.literal_eval(source.split('const policies = ',1)[1].split('function policyPanel')[0].strip())
assert len(policies)==6
spark.createDataFrame(policies,'policy_id string,title string,body string').selectExpr(
    '*',"date '2026-12-01' effective_date","'demo-v1' version"
).write.format('delta').mode('ignore').saveAsTable(prefix+'policy')

table('silver_batch', f"""
WITH observed AS (
 SELECT run_id,batch_id,count(*) actual_rows,sum(amount_cents) actual_cents
 FROM {prefix}runs JOIN {prefix}bronze_posting ON first_run<=run_id
 GROUP BY run_id,batch_id)
SELECT m.*,coalesce(actual_rows,0) received_rows,coalesce(actual_cents,0) received_cents,
coalesce(expected_rows=coalesce(actual_rows,0) AND expected_cents=coalesce(actual_cents,0),false) verified
FROM {prefix}manifest m LEFT JOIN observed USING(run_id,batch_id)""")
table('silver_link', f"""
SELECT r.run_id,r.as_of,c.*,b.verified,p.posting_id,p.amount_cents posted_cents
FROM {prefix}runs r CROSS JOIN {prefix}bronze_clearing c
JOIN {prefix}silver_batch b ON b.run_id=r.run_id AND b.batch_id=c.batch_id
LEFT JOIN {prefix}bronze_posting p ON p.account_id=c.account_id AND p.purchase_ref=c.purchase_ref
 AND p.currency=c.currency AND p.batch_id=c.batch_id AND p.first_run<=r.run_id""")
table('gold_result', f"""
WITH linked AS (
 SELECT run_id,as_of,clearing_id,purchase_ref,amount_cents,verified,cutoff,
 count(posting_id) candidates,sort_array(collect_list(posting_id)) evidence,sum(posted_cents) posted_total
 FROM {prefix}silver_link GROUP BY ALL)
SELECT *,CASE WHEN NOT verified THEN 'DATA-204'
 WHEN candidates>1 THEN 'OPS-206'
 WHEN candidates=0 AND as_of<cutoff THEN 'OPS-201'
 WHEN candidates=0 THEN 'OPS-203'
 WHEN posted_total<>amount_cents THEN 'OPS-205'
 ELSE 'OPS-101' END policy_id FROM linked""")
sql(f"""CREATE VIEW IF NOT EXISTS {prefix}gold_transaction_360 AS
SELECT g.*,p.title,p.body,p.effective_date,p.version,a.authorization_id,a.event_at,
c.account_id,u.customer_id,u.display_alias,c.card_id,d.suffix,c.currency,c.batch_id,
m.merchant_id,m.merchant_name,m.category
FROM {prefix}gold_result g JOIN {prefix}policy p USING(policy_id)
JOIN {prefix}bronze_clearing c USING(clearing_id)
JOIN {prefix}bronze_authorization a ON a.purchase_ref=g.purchase_ref
JOIN {prefix}merchant m ON m.merchant_id=c.merchant_id
JOIN {prefix}card d ON d.card_id=c.card_id AND d.account_id=c.account_id
JOIN {prefix}account ac ON ac.account_id=c.account_id
JOIN {prefix}customer u ON u.customer_id=ac.customer_id""")

# Labels live only in the test query. The application does not read them.
checks = (Path(__file__).parent/'validate.sql').read_text().format(prefix=prefix,n=n)
sql(checks).show(truncate=False)
