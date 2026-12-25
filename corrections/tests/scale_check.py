"""Time a full load of 108,000 purchases, then one late posting. Not part of the test suite."""
from datetime import datetime, timedelta, timezone
import json
import time

import local_spark
import core
from deliveries import manifest

P, START = 'scale_', datetime(2026, 12, 13, tzinfo=timezone.utc)
spark, home = local_spark.session()
try:
    core.setup(spark, P)
    # 90 batches of 1,200 purchases. The first posting in each batch has not arrived.
    spark.sql(f"""INSERT INTO {P}bronze SELECT concat('day-', id DIV 1200), to_json(named_struct(
        'kind','event','side',side,'event_id',concat(side,id),'revision',1,'batch_id',concat('D',id DIV 1200),
        'account_id',string(id%6000),'purchase_ref',concat('TXN-',id),'currency','USD','cents',1000+id%997,
        'cutoff','2026-12-12T13:30:00Z')), current_timestamp()
        FROM range(108000) LATERAL VIEW explode(array('C','P')) s AS side WHERE side='C' OR id%1200<>0""")
    spark.sql(f"""INSERT INTO {P}bronze SELECT 'manifests', to_json(named_struct('kind','manifest','side',side,
        'batch_id',concat('D',id DIV 1200),'revision',1,'expected_rows',count(*),'expected_cents',sum(1000+id%997))),
        current_timestamp() FROM range(108000) LATERAL VIEW explode(array('C','P')) s AS side
        WHERE side='C' OR id%1200<>0 GROUP BY side, id DIV 1200""")
    began = time.monotonic()
    print('full load', core.process(spark, P, START), f'{time.monotonic() - began:.1f}s', flush=True)
    old = json.loads(spark.sql(f"SELECT line FROM {P}bronze WHERE file='manifests' AND line LIKE '%\"P\"%\"D0\"%'").first()[0])
    late = dict(kind='event', side='P', event_id='P0', revision=1, batch_id='D0', account_id='0',
                purchase_ref='TXN-0', currency='USD', cents=1000)
    rows = [late, manifest('P', 'D0', old['expected_rows'] + 1, old['expected_cents'] + 1000, 2)]
    spark.createDataFrame([('late', json.dumps(r)) for r in rows], 'file STRING, line STRING').selectExpr(
        '*', 'current_timestamp() ingested_at').write.format('delta').mode('append').saveAsTable(P + 'bronze')
    began = time.monotonic()
    print('late posting', core.process(spark, P, START + timedelta(hours=1)), f'{time.monotonic() - began:.1f}s')
    core.audit(spark, P)
    print('audit passed')
finally:
    local_spark.close(spark, home)
