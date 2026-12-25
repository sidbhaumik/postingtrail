"""The SQL rules must agree with the original Python engine on random purchases."""
from collections import Counter
from datetime import datetime, timezone
import json
import random
import unittest

import local_spark
import core
from engine import DEFAULTS, classify

NOW = datetime(2026, 12, 12, 15, tzinfo=timezone.utc)
ENTRY = 'ARRAY<STRUCT<id:STRING,cents:BIGINT,reversal_of:STRING>>'


def purchase(rng):
    amount = rng.choice([900, 1000, 24500])
    third = amount // 3
    c = rng.choice([[amount], [amount], [amount], [], [third, amount - third], [100] * 5])
    p = rng.choice([[amount], [], [amount, amount], [third, amount - third], [third, third],
                    [amount - 5], [amount, 7], [100] * 5, [amount, -amount, amount],
                    [amount, -amount], [amount, -amount, amount, -amount], [amount, -amount, amount - 5]])
    if not c and not p:
        p = [amount]
    posting = [dict(id=f'P{i}', cents=x, reversal_of=None) for i, x in enumerate(p)]
    for r in posting:
        if r['cents'] < 0:
            r['reversal_of'] = rng.choice(['P0', 'P0', 'P0', 'P2', 'P9', None])
    clearing = [dict(id=f'C{i}', cents=x, reversal_of=None) for i, x in enumerate(c)]
    return dict(c=clearing, p=posting, verified=rng.random() > .1,
                cutoff=rng.choice(['2026-12-12T13:30:00Z', '2026-12-12T15:00:00Z', '2026-12-12T18:00:00Z']))


class Rules(unittest.TestCase):
    def test_sql_matches_python_engine(self):
        spark, home = local_spark.session()
        try:
            rng = random.Random(42)
            cases = [purchase(rng) for _ in range(3000)]
            rows = spark.createDataFrame([(i, json.dumps(x)) for i, x in enumerate(cases)], 'n INT, j STRING')
            rows.createOrReplaceTempView('cases')
            got = dict(spark.sql(f"""WITH x AS (SELECT n, from_json(j,
                  'c {ENTRY}, p {ENTRY}, verified BOOLEAN, cutoff TIMESTAMP') j FROM cases),
                g AS (SELECT n, j.c, j.p, j.verified, false conflict, IF(size(j.c)>0,j.cutoff,NULL) last_cutoff,
                  aggregate(j.c, 0L, (a,r) -> a+r.cents) cleared,
                  aggregate(j.p, 0L, (a,r) -> a+r.cents) posted FROM x)
                SELECT n, {core.outcome_sql(core.literal(NOW))} FROM g""").collect())
        finally:
            local_spark.close(spark, home)
        seen = Counter()
        for i, x in enumerate(cases):
            c = [dict(amount_cents=r['cents'], cutoff=x['cutoff']) for r in x['c']]
            p = [dict(amount_cents=r['cents'], posting_id=r['id'], reversal_of=r['reversal_of']) for r in x['p']]
            want = classify(c, p, x['verified'], NOW, DEFAULTS)
            self.assertEqual(got[i], want, x)
            seen[want] += 1
        self.assertEqual(len(seen), 15, seen)  # Every outcome is exercised, or the check proves little.


if __name__ == '__main__':
    unittest.main()
