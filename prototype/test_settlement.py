import unittest
from settlement import calculate, fixtures, scenarios, duplicates


def replay():
    groups=[]
    for batch,ref,n in [('P17','104829',84999),('P18','104830',12980),('P18','104831',24500),
                        ('P18','104832',6300)]+[('P18',str(i),10000) for i in range(115)]+[('P18','last',272850)]:
        groups.append(dict(batch=batch,matched=True,result='Exact',delta=0,age=0,
            clearing=[dict(clearing_id='CLR-'+ref,amount_cents=n,currency='USD')]))
    return dict(groups=groups,as_of='2026-12-12T17:30:00Z',clear_ok=True,
                batches={b:dict(verified=True) for b in ('P17','P18')})


class SettlementTests(unittest.TestCase):
    def test_balance_and_exceptions(self):
        report=scenarios(replay())
        self.assertEqual([r['issues'] for r in report['standard']],[[],[]])
        row=report['stress'][1]
        self.assertEqual((row['net'],row['principal'],row['minutes']),(1442578,1462130,150))
        self.assertEqual((row['cash_gap'],row['ledger_gap'],row['imbalance']),(500,-200,200))
        self.assertIn('Network fee',row['issues'])
        self.assertEqual(row['repeated'],[dict(ref='NET-104831',cents=24500)])
        self.assertFalse(duplicates([('a',300),('b',300)]))

    def test_missing_and_offsetting(self):
        d=replay()
        d['batches']['P17']['verified']=False
        s,j,e=fixtures(False)
        del j['P17']
        s['P18']=(119,1466630,22099,2480,1447011)
        a,b=calculate(d,s,j,e,{})
        self.assertIn('Source blocked',a['issues'])
        self.assertIsNone(a['ledger_gap'])
        self.assertEqual(b['cash_gap'],0)
        self.assertEqual(b['issues'],['Interchange','Network fee'])

    def test_credit_guardrails(self):
        s,j,e=fixtures(True)
        for extra in [e[0],('a','P18','CLR-104830','Refund',-12000),
                      ('a','P17','CLR-104830','Refund',-1),('a','P18','CLR-104830','Refund',5)]:
            with self.assertRaises(ValueError):
                calculate(replay(),s,j,e+[extra],{})

    def test_exposure_preserves_offsetting_breaks(self):
        d=replay()
        for g,state,delta in zip(d['groups'][1:5],['Partial','Excess posted','Pending','Blocked'],[200,-200,600,700]):
            g.update(matched=False,result=state,delta=delta,age=45)
        b=scenarios(d)['standard'][1]
        self.assertEqual((b['open'],b['exposure'],b['oldest']),(4,400,45))
