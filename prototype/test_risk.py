import os
import unittest
from uuid import uuid4
import psycopg
from benchmark import BANK, VERSION
from hosted import quality
from hosted.lakebase_store import Activity
from operations import connect


class RiskTests(unittest.TestCase):
    def test_bank(self):
        self.assertEqual(len(set(x['claim'] for x in BANK)),108)
        for label in ('supported','unsupported','contradicted'):
            self.assertEqual(sum(x['target']==label for x in BANK),36)

    @unittest.skipUnless(os.getenv('RQ_TEST_POSTGRES'),'Local PostgreSQL')
    def test_review(self):
        schema='test_'+uuid4().hex
        store=Activity(connect,schema)
        def evaluate(answer):
            self.assertNotIn('target',str(answer))
            return dict(decisions=[dict(status='unsupported',votes=['unsupported']*2)])
        def request(user,role,**body):
            return quality.risk(store,user,role,body,BANK,VERSION,evaluate)
        try:
            store.setup()
            with self.assertRaises(PermissionError):
                request('other','reader')
            with self.assertRaises(ValueError):
                request('maker','analyst',action='run',dataset='old',example=1)
            rid=request('maker','analyst',action='run',dataset=VERSION,example=1)['id']
            review=dict(action='review',id=rid,label='supported',reason='Approval is explicit')
            resolve=dict(review,action='resolve',reason='Verified next build')
            for user,role,body in [('maker','checker',review),('peer','analyst',review),('peer','checker',resolve)]:
                with self.assertRaises(PermissionError):
                    request(user,role,**body)
            request('peer','checker',**review)
            with self.assertRaises(PermissionError):
                request('peer','checker',**review)
            request('peer','checker',**resolve)
            row=request('maker','analyst')['trials'][0]
            self.assertEqual(set(row['history']),{'review','resolve'})
            self.assertEqual(row['result']['decisions'][0]['status'],'unsupported')
            with self.assertRaises(psycopg.errors.RaiseException),quality.connection(store) as db:
                db.execute('DELETE FROM ai_review')
        finally:
            with connect() as db:
                db.execute('DROP SCHEMA IF EXISTS '+schema+' CASCADE')

    def test_gate(self):
        from risk_gate import score
        rows=[(x['id'],x['target'],dict(status=x['target'])) for x in BANK]
        self.assertTrue(score(rows)['gate_passed'])
        self.assertFalse(score(rows[:3])['gate_passed'])
        rows[1][2]['status']='supported'
        self.assertEqual(score(rows)['false_support'],1)
        self.assertFalse(score(rows)['gate_passed'])
