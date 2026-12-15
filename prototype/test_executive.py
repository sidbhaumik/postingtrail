from datetime import datetime,timezone
from unittest import TestCase
from unittest.mock import patch
from executive import report, briefing, facts_for


class ExecutiveTests(TestCase):
    def setUp(self):
        self.source=dict(timestamp=1,rows=[])
        self.now=datetime(2026,12,14,12,tzinfo=timezone.utc)
        for n in (1,2,3):
            for i,code in enumerate([['DATA-204','OPS-203','OPS-101'][n-1],'OPS-206','OPS-201']):
                self.source['rows'].append(dict(run_id=n,policy_id=code,verified=code!='DATA-204',
                    purchase_ref=f'TXN-{i}',merchant_name='Demo',merchant_id=100,
                    amount_cents=100*(i+1),local_time=str(n),local_day='Demo day',
                    as_of='2026-12-12T15:00:00Z',cutoff='2026-12-12T14:00:00Z'))
        case=dict(ref='TXN-1',status='Open',owner='maya',run=1,escalated=False,
                  created='2026-12-14T10:00:00Z',due='2026-12-14T12:00:00Z',
                  events=[dict(actor='maya',action='Submit',note='Private note')])
        self.desk=dict(cases=[case],workload={'maya':1})

    def test_intraday(self):
        data=report(self.source,None,1)
        self.assertEqual([s['value'] for s in data['trend']],[200,300,200])
        self.assertEqual(data['trend'][0]['outstanding'],600)
        self.assertEqual(data['merchants'][0]['value'],200)
        self.assertIsNone(data['operations'])
        self.assertNotIn('Run 2',facts_for(data)['trend'])
        self.source['rows'].append(self.source['rows'][0])
        with self.assertRaises(ValueError):
            report(self.source,None,1)

    def test_sla_and_privacy(self):
        data=report(self.source,self.desk,3,self.now)
        o=data['operations']
        self.assertEqual((o['overdue'],o['team'][0]['submissions'],o['cases'][0]['age']),(1,1,120))
        self.assertNotIn('Private note',str(data))
        self.assertNotIn('maya',str(facts_for(data)))
        self.desk['cases'][0].update(status='Closed',closed='2026-12-14T12:00:00Z')
        o=report(self.source,self.desk,3,self.now)['operations']
        self.assertEqual((o['overdue'],o['closed'],o['on_time']),(0,1,1))

    @patch('executive.invoke')
    def test_brief_validation(self,call):
        data=report(self.source,self.desk,3,self.now)
        call.return_value='[{"text":"Reviewed items","sources":["exposure"]},{"text":"Queue","sources":["desk"]}]'
        self.assertFalse(briefing('test',data)['claims'])
        call.return_value='[{"text":"Review value $2.00","sources":["exposure"]},{"text":"1 overdue","sources":["desk"]}]'
        self.assertEqual(len(briefing('test',data)['claims']),2)
