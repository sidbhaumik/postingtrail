"""Case state belongs to the app. Warehouse reads always use the requesting user."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from threading import Lock, Event, Thread
from psycopg.types.json import Jsonb

if __package__:
    from prototype.operations import Desk, DDL
else:
    from operations import Desk, DDL

OPS={'list','import','note','submit','escalate','assign','return','approve'}
SEED=Path(__file__).with_name('replay_seed.json')


class CloudDesk(Desk):
    def __init__(self,activity,analysts,checkers,seed=SEED):
        self.analysts=tuple(dict.fromkeys(analysts))
        self.checkers=tuple(dict.fromkeys(checkers))
        if not self.analysts or set(self.analysts).intersection(self.checkers):
            raise ValueError('Separate analyst and checker identities required')
        self.activity=activity
        self.clock=lambda:datetime.now(timezone.utc)
        self.seed=seed
        self.ready=False
        self.lock=Lock()
        self.sync_lock=Lock()
        self.synced=False
        self.wake=Event()
        self.shutdown=Event()

    def role(self,name):
        return 'analyst' if name in self.analysts else 'checker' if name in self.checkers else 'reader'

    @contextmanager
    def connection(self):
        with self.activity.connection() as db:
            db.execute("SELECT set_config('search_path',quote_ident(%s),true)",(self.activity.schema,))
            yield db

    def setup(self):
        with self.lock:
            if self.ready:
                return
            self.activity.setup()
            with self.connection() as db:
                db.execute('SELECT pg_advisory_xact_lock(7491881)')
                db.execute(DDL)
                db.execute("""CREATE TABLE IF NOT EXISTS rq_case_migrations(
                    revision text PRIMARY KEY, imported_at timestamptz DEFAULT now())""")
                if self.seed and self.seed.exists() and db.execute("""INSERT INTO rq_case_migrations
                    (revision) VALUES ('synthetic-replay-v1') ON CONFLICT DO NOTHING RETURNING revision""").fetchone():
                    self.migrate(db,json.loads(self.seed.read_text()))
            self.ready=True

    def migrate(self,db,rows):
        # One-time, non-public build artifact. Abort the entire migration on a collision.
        latest={}
        for ref,version,event in rows:
            if version!=latest.get(ref,(0,))[0]+1:
                raise ValueError('Non-contiguous seed')
            db.execute('INSERT INTO rq_case_events VALUES (%s,%s,%s)',(ref,version,Jsonb(event)))
            latest[ref]=(version,event)
        for i,(ref,(version,event)) in enumerate(latest.items()):
            state=event['state']
            if state['status']!='Open':
                raise ValueError('Unexpected replay state')
            owner=self.analysts[i%len(self.analysts)]
            change=dict(actor='system',action='Migrated',time=self.clock().isoformat(),
                        note='Reassigned from local demo owner '+state['owner'],evidence='',
                        state=dict(state,owner=owner))
            db.execute('INSERT INTO rq_case_events VALUES (%s,%s,%s)',(ref,version+1,Jsonb(change)))
        print('Imported synthetic replay',len(latest),'cases',len(rows),'events',flush=True)

    def monitor(self):
        # Sleep until a deadline or a new import. Recheck overdue cases after restarts.
        def worker():
            while not self.shutdown.is_set():
                self.wake.clear()
                try:
                    self.perform('system',{'op':'tick'})
                    with self.connection() as db:
                        due=db.execute("""SELECT min((state->>'due')::timestamptz)
                            FROM (SELECT DISTINCT ON(ref) data->'state' AS state
                                  FROM rq_case_events ORDER BY ref,version DESC) latest
                            WHERE state->>'status'<>'Closed' AND state->>'escalated'='false'""").fetchone()[0]
                    delay=max(1,(due-self.clock()).total_seconds()) if due else None
                except Exception:
                    print('Case SLA check failed. Retrying.',flush=True)
                    delay=60
                if not self.shutdown.is_set():
                    self.wake.wait(delay)
        Thread(target=worker,daemon=True).start()

    def stop(self):
        self.shutdown.set()
        self.wake.set()

    def history(self,args):
        with self.sync_lock:
            if self.synced:
                return
            # This benchmark is immutable. Every new process verifies the source before syncing.
            from archive import Archive, SYNC, NONEXACT, group
            rows=Archive(args,None,None).rows(SYNC,split='on',combined='on',repost='on')
            groups=[group(row) for row in rows]
            if len(groups)!=NONEXACT or len({g['ref'] for g in groups})!=NONEXACT:
                raise RuntimeError('Historical controls failed')
            self.perform('system',dict(op='import',source='scale'),
                         dict(scenario='warehouse',run=1,rule_id='S90-v1',groups=groups))
            self.synced=True
            self.wake.set()

    def handle(self,name,req,args):
        if self.role(name)=='reader' or req.get('op') not in OPS:
            raise PermissionError()
        self.setup()
        op=req['op']
        source=req.get('source','demo')
        if source not in ('demo','scale'):
            raise ValueError('Unknown case queue')
        if op not in ('list','import'):
            if type(req.get('version')) is not int or not isinstance(req.get('ref'),str):
                raise ValueError('Reference and version required')
            if any(not isinstance(req.get(k,''),str) for k in ('note','evidence','owner','reason')):
                raise ValueError('Text fields required')
        from engine import Engine
        replay=None
        if op=='import':
            if source!='demo' or name not in self.analysts:
                raise PermissionError()
            replay=Engine(args).execute({'run':req['run']})
        elif op=='list' and source=='scale' and name in self.analysts:
            self.history(args)
        result=self.perform(name,req,replay)
        if op=='list' and source=='demo' and not result['cases'] and name in self.analysts:
            result=self.perform(name,dict(op='import'),Engine(args).execute({'run':1}))
            self.wake.set()
        if op=='import':
            self.wake.set()
        result['reviewAvailable']=bool(self.checkers)
        # Never send hundreds of event histories for a queue listing.
        for case in result['cases']:
            if case['ref']!=req.get('ref'):
                case.pop('events')
        return result

    def executive(self,name):
        if self.role(name)=='reader':
            return None
        self.setup()
        return self.perform(name,dict(op='list'),all_sources=True)
