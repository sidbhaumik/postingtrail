"""PostgreSQL event log for the synthetic, single-issuer operations desk."""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Thread
import psycopg
from psycopg.types.json import Jsonb

HOME = Path(__file__).parent/'.knowledge'
ANALYSTS = ('jordan','maya')
REASONS = ('Posting verified','Feed restored','Processor confirmed','Duplicate reviewed','Adjustment confirmed')
SLA = {1:60,2:240,3:480}

def routing(group, analysts, workload, policy):
    """Capture the opening policy. A replay must never restart the SLA clock."""
    priority=group['priority']
    result=group['result']
    exposure=abs(group['cleared']-group['posted'])
    minutes=policy.get('minutes',{}).get(str(priority),SLA[priority])
    limit=policy.get('exceptions',{}).get(result,minutes)
    high=exposure>=policy.get('thresholdCents',100000)
    minutes=min(minutes,limit,policy.get('highMinutes',60) if high else minutes)
    if type(minutes) is not int or not 1<=minutes<=43200:
        raise ValueError('Invalid SLA minutes')
    skills=policy.get('skills',{})
    available=[n for n in analysts if n not in policy.get('unavailable',[])]
    if not available:
        raise ValueError('No available analyst')
    loads={n:workload(n) for n in available}
    eligible=[n for n in available if loads[n]<policy.get('capacity',{}).get(n,float('inf'))]
    analysts=eligible or available
    experts=[n for n in analysts if result in skills.get(n,[])]
    # A specialist can carry one extra urgent case before overflow.
    cap=min(loads[n] for n in analysts)+int(priority==1 or high)
    pool=[n for n in experts if loads[n]<=cap]
    owner=min(pool or analysts,key=loads.get)
    return dict(owner=owner,slaMinutes=minutes,openingGap=exposure,
                routing='Capacity overflow' if not eligible else 'Specialist' if pool else 'Least loaded',
                policy=policy.get('revision','default-v1'))


def advance_sla(cases,now,append):
    for case in cases:
        if case['status']!='Closed' and not case['escalated'] and now>=datetime.fromisoformat(case['due']):
            case['escalated']=True
            append(case,'system','SLA escalation','Routed to checker queue')
        elif (case['status']!='Closed' and not case['escalated'] and not case.get('warned')
              and case.get('warnAt') and now>=datetime.fromisoformat(case['warnAt'])):
            case['warned']=True
            append(case,'system','SLA warning','Due soon. Review before the deadline.')

DDL = """
CREATE TABLE IF NOT EXISTS rq_case_events(
    ref text NOT NULL, version int NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY(ref,version));
CREATE OR REPLACE FUNCTION rq_no_edits() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Case history is append-only'; END $$;
CREATE OR REPLACE TRIGGER rq_history_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON rq_case_events FOR EACH STATEMENT EXECUTE FUNCTION rq_no_edits();
"""


class Conflict(ValueError):
    pass


def connect():
    dsn=os.environ.get('RECONIQ_CASE_DSN')
    if dsn:
        return psycopg.connect(dsn,connect_timeout=4)
    return psycopg.connect(host='127.0.0.1',port=55432,user='reconiq',dbname='reconiq',
                           password=(HOME/'postgres.key').read_text().strip(),connect_timeout=4)


class Desk:
    policy={}
    analysts=ANALYSTS
    checkers=('checker',)

    def __init__(self,connection=connect,clock=lambda:datetime.now(timezone.utc)):
        self.connection=connection
        self.clock=clock
        self.keys={}
        for user in (*ANALYSTS,'checker'):
            path=HOME/(user+'.key')
            if path.exists():
                key=path.read_text().strip()
                if len(key)<32 or key in self.keys:
                    raise ValueError('Invalid operations key')
                self.keys[key]=user
        with connection() as db:
            db.execute(DDL)

    def monitor(self):
        def tick():
            while True:
                try:
                    self.perform('system',{'op':'tick'})
                except psycopg.Error:
                    print('Operations database unavailable. Retrying.',flush=True)
                Event().wait(30)
        Thread(target=tick,daemon=True).start()

    def opening_policy(self,db):
        return self.policy

    def perform(self,user,req,replay=None,*,all_sources=False):
        op=req['op']
        if op not in ('list','tick'):
            allowed={'assign','approve','return','escalate'} if user in self.checkers else (
                {'import','submit','note','escalate'} if user in self.analysts else set())
            if op not in allowed and not (user=='system' and op=='import' and req.get('source')=='scale'):
                raise PermissionError('Operation unavailable for this role.')
        with self.connection() as db:
            # Serialize the demo queue, including least-loaded assignment and SLA ticks.
            db.execute('SELECT pg_advisory_xact_lock(7491881)')
            now=self.clock()
            stamp=now.isoformat()
            cases={}
            events=db.execute('''SELECT ref,version,data FROM rq_case_events
                                 WHERE %s OR (left(ref,4)='S90:')=%s ORDER BY ref,version''',
                              (op=='tick' or (op=='list' and all_sources),req.get('source')=='scale'))
            for ref,version,event in events:
                case=cases.setdefault(ref,dict(ref=ref,events=[]))
                case.update(event['state'],version=version)
                case['events'].append(event)

            def append(case,actor,action,note='',evidence=''):
                state={k:v for k,v in case.items() if k not in ('events','version','ref')}
                event=dict(actor=actor,action=action,note=note,evidence=evidence,time=stamp,state=state)
                case['version']+=1
                db.execute('INSERT INTO rq_case_events VALUES (%s,%s,%s)',
                           (case['ref'],case['version'],Jsonb(event)))
                case['events'].append(event)

            def workload(name):
                return sum(c['owner']==name and c['status']!='Closed' for c in cases.values())

            advance_sla(cases.values(),now,append)

            if op=='import':
                if not replay or replay['scenario']!='warehouse':
                    raise ValueError('Only verified engine source snapshots are supported.')
                policy=self.opening_policy(db)
                for g in replay['groups']:
                    ref=g['ref']
                    case=cases.get(ref)
                    if not case:
                        if g['matched']:
                            continue
                        route=routing(g,self.analysts,workload,policy)
                        duration=timedelta(minutes=route['slaMinutes'])
                        case=dict(ref=ref,events=[],version=0,**route,status='Open',
                                  priority=g['priority'],created=stamp,escalated=False,
                                  warnAt=(now+duration*(policy.get('warning',75)/100)).isoformat(),due=(now+duration).isoformat())
                        cases[ref]=case
                    elif user=='system' and case['result']==g['result']:
                        continue
                    elif replay['run']<=case['run'] or case['status']=='Closed':
                        continue
                    else:
                        case.update(status='Open',reason='',maker='')
                    case.update(run=replay['run'],result=g['result'],cleared=g['cleared'],posted=g['posted'],
                                batch=g['batch'],matched=g['matched'],rules=replay['rule_id'],
                                records=[r.get('clearing_id') or r['posting_id'] for r in g['clearing']+g['posting']])
                    append(case,user,'Opened' if not case['version'] else 'Evidence refreshed')
            elif op not in ('list','tick'):
                case=cases.get(req.get('ref'))
                if not case or case['version']!=req.get('version'):
                    raise Conflict('Case changed. Refresh before acting.')
                if case['status']=='Closed':
                    raise ValueError('Closed cases are read-only.')
                note=req.get('note','').strip()
                evidence=req.get('evidence','').strip()
                if not 1<=len(note)<=1000 or len(evidence)>200:
                    raise ValueError('Enter a note up to 1,000 characters and reference up to 200.')
                if user in self.analysts and case['owner']!=user:
                    raise PermissionError('Only the assigned analyst may act.')
                if op=='assign':
                    if req.get('owner') not in self.analysts or case['status']!='Open':
                        raise ValueError('Select an analyst for an open case.')
                    case['owner']=req['owner']
                if op=='escalate':
                    if case['escalated']:
                        raise ValueError('Already escalated.')
                    case['escalated']=True
                if op=='submit':
                    reason=req.get('reason')
                    if case['status']!='Open' or reason not in REASONS or not evidence:
                        raise ValueError('Open case, resolution code and evidence reference required.')
                    if case['result'] in ('Blocked','Pending') or (reason=='Posting verified' and not case['matched']):
                        raise ValueError('Refresh evidence with a later eligible run first.')
                    case.update(status='Review',maker=user,reason=reason)
                if op in ('approve','return'):
                    if case['status']!='Review' or case['maker']==user:
                        raise PermissionError('Independent review required.')
                    if op=='approve':
                        case.update(status='Closed',closed=stamp)
                    else:
                        case.update(status='Open',reason='',maker='')
                append(case,user,op.capitalize(),note,evidence)
            if op=='tick':
                return
            result=sorted(cases.values(),key=lambda c:(c['status']=='Closed',not c['escalated'],c['due']))
            return dict(user=user,checker=user in self.checkers,analyst=user in self.analysts,cases=result,workload={n:workload(n) for n in self.analysts},reasons=REASONS)
