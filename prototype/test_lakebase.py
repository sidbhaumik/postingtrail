import os
import unittest
import uuid
from unittest.mock import patch
from hosted.lakebase_store import Activity,connect
from operations import connect as local
import psycopg


class CredentialTests(unittest.TestCase):
    @patch.dict(os.environ,dict(PGHOST='example.invalid',PGPORT='5432',PGUSER='app',
                               PGDATABASE='test',LAKEBASE_ENDPOINT='test-endpoint'))
    @patch('hosted.lakebase_store.psycopg.connect')
    @patch('hosted.lakebase_store.workspace')
    def test_ephemeral_credentials(self,workspace,driver):
        generate=workspace.return_value.postgres.generate_database_credential
        for token in ('first','second'):
            generate.return_value.token=token
            connect()
            generate.assert_called_with(endpoint='test-endpoint')
            self.assertEqual(driver.call_args.kwargs['password'],token)
            self.assertEqual(driver.call_args.kwargs['sslmode'],'require')
        generate.return_value.token=None
        with self.assertRaises(RuntimeError):
            connect()
        self.assertEqual(driver.call_count,2)


@unittest.skipUnless(os.environ.get('RQ_TEST_POSTGRES'),'Requires disposable PostgreSQL schema')
class ActivityTests(unittest.TestCase):
    def test_private_activity(self):
        schema='test_'+uuid.uuid4().hex
        store=Activity(local,schema)
        try:
            with self.assertRaises(PermissionError):
                store.start('reader','archive',dict(op='save'))
            event=store.start('reader','archive',dict(op='ask',question='private',token='secret'))
            self.assertIsNone(store.recent('reader')[0]['status'])
            store.record(event,200)
            store=Activity(local,schema)
            self.assertEqual(store.recent('other'),[])
            rows=store.recent('reader')
            self.assertEqual(rows[0]['status'],200)
            self.assertNotIn('private',str(rows))
            with self.assertRaises(psycopg.errors.UniqueViolation):
                store.record(event,500)
            with self.assertRaises(psycopg.errors.RaiseException),local() as db:
                db.execute('DELETE FROM '+schema+'.activity')
        finally:
            with local() as db:
                db.execute('DROP SCHEMA IF EXISTS '+schema+' CASCADE')

    def test_quality_isolation_and_aggregation(self):
        from hosted import quality
        schema='test_'+uuid.uuid4().hex
        store=Activity(local,schema)
        try:
            event=store.start('analyst','investigate',{})
            answer=dict(state='generated',semantic=dict(rubric='test',models=['a','b'],
                        decisions=[dict(status='disputed',votes=['supported','unsupported'])]),claims=[dict(text='sensitive',sources=['policy'])])
            quality.record(store,event[0],'Investigation',answer,dict(model='test',prompt='hash',calls=2,rejected=1),321)
            body=dict(responseId=answer['responseId'],rating='citation')
            with self.assertRaises(PermissionError):
                quality.rate(store,'analyst',body)
            store.record(event,200)
            with self.assertRaises(PermissionError):
                quality.rate(store,'other',body)
            with self.assertRaises(ValueError):
                quality.rate(store,'analyst',dict(body,rating='other'))
            self.assertTrue(quality.rate(store,'analyst',body)['saved'])
            with self.assertRaises(PermissionError):
                quality.rate(store,'analyst',body)
            report=quality.summary(store)
            self.assertEqual(report['judgments'],[dict(rubric='test',models=['a','b'],status='disputed',count=1)])
            row,=report['rows']
            self.assertEqual((row['requests'],row['p95'],row['policy'],row['citation'],row['rejected']),(1,321,1,1,1))
            with quality.connection(store) as db:
                self.assertNotIn('sensitive',str(db.execute('SELECT * FROM ai_response').fetchall()))
            with self.assertRaises(psycopg.errors.RaiseException),quality.connection(store) as db:
                db.execute('DELETE FROM ai_rating')
        finally:
            with local() as db:
                db.execute('DROP SCHEMA IF EXISTS '+schema+' CASCADE')
