"""Application-owned Postgres state, independent of per-user warehouse credentials."""
import os
from functools import lru_cache
from threading import Lock
from uuid import uuid4

import psycopg
from psycopg import sql

if __package__:
    from . import quality
    from .cloud_cases import OPS
else:
    import quality
    from cloud_cases import OPS

ACTIONS = {'quality':{'read'},'rating':{'read'},'cases':OPS,'archive': {'list','detail','ask','summary'},
           'timeline': {'read'}, 'scale': {'read'}, 'engine': {'read'}, 'executive': {'read'},
           'snapshot': {'read'}, 'search': {'read'}, 'investigate': {'read'}}
DDL = """
CREATE TABLE IF NOT EXISTS activity (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  request_id uuid NOT NULL,
  actor text NOT NULL,
  resource text NOT NULL,
  operation text NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  status integer NOT NULL CHECK (status=0 OR status BETWEEN 100 AND 599)
);
CREATE UNIQUE INDEX IF NOT EXISTS activity_pair ON activity(request_id,(status=0));
CREATE INDEX IF NOT EXISTS activity_actor ON activity(actor,id DESC) WHERE status=0;
CREATE OR REPLACE FUNCTION prevent_edits() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Activity is append-only'; END $$;
CREATE OR REPLACE TRIGGER protect_activity BEFORE UPDATE OR DELETE OR TRUNCATE
ON activity FOR EACH STATEMENT EXECUTE FUNCTION prevent_edits();
"""


@lru_cache(maxsize=1)
def workspace():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient()


def connect():
    endpoint=os.environ['LAKEBASE_ENDPOINT']
    token=workspace().postgres.generate_database_credential(endpoint=endpoint).token
    if not token:
        raise RuntimeError('Missing Lakebase credential')
    return psycopg.connect(host=os.environ['PGHOST'],port=int(os.getenv('PGPORT','5432')),
                           dbname=os.environ['PGDATABASE'],user=os.environ['PGUSER'],
                           password=token,sslmode='require',connect_timeout=15,
                           application_name='reconiq')


class Activity:
    def __init__(self,connection=connect,schema='reconiq_ops'):
        self.connection=connection
        self.schema=schema
        self.ready=False
        self.lock=Lock()

    def setup(self):
        with self.lock:
            if self.ready:
                return
            with self.connection() as db:
                db.execute('SELECT pg_advisory_xact_lock(7491883)')
                name=sql.Identifier(self.schema)
                db.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS ') + name)
                owner=db.execute("""SELECT pg_get_userbyid(nspowner)=current_user
                                    FROM pg_namespace WHERE nspname=%s""",(self.schema,)).fetchone()
                if owner!=(True,):
                    raise PermissionError('Schema must belong to the app')
                db.execute(sql.SQL('REVOKE ALL ON SCHEMA ') + name + sql.SQL(' FROM PUBLIC'))
                db.execute("SELECT set_config('search_path',quote_ident(%s),true)",(self.schema,))
                db.execute(DDL)
                db.execute(quality.DDL)
            self.ready=True

    def record(self,event,status):
        with self.connection() as db:
            db.execute("SELECT set_config('search_path',quote_ident(%s),true)",(self.schema,))
            db.execute("""INSERT INTO activity
                (request_id,actor,resource,operation,status) VALUES (%s,%s,%s,%s,%s)""", (*event,status))

    def start(self,actor,resource,body):
        op=body.get('op') if resource in ('archive','cases') else 'read'
        if not isinstance(op,str) or op not in ACTIONS.get(resource,()):
            raise PermissionError('Unknown operation')
        self.setup()
        event=(uuid4(),actor,resource,op)
        self.record(event,0)
        return event

    def recent(self,actor):
        self.setup()
        with self.connection() as db:
            db.execute("SELECT set_config('search_path',quote_ident(%s),true)",(self.schema,))
            rows=db.execute("""SELECT a.recorded_at,a.resource,a.operation,b.status
                FROM activity a LEFT JOIN activity b ON b.request_id=a.request_id
                AND b.actor=a.actor AND b.status<>0
                WHERE a.actor=%s AND a.status=0 ORDER BY a.id DESC LIMIT 20""",(actor,)).fetchall()
        return [dict(time=t.isoformat(),resource=r,operation=o,status=s) for t,r,o,s in rows]
