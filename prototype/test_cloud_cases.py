import json
import os
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from hosted.lakebase_store import Activity
from hosted.cloud_cases import CloudDesk
from operations import connect
from prototype.operations import Conflict
from test_operations import replay

A='analyst@example.test'
B='second@example.test'
C='checker@example.test'


@unittest.skipUnless(os.environ.get('RQ_TEST_POSTGRES'),'Requires PostgreSQL')
class CloudCases(unittest.TestCase):
    def setUp(self):
        self.schema='test_'+uuid4().hex
        self.store=Activity(connect,self.schema)
        self.addCleanup(self.cleanup)
        self.desk=CloudDesk(self.store,[A,B],[C],None)
        self.now=datetime.now(timezone.utc)
        self.desk.clock=lambda:self.now
        with patch('engine.Engine.execute',return_value=replay()) as engine:
            self.initial=self.call(A,'import',run=1,groups=[],scenario='examples')
            engine.assert_called_once_with({'run':1})

    def cleanup(self):
        with connect() as db:
            db.execute('DROP SCHEMA IF EXISTS '+self.schema+' CASCADE')

    def call(self,user,op,**fields):
        body=dict(ref='TXN-0',note='Reviewed',evidence='TICKET-1',reason='Processor confirmed')
        body.update(fields,op=op)
        return self.desk.handle(user,body,None)

    def test_hosted_lifecycle(self):
        self.assertEqual(self.initial['workload'],{A:3,B:2})
        with self.assertRaises(PermissionError):
            self.call('outsider','list',userName=A)
        with self.assertRaises(PermissionError):
            self.call(C,'import',run=2)
        with self.assertRaises(ValueError):
            CloudDesk(self.store,[A],[A])
        self.call(C,'assign',owner=B,version=1)
        with self.assertRaises(PermissionError):
            self.call(A,'note',version=2)
        self.call(B,'note',version=2)
        with self.assertRaises(Conflict):
            self.call(B,'submit',version=2)
        self.call(B,'submit',version=3)
        with self.assertRaises(PermissionError):
            self.call(B,'approve',version=4,actor=C)
        self.call(C,'return',version=4)
        self.call(B,'submit',version=5)
        self.call(C,'approve',version=6)
        self.desk=CloudDesk(self.store,[A,B],[C],None)
        rows=self.call(A,'list')['cases']
        case=next(r for r in rows if r['ref']=='TXN-0')
        self.assertEqual((case['status'],case['version'],case['events'][-1]['actor']),('Closed',7,C))
        self.assertNotIn('events',rows[0])
        with self.assertRaises(ValueError):
            self.call(B,'note',version=7)

    def test_historical_isolation_and_combined_metrics(self):
        source=replay()
        for g in source['groups']:
            g['ref']='S90:'+g['ref']
        for _ in range(2):
            self.desk.perform('system',dict(op='import',source='scale'),source)
        self.assertEqual(len(self.desk.executive(C)['cases']),10)
        self.assertEqual(len(self.call(A,'list')['cases']),5)
        self.assertIsNone(self.desk.executive('outsider'))
        self.assertEqual(len(self.call(C,'list',source='scale')['cases']),5)
        with self.assertRaises(Conflict):
            self.call(A,'note',version=1,ref='S90:TXN-0',all_sources=True)
        with self.assertRaises(PermissionError):
            self.call(A,'import',source='scale',run=1)

    def test_migration_and_escalation(self):
        event=self.initial['cases'][0]['events'][0]
        event['state']['owner']='maya'
        with tempfile.TemporaryDirectory() as folder:
            seed=Path(folder)/'seed.json'
            seed.write_text(json.dumps([['TXN-111',1,event]]))
            for _ in range(2):
                self.desk=CloudDesk(self.store,[A],[C],seed)
                self.desk.clock=lambda:self.now
                case=next(x for x in self.call(A,'list',ref='TXN-111')['cases'] if x['ref']=='TXN-111')
                self.assertEqual((case['owner'],case['version']),(A,2))
                self.assertEqual(case['events'][0]['state']['owner'],'maya')
            self.now+=timedelta(hours=8)
            self.desk.perform('system',dict(op='tick'))
            self.assertTrue(all(x['escalated'] for x in self.desk.executive(C)['cases']))

    def test_warning_then_breach(self):
        self.now+=timedelta(minutes=45)
        for _ in range(2):
            self.desk.perform('system',{'op':'tick'})
        case=self.call(A,'list')['cases'][0]
        self.assertEqual((case['version'],case['events'][-1]['action']),(2,'SLA warning'))
        self.now+=timedelta(minutes=15)
        self.desk.perform('system',{'op':'tick'})
        case=self.call(A,'list')['cases'][0]
        self.assertEqual((case['version'],case['events'][-1]['action']),(3,'SLA escalation'))

    def test_brief(self):
        from types import SimpleNamespace
        req=dict(op='brief',ref='TXN-0',version=1)
        with patch('copilot.explain',return_value={}) as model:
            self.desk.handle(A,req,SimpleNamespace(profile='test'))
            facts=model.call_args.args[2]
            self.assertEqual(facts['RECORDS'],'C-0, P-0')
            self.assertNotIn(A,str(facts))
            with self.assertRaises(Conflict):
                self.desk.handle(A,dict(req,version=0),None)
            with self.assertRaises(PermissionError):
                self.desk.handle('reader',req,None)
            model.assert_called_once()


    def test_lab_lifecycle(self):
        before=self.desk.executive(A)
        self.assertFalse(self.call(C,'lab')['cases'])
        for user,op in [('reader','lab'),(C,'simulate')]:
            with self.assertRaises(PermissionError):
                self.call(user,op)
        run=self.call(A,'simulate')
        self.assertEqual(run['run'],self.call(B,'simulate')['run'])
        self.assertEqual([c['owner'] for c in run['cases']],['Duplicate specialist','Generalist'])
        self.assertEqual([c['openingGap'] for c in run['cases']],[24500,130000])
        self.assertEqual(self.desk.simulation(tick=True),self.now+timedelta(minutes=3))
        self.now+=timedelta(minutes=3)
        self.assertEqual(len(self.call(C,'lab')['cases'][0]['events']),1)
        for _ in range(2):
            self.assertEqual(self.desk.simulation(tick=True),self.now+timedelta(minutes=1))
        self.now+=timedelta(minutes=1)
        self.assertIsNone(self.desk.simulation(tick=True))
        self.assertIsNone(self.desk.simulation(tick=True))
        for case in self.call(C,'lab')['cases']:
            self.assertEqual([e['action'] for e in case['events']],['Opened','SLA warning','SLA escalation'])
            self.assertEqual([e['actor'] for e in case['events']],[A,'system','system'])
        self.assertEqual(before,self.desk.executive(A))
        self.assertNotEqual(self.call(A,'simulate')['run'],run['run'])
        with self.desk.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM rq_lab_events').fetchone()[0],8)

    def test_lab_missed_warning(self):
        self.call(A,'simulate')
        self.now+=timedelta(minutes=6)
        self.desk.simulation(tick=True)
        for case in self.call(C,'lab')['cases']:
            self.assertEqual([e['action'] for e in case['events']],['Opened','SLA escalation'])


    def test_policy_publication_and_rollback(self):
        start=self.call(A,'rules')
        self.assertEqual(start['current']['version'],1)
        p=start['current']['policy'].copy()
        del p['revision']
        p.update(warning=50,unavailable=[A],exceptions={'Amount mismatch':10},capacity={B:1})
        hist=replay()
        for g in hist['groups']:
            g['ref']='S90:'+g['ref']
        self.desk.perform('system',dict(op='import',source='scale'),hist)
        fields=dict(base=start['base'],policy=p)
        preview=self.call(A,'previewRules',**fields)
        self.assertEqual(preview['impact']['shorter'],5)
        self.assertEqual(preview['impact']['overflow'],4)
        self.assertEqual(self.call(A,'rules')['base'],start['base'])
        proposed=self.call(A,'proposeRules',**fields)
        self.assertEqual(proposed['current']['version'],1)
        with self.assertRaises(Conflict):
            self.call(B,'proposeRules',**fields)
        with self.assertRaises(PermissionError):
            self.call(A,'approveRules',base=proposed['base'])
        with self.assertRaises(PermissionError):
            self.call(C,'proposeRules',**fields)
        approved=self.call(C,'approveRules',base=proposed['base'],policy={})
        self.assertEqual(approved['current']['policy']['warning'],50)
        with self.assertRaises(Conflict):
            self.call(C,'approveRules',base=proposed['base'])
        batch=replay()
        batch['groups'][0]['ref']='NEW'
        rows=self.desk.perform(A,dict(op='import'),batch)['cases']
        new=next(c for c in rows if c['ref']=='NEW')
        self.assertEqual((new['owner'],new['policy'],new['slaMinutes']),(B,'workflow-v2',10))
        self.assertEqual(new['warnAt'],(self.now+timedelta(minutes=5)).isoformat())
        old=next(c for c in rows if c['ref']=='TXN-0')
        self.assertEqual(old['slaMinutes'],60)
        restore=self.call(B,'proposeRules',restore=1,base=approved['base'])
        result=self.call(C,'approveRules',base=restore['base'])
        self.assertEqual(result['current']['policy']['warning'],75)
        self.assertEqual(result['current']['version'],3)
        self.assertEqual(len(result['history']),5)

    def test_policy_validation_and_rejection(self):
        start=self.call(C,'rules')
        p=start['current']['policy'].copy()
        del p['revision']
        for change in (dict(warning=100),dict(unavailable=[A,B]),dict(skills={C:[]}),
                       dict(capacity={A:0}),dict(minutes={'1':True}),dict(thresholdCents=0)):
            with self.assertRaises(ValueError):
                self.call(A,'proposeRules',policy=dict(p,**change),base=start['base'])
        with self.assertRaises(PermissionError):
            self.call('reader','rules')
        pending=self.call(A,'proposeRules',policy=dict(p,warning=60),base=start['base'])
        with self.assertRaises(ValueError):
            self.call(C,'approveRules',base=pending['base'],reason=' ')
        result=self.call(C,'rejectRules',base=pending['base'])
        self.assertIsNone(result['pending'])
        self.assertEqual(result['current'],start['current'])
        with self.assertRaises(Exception) as ctx:
            with self.desk.connection() as db:
                db.execute('DELETE FROM rq_rule_events')
        self.assertIn('append-only',str(ctx.exception))


class Routing(unittest.TestCase):
    def test_limits_and_specialist_overflow(self):
        from prototype.operations import routing
        policy=dict(skills={B:['Amount mismatch']},exceptions={'Amount mismatch':90},
                    thresholdCents=10,highMinutes=30)
        group=replay()['groups'][1]
        route=routing(group,[A,B],lambda n:int(n==B),policy)
        self.assertEqual((route['owner'],route['slaMinutes']),(B,30))
        self.assertEqual(routing(group,[A,B],lambda n:2*int(n==B),policy)['owner'],A)
        self.assertEqual(routing(group,[A,B],lambda n:0,dict(policy,thresholdCents=11))['slaMinutes'],90)

    def test_invalid_policy(self):
        from hosted.cloud_cases import validate_policy
        for change in (dict(minutes={'1':0}),dict(skills={C:['Blocked']}),dict(thresholdCents=-1)):
            with self.assertRaises(ValueError):
                validate_policy(dict(revision='test',**change),[A])
