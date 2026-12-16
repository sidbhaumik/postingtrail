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

    def test_history_isolation_and_versioning(self):
        from archive import Archive,DEFAULT,rules
        from unittest.mock import Mock
        archive=Archive(None,self.desk,None)
        archive.query=Mock(return_value=[])
        def rows(statement,**flags):
            for i in range(820):
                decision='missing' if i<550 else ('rule_review' if flags['split']=='off' else 'split')
                yield dict(purchase_ref=f'TXN-{i}',business_date='2026-12-12',
                           cleared=1000,posted=0 if i<550 else 1000,decision=decision,
                           evidence=[dict(eid='C-1',side='C')])
        archive.rows=rows
        def queue():
            return self.call('reader',dict(op='list',source='scale'))['cases']
        archive.action(dict(op='list'),'reader')
        self.assertEqual(len(queue()),550)
        archive.synced=None
        archive.action(dict(op='list'),'reader')
        self.assertEqual(sum(c['version'] for c in queue()),550)
        save=dict(op='save',settings=dict(DEFAULT,split=False),version=1)
        with self.assertRaises(PermissionError):
            archive.action(save,'jordan')
        archive.action(save,'checker')
        self.assertEqual(len(queue()),820)
        self.assertEqual(rules(self.desk,'reader',dict(op='list')),(2,save['settings']))
        with self.assertRaises(Conflict):
            archive.action(save,'checker')
        archive.action(dict(save,settings=DEFAULT,version=2),'checker')
        self.assertEqual(sum(c['matched'] for c in queue()),270)
        self.assertEqual(len(self.call('reader',dict(op='list'))['cases']),5)

    def test_access_audit(self):
        from governance import Audit,identity
        from unittest.mock import Mock
        ledger=Audit(self.connection)
        roles=identity({'X-Ops-Key':'bogus','X-Forwarded-Email':'checker'},self.desk,
                       Mock(role=Mock(return_value='reader')))
        self.assertFalse(roles['canReview'])
        event=ledger.start(roles,'cases','private request body')
        ledger.record(event,403)
        with self.assertRaises(PermissionError):
            ledger.recent(roles)
        checker=dict(operations='checker')
        entries=ledger.recent(checker)['events']
        self.assertEqual(entries[0]['action'],'unknown')
        self.assertEqual(entries[0]['status'],403)
        self.assertNotIn('private',str(entries))
        for _ in range(50):
            ledger.start(checker,'archive','save')
        page=ledger.recent(checker)
        self.assertEqual(len(page['events']),50)
        self.assertEqual(entries,ledger.recent(checker,page['cursor'])['events'])
        with self.assertRaises(psycopg.errors.RaiseException),self.connection() as db:
            db.execute('DELETE FROM rq_access_events')
