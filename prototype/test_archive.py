import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from archive import Archive, filters, FILTERED


class ArchiveTests(unittest.TestCase):
    def test_bound_filters(self):
        where=FILTERED
        params=filters(dict(q="a' OR true",state='missing',start='2026-12-01'))
        self.assertNotIn('MISSING',where.upper())
        self.assertNotIn('OR TRUE',where.upper())
        self.assertEqual(params['q'],"A' OR TRUE")
        with self.assertRaises(ValueError):
            filters(dict(start='2026-12-02',end='2026-12-01'))
    def test_page_limits(self):
        a=Archive(None,None,None)
        a.query=Mock(return_value=[])
        a.action(dict(op='list',page=2,state='exceptions'),'reader')
        statement=a.query.call_args.args[0]
        self.assertIn('LIMIT 25 OFFSET CAST(:skip AS INT)',statement)
        self.assertEqual(a.query.call_args.kwargs['skip'],'50')
        self.assertIn('decision NOT IN',statement)
        for bad in [-1,True,'1',5001]:
            with self.assertRaises(ValueError):
                a.action(dict(op='list',page=bad),'reader')

    @patch('archive.explain')
    def test_evidence_from_warehouse(self,explain):
        a=Archive(SimpleNamespace(profile='test'),None,Mock())
        a.rows=Mock(return_value=[dict(purchase_ref='TXN-1',business_date='2026-09-14',
            outcome='missing',decision='missing',cleared=1200,posted=0,evidence=[])])
        a.workspace.library.return_value.search.return_value=[]
        result=a.action(dict(op='ask',ref='TXN-1',question='Explain',posted=200),'reader')
        a.workspace.library.return_value.search.assert_called_once_with('Explain','2026-09-14')
        explain.assert_not_called()
        answer=result['answer']
        self.assertIn('No linked posting',answer['claims'][0]['text'])
        self.assertIn('$12.00',answer['evidence']['clearing'])
        self.assertIn('cutoff status are unknown',answer['evidence']['control'])
        self.assertNotIn('$0.00',str(answer))

    def test_orphan_has_no_clearing(self):
        from archive import incomplete_evidence
        row=dict(purchase_ref='ORPHAN-7',business_date='2026-12-12',outcome='unlinked',
                 decision='unlinked',posted=850,cleared=0,evidence=[dict(side='P',amount=850)])
        answer=incomplete_evidence(row,1,[])
        self.assertIn('No linked clearing',answer['claims'][0]['text'])
        self.assertIn('$8.50',answer['evidence']['posting'])
        self.assertNotIn('$0.00',str(answer))
