import json
import unittest
from scale_metrics import summarize


class ScaleMetricsTests(unittest.TestCase):
    def test_overlapping_phases_not_added(self):
        rows=[('days',json.dumps(dict(business_date=day,groups_n=1201,matched=1196)))
              for day in ('2026-09-15','2026-09-14')]
        rows.extend(('runs',json.dumps(dict(recorded_at=day,events=2406))) for day in ('a','b','c'))
        rows.append(('rejected',json.dumps(dict(records=2))))
        data=summarize(rows)
        self.assertEqual(data['days'][0]['business_date'],'2026-09-14')
        self.assertEqual(data['runs'][0]['recorded_at'],'c')
        self.assertEqual((data['groups'],data['matched'],data['rejected_count']),(2402,2392,2))

    def test_empty(self):
        with self.assertRaises(ValueError):
            summarize([])


class ScaleContract(unittest.TestCase):
    def test_partial_duplicate_boundary(self):
        from engine import classify, rules
        from datetime import datetime, timezone
        now=datetime.now(timezone.utc)
        for amount in (1014,1015,1016):
            part=amount//3
            c=[{'amount_cents':amount}]
            p=[{'amount_cents':part},{'amount_cents':amount-2*part}]
            expected='Possible duplicate' if amount%3==0 else 'Partial'
            self.assertEqual(classify(c,p,True,now,rules({})),expected)
