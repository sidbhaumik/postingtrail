import unittest
from hosted.preflight import check, verify_snapshot
from unittest.mock import patch


class DemoChecks(unittest.TestCase):
    def test_duplicate_replay_blocked(self):
        rows=[dict(run_id=r,purchase_ref=f'TXN-{n}') for r in range(1,4) for n in range(120)]
        rows[0]=rows[1]
        with self.assertRaises(ValueError):
            verify_snapshot(rows)

    @patch('builtins.print')
    def test_checker_rehearsal_requires_independent_approval(self,_):
        events=[dict(actor=a,action=s) for a,s in [('a','Submit'),('b','Return'),('a','Submit'),('b','Approve')]]
        def request(path,body=None):
            if path=='whoami':
                return dict(operations='checker')
            if path=='quality':
                return dict(role='checker',bank=list(range(108)))
            self.assertEqual((path,body['op']),('cases','list'))
            return dict(cases=[dict(ref='TXN-104831',run=1,status='Closed',events=events)])
        check(request,'checker')
        events[-1]['actor']='a'
        with self.assertRaises(ValueError):
            check(request,'checker')
        with self.assertRaises(ValueError):
            check(request,'analyst')
