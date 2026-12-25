import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from timeline import timeline, QUERY

ARGS=SimpleNamespace(profile='p',warehouse='w')


def version(start,end,**extra):
    return [json.dumps(dict(dict(batch_id='P17',account_id='6000',outcome='Exact',known_from=start,known_to=end),**extra))]


class Timeline(unittest.TestCase):
    def test_reference_is_bound_and_history_returned_in_order(self):
        with patch('timeline.sql',return_value=[version(1,2),version(2,None)]) as query:
            data=timeline(ARGS,dict(ref='TXN-104829'))
        query.assert_called_once_with('p','w',QUERY,ref='TXN-104829')
        self.assertEqual([v['known_from'] for v in data['versions']],[1,2])

    def test_rejects_anything_but_a_transaction_reference(self):
        with patch('timeline.sql') as query:
            for ref in ("TXN-1' OR 1=1",'',None,5,'S90:TXN-1','TXN-1\n'):
                with self.assertRaises(ValueError):
                    timeline(ARGS,dict(ref=ref))
        query.assert_not_called()

    def test_missing_tables_are_not_an_outage(self):
        with patch('timeline.sql',side_effect=RuntimeError('[TABLE_OR_VIEW_NOT_FOUND] x')):
            self.assertFalse(timeline(ARGS,dict(ref='TXN-1'))['ready'])
        with patch('timeline.sql',side_effect=RuntimeError('PERMISSION_DENIED')),self.assertRaises(RuntimeError):
            timeline(ARGS,dict(ref='TXN-1'))

    def test_incomplete_or_mixed_history_is_refused(self):
        for rows in ([version(1,2),version(3,None)],[version(1,None),version(2,None)],
                     [version(1,2),version(2,None,account_id='6001')]):
            with patch('timeline.sql',return_value=rows),self.assertRaises(RuntimeError):
                timeline(ARGS,dict(ref='TXN-1'))


if __name__=='__main__':
    unittest.main()
