"""Late, repeated and shuffled deliveries must reach the answer an independent engine gives."""
from datetime import datetime, timedelta, timezone
import json
import random
import unittest

import local_spark
import core
from deliveries import event, manifest
from oracle import expected

P = 'order_'
START = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)


def feed(rng):
    """Final records plus the earlier revisions they replaced."""
    records, final = [], []
    for n in range(60):
        batch, ref, amount = f'B{n % 5}', f'TXN-{200 + n}', 1000 + 7 * n
        later = '2026-12-20T00:00:00Z' if n % 11 == 0 else '2026-12-12T13:30:00Z'
        third = amount // 3
        parts = rng.choice([[amount]] * 4 + [[], [amount, amount], [third, amount - third], [amount - 5]])
        rows = [event('C', ref, amount, batch=batch, cutoff=later)]
        rows += [event('P', ref, x, part=i + 1, batch=batch) for i, x in enumerate(parts)]
        for row in rows:
            change = rng.choice(['none', 'none', 'none', 'amount', 'purchase', 'batch', 'void'])
            old = dict(row)
            if change == 'amount':
                old['cents'] += 11
            elif change == 'purchase':
                old['purchase_ref'] = f'TXN-{200 + (n + 5) % 60}'
            elif change == 'batch':
                old['batch_id'] = f'B{(n + 1) % 5}'
            if change != 'none':
                records.append(old)
                row = dict(row, revision=2, voided=change == 'void')
            records.append(row)
            if not row.get('voided'):
                final.append(row)
    for b in range(5):
        for side in 'CP':
            cents = [r['cents'] for r in final if r['batch_id'] == f'B{b}' and r['side'] == side]
            records.append(manifest(side, f'B{b}', len(cents) + 1, sum(cents)))
            records.append(manifest(side, f'B{b}', len(cents) + (b == 4), sum(cents), 2))
    # B3 receives two different payloads for the same revision.
    clash = next(r for r in final if r['batch_id'] == 'B3' and r['side'] == 'P')
    records.append(dict(clash, cents=clash['cents'] + 1))
    return records


class Order(unittest.TestCase):
    # Two methods so they can run as separate processes.
    def test_shuffle_one(self):
        self.shuffled(1)

    def test_shuffle_two(self):
        self.shuffled(2)

    def shuffled(self, seed):
        records = feed(random.Random(7))
        want = expected(records, START + timedelta(hours=3))
        self.assertGreaterEqual(len({v[0] for v in want.values()}), 7, want)
        rng = random.Random(seed)
        lines = [json.dumps(r) for r in records]
        lines += rng.sample(lines, 25) + [
            '{"kind":"event","side"', json.dumps(dict(records[0], currency='EUR', event_id='X')),
            json.dumps(dict(records[0], cents=0, event_id='Y'))]
        rng.shuffle(lines)
        spark, home = local_spark.session()
        try:
            core.setup(spark, P)
            for i in range(3):
                rows = [(str(i), line) for line in lines[i::3]]
                spark.createDataFrame(rows, 'file STRING, line STRING').selectExpr(
                    '*', 'current_timestamp() ingested_at').write.format('delta').mode('append').saveAsTable(P + 'bronze')
                core.process(spark, P, START + timedelta(hours=i + 1))
            got = {(r.batch_id, r.account_id, r.purchase_ref): (r.outcome, r.cleared, r.posted)
                   for r in spark.sql(f'SELECT * FROM {P}results WHERE known_to IS NULL').collect()}
            self.assertEqual(got, want)
            self.assertEqual({r.reason for r in spark.table(P + 'quarantine').collect()},
                             {'unreadable', 'currency', 'invalid_amount'})
            core.audit(spark, P)
        finally:
            local_spark.close(spark, home)


if __name__ == '__main__':
    unittest.main()
