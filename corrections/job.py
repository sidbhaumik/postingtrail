# Databricks notebook source
"""Ingest new files with Auto Loader, update affected decisions, then audit the result."""
from datetime import datetime, timezone
import json

import core
import deliveries

for name in ('mode', 'prefix', 'volume'):
    dbutils.widgets.text(name, '')
mode, prefix, volume = (dbutils.widgets.get(n) for n in ('mode', 'prefix', 'volume'))
landing, checkpoint = volume + '/incoming', volume + '/checkpoint'
spark.conf.set('spark.sql.session.timeZone', 'UTC')
core.setup(spark, prefix)

# COMMAND ----------
if mode == 'demo':
    # The demo replays fixed dates, so it needs a dataset name that has never been used.
    if spark.table(prefix + 'runs').count():
        raise ValueError('The demo already ran here. Choose a new dataset name.')
    runs = [(at, name, records) for at, name, records in deliveries.story()]
elif mode == 'process':
    dbutils.fs.mkdirs(landing)
    runs = [(None, None, None)]
else:
    raise ValueError('Expected demo or process')
for at, name, records in runs:
    if name:
        deliveries.write(landing, name, records)
    core.ingest(spark, prefix, landing, checkpoint, autoloader=True)
    stats = core.process(spark, prefix, at or datetime.now(timezone.utc))
    print(name or 'process', stats)

# COMMAND ----------
print('Audit passed:', core.audit(spark, prefix))
dbutils.notebook.exit(json.dumps(stats))
