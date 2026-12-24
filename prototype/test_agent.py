import json
import unittest
from agent import investigate, related
from test_copilot import ROW

X=dict(ROW,account_id=1,card_id=2,customer_id=3,merchant_id=4,
       purchase_ref='TXN-104831',event_at='2026-12-10T21:52:53Z',as_of='2026-12-12T14:00:00Z')
GROUP=dict(account=1,ref=X['purchase_ref'],batch='P18',cleared=12980,result='Amount mismatch',
           clearing=[dict(clearing_id='CLR-1')],posting=[dict(posting_id='POST-1',amount_cents=12480)])


class AgentTests(unittest.TestCase):
    def execute_agent(self,row=X,group=GROUP,vote='supported',plan='records',refs=None):
        calls=[]
        def call(path,body):
            calls.append(body)
            if len(calls)==1:
                text=json.dumps({'lookup':plan})
            else:
                text=json.dumps([dict(text='Review the difference.',sources=refs or ['policy','posting'])])
            return dict(choices=[dict(message=dict(content=text))])
        def judge(path,body):
            return dict(choices=[dict(message=dict(content=json.dumps(dict(label=vote))))])
        def engine():
            return dict(run=1,as_of=X['as_of'],groups=[group])
        def library():
            raise OSError()
        result=investigate(row,[row],call,judge,engine,library,'Explain',True)
        self.assertNotIn('SIM-07',str(calls))
        return result,calls

    def test_scope(self):
        history=[X,dict(X,purchase_ref='TXN-104917',customer_id=11),
                 dict(X,purchase_ref='TXN-104900',run_id=2),
                 dict(X,purchase_ref='TXN-104918',event_at='2026-12-11T00:00:00Z')]
        _,flags,links=related(history,X,True)
        self.assertEqual(len(links['device']),2)
        self.assertEqual(len(links['customer']),1)
        self.assertIn('Simulated device sharing',flags)
        self.assertNotIn('device',related(history,X,False)[2])

    def test_report(self):
        result,calls=self.execute_agent(plan='submit')
        self.assertEqual(len(calls),2)
        self.assertTrue(result['packet']['ready'])
        self.assertIn('Rule fallback',str(result['packet']['steps']))
        self.assertIsNone(result['packet']['revision'])

    def test_holds(self):
        for args in [dict(row=dict(X,verified=False)),dict(group=dict(GROUP,result='Pending')),
                     dict(group=dict(GROUP,cleared=5)),dict(group=dict(GROUP,result='Blocked'))]:
            r,calls=self.execute_agent(**args)
            self.assertFalse(calls)
            self.assertFalse(r['packet']['ready'])
        for args in [dict(vote='unsupported'),dict(vote='bad'),dict(refs=['posting']),dict(refs=['policy'])]:
            self.assertFalse(self.execute_agent(**args)[0]['packet']['ready'])
