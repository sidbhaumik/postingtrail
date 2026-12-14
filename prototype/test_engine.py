import unittest
from engine import examples, reconcile, rules


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.data = examples()

    def groups(self, **settings):
        return {g['ref']:g for g in reconcile(self.data,1,settings)['groups']}

    def test_conservation_and_identity(self):
        report = reconcile(self.data,1,{})
        for side,count,cents in [('clearing',6,51500),('posting',11,68500)]:
            totals = report['totals'][side]
            self.assertEqual((count,cents),(totals['count'],totals['cents']))
            self.assertEqual(totals['matched_cents'],32500)
            self.assertEqual(totals['unresolved_cents'],cents-32500)
            self.assertEqual(count,totals['unresolved']+totals['matched'])
            self.assertCountEqual([r[side+'_id'] for g in report['groups'] for r in g[side]],
                                  [r[side+'_id'] for r in self.data[side]])
        self.assertEqual(report['groups'][0]['result'],'Unlinked posting')
        self.assertEqual(self.groups()['DUPLICATE']['result'],'Possible duplicate')
        self.assertEqual(self.groups()['PARTIAL']['delta'],4000)

    def test_configuration(self):
        groups = self.groups(split=False,combined=False,reversals=False)
        self.assertFalse(any(g['matched'] for g in groups.values()))
        self.assertEqual(self.groups(max_parts=2)['REPOST']['result'],'Group limit')
        for config in ({'split':1},{'sla_minutes':False},{'extra':True},{'max_parts':21}):
            with self.assertRaises(ValueError):
                rules(config)

    def test_missing_and_bad_controls(self):
        for key in ('expected_rows','expected_cents'):
            with self.subTest(key=key):
                self.data=examples()
                self.data['manifest'][0][key]+=1
                self.assertTrue(all(g['result']=='Blocked' for g in self.groups().values()))
        self.data['manifest']=[]
        self.assertTrue(all(g['priority']==1 for g in self.groups().values()))

    def test_no_cross_account_or_future_match(self):
        self.data['posting'][0]['account_id']=111
        report=reconcile(self.data,1,{})
        self.assertEqual(len([g for g in report['groups'] if g['ref']=='SPLIT']),2)
        self.assertFalse(any(g['matched'] for g in report['groups'] if g['ref']=='SPLIT'))
        self.data['posting'][0]['first_run']=2
        self.assertEqual(reconcile(self.data,1,{})['totals']['posting']['count'],10)

    def test_source_integrity(self):
        for field,value in [('posting_id','P-SPLIT-1'),('amount_cents',35.0),('currency','EUR'),('purchase_ref','')]:
            self.data=examples()
            self.data['posting'][0][field]=value
            with self.assertRaises(ValueError):
                self.groups()
        self.data=examples()
        self.data['clearing'][0]['amount_cents']+=1
        self.assertTrue(all(g['result']=='Blocked' for g in self.groups().values()))

    def test_reversal_must_cancel_specific_entry(self):
        self.assertEqual(self.groups()['REPOST']['result'],'Reposted')
        self.data['posting'][-2]['reversal_of']='wrong'
        self.assertEqual(self.groups()['REPOST']['result'],'Reversal review')

    def test_sla_and_grace_boundaries(self):
        self.data['posting'][0]['purchase_ref']='OTHER'
        self.data['posting'][1]['purchase_ref']='OTHER'
        self.assertEqual(self.groups(grace_minutes=91)['SPLIT']['priority'],3)
        self.assertEqual(self.groups(grace_minutes=90)['SPLIT']['result'],'Missing posting')
        self.assertEqual(self.groups(sla_minutes=91)['SPLIT']['priority'],2)
        self.assertEqual(self.groups(sla_minutes=90)['SPLIT']['priority'],1)
        self.assertEqual(self.groups(urgent_cents=10000)['SPLIT']['priority'],1)

    def test_order_independent_replay(self):
        expected=self.groups()
        self.data['posting'].reverse()
        actual=self.groups()
        for ref in expected:
            self.assertEqual(expected[ref]['result'],actual[ref]['result'])
