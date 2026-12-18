import unittest
from unittest.mock import patch
from copilot import validate, investigate, sources

ROW = dict(posts=[12480],candidates=1,evidence=['POST-1'],amount_cents=12980,
           verified=True,purchase_ref='TXN-1',clearing_id='CLR-1',currency='USD',
           merchant_name='Test',authorization_id='AUTH-1',event_at='yesterday',
           run_id=1,as_of='today',batch_id='P18',received_rows=1,cutoff='today',
           policy_id='OPS-205',title='Mismatch',version='v1',effective_date='today',
           body='Review the difference.',customer_id='private')


class Tests(unittest.TestCase):
    def test_numeric_checks(self):
        facts=sources(ROW)
        self.assertNotIn('private',str(facts))
        self.assertIn('$5.00',facts['posting'])
        validate('[{"text":"Difference $5.00","sources":["posting"]}]',facts)
        for invalid in ('[]','["policy"]','["posting"]'):
            with self.assertRaises(ValueError):
                validate('[{"text":"Difference $500.00","sources":'+invalid+'}]',facts)

    @patch('copilot.invoke')
    def test_safe_responses(self,call):
        for raw,state in [('[]','insufficient'),('bad','fallback'),
                          ('[{"text":"Claim","sources":["invented"]}]','fallback')]:
            call.return_value=raw
            result=investigate('test','Explain',ROW)
            self.assertEqual(state,result['state'])
            self.assertFalse(result['claims'])

    def test_retry_telemetry(self):
        from copilot import TRACE
        stats=dict(calls=0,rejected=0)
        token=TRACE.set(stats)
        try:
            outputs=iter(['[{"text":"$999.00","sources":["posting"]}]','[{"text":"$5.00","sources":["posting"]}]'])
            def model(path,body):
                return {'choices':[{'message':{'content':next(outputs)}}]}
            answer=investigate(model,'Explain',ROW)
            self.assertEqual(answer['state'],'generated')
            self.assertEqual((stats['calls'],stats['rejected']),(2,1))
            self.assertEqual(len(stats['prompt']),12)
        finally:
            TRACE.reset(token)
