"""Case state belongs to the app. Warehouse reads always use the requesting user."""
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import json
import os
from pathlib import Path
from threading import Lock, Event, Thread
from psycopg.types.json import Jsonb

if __package__:
    from . import workflow
    from prototype.operations import Desk, DDL, Conflict, advance_sla, routing
else:
    import workflow
    from operations import Desk, DDL, Conflict, advance_sla, routing

OPS=workflow.ACTIONS|{'lab','simulate','brief','list','import','note','submit','escalate','assign','return','approve'}
SEED=Path(__file__).with_name('replay_seed.json')


def validate_policy(policy,analysts):
    keys={'revision','minutes','exceptions','thresholdCents','highMinutes','skills'}
    if not isinstance(policy,dict) or set(policy)-keys:
        raise ValueError('Unknown workflow configuration')
    if not policy:
        return
    if not isinstance(policy.get('revision'),str) or not policy['revision'].strip():
        raise ValueError('Name the workflow revision')
    minutes=policy.get('minutes',{})
    exceptions=policy.get('exceptions',{})
    skills=policy.get('skills',{})
    if not all(isinstance(x,dict) for x in (minutes,exceptions,skills)):
        raise ValueError('Expected workflow maps')
    if set(minutes)-{'1','2','3'} or set(skills)-set(analysts):
        raise ValueError('Unknown priority or specialist')
    for results in skills.values():
        if not isinstance(results,list) or not all(isinstance(x,str) for x in results):
            raise ValueError('Invalid skills')
    for value in (*minutes.values(),*exceptions.values(),policy.get('highMinutes',60)):
        if type(value) is not int or not 1<=value<=43200:
            raise ValueError('Invalid deadline')
    threshold=policy.get('thresholdCents',100000)
    if type(threshold) is not int or threshold<1:
        raise ValueError('Invalid gap threshold')


class CloudDesk(Desk):
    def __init__(self,activity,analysts,checkers,seed=SEED):
        self.analysts=tuple(dict.fromkeys(analysts))
        self.checkers=tuple(dict.fromkeys(checkers))
        if not self.analysts or set(self.analysts).intersection(self.checkers):
            raise ValueError('Separate analyst and checker identities required')
        self.policy=json.loads(os.getenv('RECONIQ_WORKFLOW','{}'))
        validate_policy(self.policy,self.analysts)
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
                workflow.setup(db,self.policy,self.clock())
                db.execute("""CREATE TABLE IF NOT EXISTS rq_lab_events(
                    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    run_id text NOT NULL, ref text NOT NULL, action text NOT NULL,
                    data jsonb NOT NULL, UNIQUE(run_id,ref,action));
                    CREATE OR REPLACE TRIGGER rq_lab_guard BEFORE UPDATE OR DELETE OR TRUNCATE
                    ON rq_lab_events FOR EACH STATEMENT EXECUTE FUNCTION rq_no_edits()""")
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

    def simulation(self,actor=None,*,tick=False):
        """One shared, immutable drill at a time. Polls never drive the clock."""
        with self.connection() as db:
            db.execute('SELECT pg_advisory_xact_lock(7491882)')
            now=self.clock()
            rows=db.execute("""SELECT run_id,ref,data FROM rq_lab_events
                WHERE run_id=(SELECT run_id FROM rq_lab_events ORDER BY seq DESC LIMIT 1)
                ORDER BY seq""").fetchall()
            cases={}
            run=None
            for run,ref,event in rows:
                cases.setdefault(ref,dict(ref=ref,events=[]))['events'].append(event)
                cases[ref].update(event['state'])

            def append(case,user,action,note=''):
                state={k:v for k,v in case.items() if k not in ('ref','events')}
                event=dict(actor=user,time=now.isoformat(),action=action,note=note,state=state)
                db.execute('INSERT INTO rq_lab_events(run_id,ref,action,data) VALUES (%s,%s,%s,%s)',
                           (run,case['ref'],action,Jsonb(event)))
                case['events'].append(event)

            if tick:
                advance_sla(cases.values(),now,append)
            if actor and all(c['escalated'] for c in cases.values()):
                run=uuid4().hex
                cases={}
                policy=dict(revision='lab-v1',minutes={'2':8},thresholdCents=100000,
                            highMinutes=4,exceptions={'Possible duplicate':4},
                            skills={'Duplicate specialist':['Possible duplicate']})
                for ref,result,cleared,posted in [('LAB-01','Possible duplicate',24500,49000),
                                                 ('LAB-02','Amount mismatch',150000,20000)]:
                    def load(owner):
                        return sum(c['owner']==owner for c in cases.values())
                    route=routing(dict(priority=2,result=result,cleared=cleared,posted=posted),
                                  ('Generalist','Duplicate specialist'),load,policy)
                    span=timedelta(minutes=route['slaMinutes'])
                    case=dict(ref=ref,result=result,events=[],status='Open',escalated=False,
                              created=now.isoformat(),warnAt=(now+span*.75).isoformat(),
                              due=(now+span).isoformat(),**route)
                    cases[ref]=case
                    append(case,actor,'Opened','Synthetic assignment')
            if tick:
                return min((datetime.fromisoformat(c['due' if c.get('warned') else 'warnAt'])
                            for c in cases.values() if not c['escalated']),default=None)
            return dict(run=run,now=now.isoformat(),cases=list(cases.values()))

    def monitor(self):
        # Sleep until a deadline or a new import. Recheck overdue cases after restarts.
        def worker():
            while not self.shutdown.is_set():
                self.wake.clear()
                try:
                    lab_due=self.simulation(tick=True)
                    self.perform('system',{'op':'tick'})
                    with self.connection() as db:
                        due=db.execute("""SELECT min((CASE WHEN state ? 'warnAt' AND NOT (state ? 'warned')
                            THEN state->>'warnAt' ELSE state->>'due' END)::timestamptz)
                            FROM (SELECT DISTINCT ON(ref) data->'state' AS state
                                  FROM rq_case_events ORDER BY ref,version DESC) latest
                            WHERE state->>'status'<>'Closed' AND state->>'escalated'='false'""").fetchone()[0]
                    if lab_due and (due is None or lab_due<due):
                        due=lab_due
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

    def opening_policy(self,db):
        return workflow.active(db)

    def handle(self,name,req,args):
        if self.role(name)=='reader' or req.get('op') not in OPS:
            raise PermissionError()
        self.setup()
        op=req['op']
        if op in workflow.ACTIONS:
            return workflow.administer(self,name,req)
        if op in ('simulate','lab'):
            if op=='simulate' and name not in self.analysts:
                raise PermissionError()
            result=self.simulation(name if op=='simulate' else None)
            if op=='simulate':
                self.wake.set()
            return dict(result,canStart=name in self.analysts)
        source=req.get('source','demo')
        if source not in ('demo','scale'):
            raise ValueError('Unknown case queue')
        if op not in ('list','import'):
            if type(req.get('version')) is not int or not isinstance(req.get('ref'),str):
                raise ValueError('Reference and version required')
            if any(not isinstance(req.get(k,''),str) for k in ('note','evidence','owner','reason')):
                raise ValueError('Text fields required')
        if op=='brief':
            from copilot import explain, usd
            rows=self.perform(name,dict(op='list',source=source))['cases']
            case=next((c for c in rows if c['ref']==req['ref']),None)
            if not case or case['version']!=req['version']:
                raise Conflict()
            facts={'CASE':f"{case['ref']} · {case['result']} · {case['status']} · P{case['priority']}",
                   'TOTALS':f"Cleared {usd(case['cleared'])}, posted {usd(case['posted'])}",
                   'RECORDS':', '.join(case['records']) or 'No linked records',
                   'policy':'Check linked clearing and posting records before review. No adjustment or reversal inferred.'}
            return explain(args.profile,'Summarize the exception and recommend one evidence check. Never approve or assert remediation.',facts,[])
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
