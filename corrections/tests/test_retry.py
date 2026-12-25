"""Stop a run at different points. The next run must finish the work without losing or repeating a change."""
from datetime import timedelta
import json
import unittest

import local_spark
import core
import deliveries

P = 'retry_'
STOPS = ['manifests', 'results', 'control', 'files']  # The table about to be written when the run dies.


class Dies:
    def __init__(self, spark, table):
        self.spark, self.table = spark, table

    def sql(self, query):
        if query.startswith(f'MERGE INTO {P}{self.table} '):
            raise InterruptedError(self.table)
        return self.spark.sql(query)


class Retry(unittest.TestCase):
    def test_interrupted_runs_recover(self):
        spark, home = local_spark.session()
        try:
            core.setup(spark, P)
            for (at, name, records), stop in zip(deliveries.story(), STOPS):
                spark.createDataFrame([(name, json.dumps(r)) for r in records], 'file STRING, line STRING').selectExpr(
                    '*', 'current_timestamp() ingested_at').write.format('delta').mode('append').saveAsTable(P + 'bronze')
                with self.assertRaises(InterruptedError):
                    core.process(Dies(spark, stop), P, at)
                core.process(spark, P, at + timedelta(minutes=1))
            history = {}
            for r in spark.sql(f'SELECT purchase_ref, outcome FROM {P}results ORDER BY known_from').collect():
                history.setdefault(r.purchase_ref, []).append(r.outcome)
            self.assertEqual(history['TXN-104829'], ['Blocked', 'Missing posting', 'Exact'])
            self.assertEqual(history['TXN-104833'], ['Pending', 'Missing posting'])
            self.assertEqual(sum(map(len, history.values())), 24 + 3)
            core.audit(spark, P)
        finally:
            local_spark.close(spark, home)


if __name__ == '__main__':
    unittest.main()
