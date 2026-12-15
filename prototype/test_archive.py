import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from archive import Archive, filters, source, DEFAULT


class ArchiveTests(unittest.TestCase):
    def test_bound_filters(self):
        where,params=filters(dict(q="a' OR true",state='missing',start='2026-12-01'))
        self.assertNotIn('MISSING',where.upper())
        self.assertNotIn('OR TRUE',where.upper())
        self.assertEqual(params['q'],"A' OR TRUE")
        with self.assertRaises(ValueError):
            filters(dict(start='2026-12-02',end='2026-12-01'))
        self.assertIn("'split'",source(dict(DEFAULT,split=False)))
        self.assertNotIn('rule_review',source(DEFAULT))

    def test_page_limits(self):
        a=Archive(None,None,None)
        a.query=Mock(return_value=[])
        a.action(dict(op='list',page=2,state='exceptions'),'reader')
        statement=a.query.call_args.args[0]
        self.assertIn('LIMIT 25 OFFSET 50',statement)
        self.assertIn('NOT decision IN',statement)
        for bad in [-1,True,'1',5001]:
            with self.assertRaises(ValueError):
                a.action(dict(op='list',page=bad),'reader')

    @patch('archive.explain')
    def test_evidence_from_warehouse(self,explain):
        a=Archive(SimpleNamespace(profile='test'),None,Mock())
        a.rows=Mock(return_value=[dict(purchase_ref='TXN-1',business_date='2026-09-14',
            outcome='missing',decision='missing',cleared=1200,posted=0,evidence=[])])
        a.workspace.library.return_value.search.return_value=[]
        a.action(dict(op='ask',ref='TXN-1',question='Explain',posted=200),'reader')
        a.workspace.library.return_value.search.assert_called_once_with('Explain','2026-09-14')
        self.assertIn('posted $0.00',explain.call_args.args[2]['posting'])
