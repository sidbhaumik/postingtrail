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
