import unittest
from hosted.preflight import check, verify_snapshot, verify_executive
from unittest.mock import patch


class DemoChecks(unittest.TestCase):
    def test_distinct_postings_and_delivery_controls(self):
        rows=[]
        for run,(policy,expected) in enumerate([('DATA-204',None),('OPS-203',0),('OPS-101',1)],1):
            rows.extend(dict(run_id=run,purchase_ref=f'TXN-{n}') for n in range(118))
            rows.append(dict(run_id=run,purchase_ref='TXN-104829',policy_id=policy,
                             verified=run>1,expected_rows=expected,received_rows=expected or 0))
            rows.append(dict(run_id=run,purchase_ref='TXN-104831',amount_cents=24500,
                             posts=[24500,24500],policy_id='OPS-206',verified=True,evidence=['p1','p2']))
        verify_snapshot(rows)
        rows[-1]['evidence']=['p1','p1']
        with self.assertRaisesRegex(ValueError,'distinct posting'):
            verify_snapshot(rows)
        rows[-1]['evidence']=['p1','p2']
        rows[-2]['received_rows']=0
        with self.assertRaisesRegex(ValueError,'Delivery scenario'):
            verify_snapshot(rows)

    def test_executive_drill_down(self):
        item=dict(ref='TXN-104831',review=True,cents=24500)
        report=dict(run=3,revision='demo',items=[item])
        verify_executive(report,'demo')
        for change in [dict(run=1),dict(revision='old'),dict(items=[]),
                       dict(items=[item,item]),dict(items=[dict(item,review=False)]),
                       dict(items=[dict(item,cents=49000)])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_executive({**report,**change},'demo')

    def test_duplicate_replay_blocked(self):
        rows=[dict(run_id=r,purchase_ref=f'TXN-{n}') for r in range(1,4) for n in range(120)]
        rows[0]=rows[1]
        with self.assertRaises(ValueError):
            verify_snapshot(rows)

    @patch('builtins.print')
    def test_checker_rehearsal_requires_independent_approval(self,_):
        events=[dict(actor=a,action=s) for a,s in [('a','Submit'),('b','Return'),('a','Submit'),('b','Approve')]]
        run=1
        def request(path,body=None):
            if path=='whoami':
                return dict(operations='checker')
            if path=='quality':
                return dict(role='checker',bank=list(range(108)))
            self.assertEqual((path,body['op']),('cases','list'))
            return dict(cases=[dict(ref='TXN-104831',run=run,status='Closed',events=events)])
        check(request,'checker')
        run=3
        with self.assertRaises(ValueError):
            check(request,'checker')
        run=1
        events[-1]['actor']='a'
        with self.assertRaises(ValueError):
            check(request,'checker')
        with self.assertRaises(ValueError):
            check(request,'analyst')
