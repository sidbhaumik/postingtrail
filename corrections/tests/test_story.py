"""The full path through files and streaming ingestion, one delivery at a time."""
import unittest

import local_spark
import core
import deliveries

P = 'story_'


class Story(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark, cls.home = local_spark.session()
        core.setup(cls.spark, P)
        cls.stats, cls.times = [], []
        for at, name, records in deliveries.story():
            deliveries.write(cls.home + '/landing', name, records)
            core.ingest(cls.spark, P, cls.home + '/landing', cls.home + '/checkpoint')
            cls.stats.append(core.process(cls.spark, P, at))
            cls.times.append(at)

    @classmethod
    def tearDownClass(cls):
        local_spark.close(cls.spark, cls.home)

    def history(self, ref):
        return [r.outcome for r in self.spark.sql(
            f"SELECT outcome FROM {P}results WHERE purchase_ref='{ref}' ORDER BY known_from").collect()]

    def test_late_posting_replaces_missing_and_keeps_history(self):
        self.assertEqual(self.history('TXN-104829'), ['Blocked', 'Missing posting', 'Exact'])

    def test_corrections_resolve_exceptions(self):
        self.assertEqual(self.history('TXN-104830'), ['Amount mismatch', 'Exact'])
        self.assertEqual(self.history('TXN-104831'), ['Possible duplicate', 'Exact'])

    def test_pending_expires_without_new_data(self):
        self.assertEqual(self.history('TXN-104833'), ['Pending', 'Missing posting'])

    def test_only_affected_purchases_are_recalculated(self):
        self.assertEqual([s['recalculated'] for s in self.stats], [24, 1, 1, 2, 2])
        self.assertEqual([s['changed'] for s in self.stats], [24, 1, 1, 1, 2])

    def test_repeated_file_changes_nothing(self):
        self.assertEqual((self.stats[3]['new_events'], self.stats[3]['repeated_events']), (0, 1))

    def test_past_decisions_can_be_reproduced(self):
        seen = [core.believed_at(self.spark, P, at).where("purchase_ref='TXN-104829'").first().outcome
                for at in self.times]
        self.assertEqual(seen, ['Blocked', 'Missing posting', 'Exact', 'Exact', 'Exact'])

    def test_audit(self):
        core.audit(self.spark, P)


if __name__ == '__main__':
    unittest.main()
