import os
import uuid
import unittest
from datetime import datetime,timedelta,timezone
import psycopg
from operations import Desk,Conflict,connect


def replay(run=1):
    groups=[dict(ref=f'TXN-{i}',batch='B',priority=1 if i==0 else 2,
                 result='Amount mismatch' if run==1 else 'Exact',matched=run>1,
                 cleared=100,posted=90 if run==1 else 100,
                 clearing=[dict(clearing_id=f'C-{i}')],posting=[dict(posting_id=f'P-{i}')])
            for i in range(5)]
    return dict(groups=groups,run=run,scenario='warehouse',rule_id='test')


@unittest.skipUnless(os.environ.get('RQ_TEST_POSTGRES'),'Requires a PostgreSQL test schema')
class Cases(unittest.TestCase):
    def setUp(self):
        self.schema='test_'+uuid.uuid4().hex
        with connect() as db:
            db.execute('CREATE SCHEMA '+self.schema)
        self.addCleanup(self.cleanup_schema)
        self.now=datetime(2026,12,14,tzinfo=timezone.utc)
        self.desk=Desk(self.connection,lambda:self.now)
        self.call=self.desk.perform
        self.queue=self.call('jordan',dict(op='import'),replay())
        self.req=dict(ref='TXN-0',version=1,note='Confirmed with processor',evidence='P-0',reason='Processor confirmed')

    def connection(self):
        db=connect()
        db.execute('SET search_path TO '+self.schema)
        return db

    def cleanup_schema(self):
        with connect() as db:
            db.execute('DROP SCHEMA '+self.schema+' CASCADE')

    def test_balancing_and_idempotence(self):
        self.assertEqual(self.queue['workload'],{'jordan':3,'maya':2})
        self.assertEqual(self.queue,self.call('jordan',dict(op='import'),replay()))
        with self.assertRaises(PermissionError):
            self.call('reader',dict(op='import'),replay())

    def test_independence_and_durability(self):
        with self.assertRaises(PermissionError):
            self.call('maya',dict(self.req,op='note'))
        with self.assertRaises(ValueError):
            self.call('jordan',dict(self.req,op='submit',evidence=''))
        self.call('jordan',dict(self.req,op='submit'))
        with self.assertRaises(Conflict):
            self.call('checker',dict(self.req,op='approve'))
        with self.assertRaises(PermissionError):
            self.call('jordan',dict(self.req,op='approve',version=2))
        self.call('checker',dict(self.req,op='approve',version=2))
        state=Desk(self.connection,lambda:self.now).perform('reader',dict(op='list'))
        closed=next(c for c in state['cases'] if c['ref']=='TXN-0')
        self.assertEqual(closed['status'],'Closed')
        self.assertEqual(len(closed['events']),3)
        with self.assertRaises(ValueError):
            self.call('jordan',dict(self.req,op='note',version=3))

    def test_return_reassign_and_new_run(self):
        self.call('jordan',dict(self.req,op='submit'))
        self.call('checker',dict(self.req,op='return',version=2))
        self.call('checker',dict(self.req,op='assign',owner='maya',version=3))
        self.call('maya',dict(self.req,op='submit',version=4))
        self.call('maya',dict(op='import'),replay(2))
        state=self.call('maya',dict(op='import'),replay(1))
        case=state['cases'][0]
        self.assertEqual((case['run'],case['version'],case['status']),(2,6,'Open'))
        with self.assertRaises(PermissionError):
            self.call('checker',dict(self.req,op='approve',version=6))

    def test_escalation_once(self):
        self.now+=timedelta(minutes=60)
        self.call('system',dict(op='tick'))
        state=self.call('reader',dict(op='list'))
        self.assertEqual(1,sum(c['escalated'] for c in state['cases']))
        self.assertEqual(state['cases'][0]['version'],2)

    def test_append_only(self):
        for cmd in ('DELETE FROM rq_case_events','UPDATE rq_case_events SET version=12','TRUNCATE rq_case_events'):
            with self.assertRaises(psycopg.errors.RaiseException),self.connection() as db:
                db.execute(cmd)
