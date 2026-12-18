"""Versioned case-opening rules. Writers and imports share the case transaction lock."""
from psycopg.types.json import Jsonb

if __package__:
    from prototype.operations import Conflict, routing, SLA
else:
    from operations import Conflict, routing, SLA

ACTIONS={'rules','previewRules','proposeRules','approveRules','rejectRules'}
DDL="""
CREATE TABLE IF NOT EXISTS rq_rule_events(
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version int NOT NULL, action text NOT NULL, actor text NOT NULL,
    at_time timestamptz NOT NULL, reason text NOT NULL, policy jsonb NOT NULL,
    UNIQUE(version,action));
CREATE OR REPLACE TRIGGER rq_rule_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON rq_rule_events FOR EACH STATEMENT EXECUTE FUNCTION rq_no_edits()
"""


def setup(db,baseline,now):
    db.execute(DDL)
    defaults=dict(minutes={str(k):v for k,v in SLA.items()},exceptions={},skills={},
                  highMinutes=60,thresholdCents=100000,warning=75,capacity={},unavailable=[],
                  revision='default-v1')
    initial={**defaults,**baseline,'minutes':{**defaults['minutes'],**baseline.get('minutes',{})}}
    db.execute("""INSERT INTO rq_rule_events(version,action,actor,at_time,reason,policy)
                  SELECT 1,'Approved','system',%s,'Deployment baseline',%s
                  WHERE NOT EXISTS (SELECT FROM rq_rule_events)""",(now,Jsonb(initial)))


def active(db):
    return db.execute("""SELECT policy FROM rq_rule_events WHERE action='Approved'
                         ORDER BY seq DESC LIMIT 1""").fetchone()[0]


def validate(p,roster,types):
    if not isinstance(p,dict) or set(p)!={'minutes','exceptions','skills','highMinutes',
                                         'thresholdCents','warning','capacity','unavailable'}:
        raise ValueError()
    def number(n,limit):
        if type(n) is not int or not 1<=n<=limit:
            raise ValueError()
    def subset(items,choices):
        if not isinstance(items,list) or len(set(items))!=len(items) or set(items)-set(choices):
            raise ValueError()
    for k in ('minutes','exceptions','skills','capacity'):
        if not isinstance(p[k],dict):
            raise ValueError()
    if set(p['minutes'])!={'1','2','3'} or set(p['exceptions'])-types:
        raise ValueError()
    for minutes in (*p['minutes'].values(),*p['exceptions'].values(),p['highMinutes']):
        number(minutes,43200)
    number(p['thresholdCents'],10**11)
    number(p['warning'],99)
    subset(p['unavailable'],roster)
    if not set(roster)-set(p['unavailable']):
        raise ValueError('Keep at least one analyst available.')
    if (set(p['skills'])|set(p['capacity']))-set(roster):
        raise ValueError()
    for skills in p['skills'].values():
        subset(skills,types)
    for limit in p['capacity'].values():
        number(limit,1000000)


def impact(rows,analysts,before,after):
    """Replay opening snapshots in order with independent, initially empty queues."""
    def simulate(policy):
        load=dict.fromkeys(analysts,0)
        routes=[]
        for row in rows:
            route=routing(row,analysts,load.get,policy)
            load[route['owner']]+=1
            routes.append(route)
        return routes,load
    old,first=simulate(before)
    new,last=simulate(after)
    return dict(count=len(rows),before=first,after=last,
                earlier=sum(a['slaMinutes']*before['warning']>b['slaMinutes']*after['warning']
                            for a,b in zip(old,new)),
                shorter=sum(a['slaMinutes']>b['slaMinutes'] for a,b in zip(old,new)),
                longer=sum(a['slaMinutes']<b['slaMinutes'] for a,b in zip(old,new)),
                moved=sum(a['owner']!=b['owner'] for a,b in zip(old,new)),
                overflow=sum(b['routing']=='Capacity overflow' for b in new))


def administer(desk,user,req):
    op=req['op']
    maker=user in desk.analysts
    if op!='rules' and maker!=(op in ('previewRules','proposeRules')):
        raise PermissionError()
    with desk.connection() as db:
        db.execute('SELECT pg_advisory_xact_lock(7491881)')
        history=[dict(seq=i,version=v,action=a,actor=u,time=t.isoformat(),reason=r,policy=p)
                 for i,v,a,u,t,r,p in db.execute("""SELECT seq,version,action,actor,at_time,reason,policy
                                                  FROM rq_rule_events ORDER BY seq DESC""")]
        latest=history[0]
        current=next(h for h in history if h['action']=='Approved')
        pending=latest if latest['action']=='Proposed' else None
        if op!='rules' and (type(req.get('base')) is not int or req['base']!=latest['seq']):
            raise Conflict()
        rows=[r[0] for r in db.execute("""SELECT data->'state' FROM rq_case_events
             WHERE version=1 AND left(ref,4)='S90:' ORDER BY data->>'time',ref""")]
        types={r['result'] for r in rows}|{'Possible duplicate','Blocked','Amount mismatch',
                'Missing posting','Pending'}|set(desk.policy.get('exceptions',{}))
        for skills in desk.policy.get('skills',{}).values():
            types.update(skills)
        candidate=pending['policy'] if pending else current['policy']
        if op in ('previewRules','proposeRules'):
            if pending:
                raise Conflict()
            restore=req.get('restore')
            if restore is not None:
                previous=next((h for h in history if h['action']=='Approved' and
                               type(restore) is int and h['version']==restore),None)
                if not previous or previous==current:
                    raise ValueError()
                rules={k:v for k,v in previous['policy'].items() if k!='revision'}
            else:
                rules=req['policy']
            validate(rules,desk.analysts,types)
            version=latest['version']+1
            candidate=dict(rules,revision=f'workflow-v{version}')
            if op=='proposeRules' and rules=={k:v for k,v in current['policy'].items() if k!='revision'}:
                raise ValueError('Change at least one rule before submitting.')
            action='Proposed'
        elif op in ('approveRules','rejectRules'):
            if not pending or pending['actor']==user:
                raise PermissionError()
            version=pending['version']
            action='Approved' if op=='approveRules' else 'Rejected'
            if action=='Approved':
                validate({k:v for k,v in candidate.items() if k!='revision'},desk.analysts,types)
        if op not in ('rules','previewRules'):
            reason=req.get('reason')
            if not isinstance(reason,str) or not 1<=len(reason.strip())<=500:
                raise ValueError()
            if op=='proposeRules' and restore is not None:
                reason=f'Restore v{restore} · '+reason
            now=desk.clock()
            seq=db.execute("""INSERT INTO rq_rule_events(version,action,actor,at_time,reason,policy)
                              VALUES (%s,%s,%s,%s,%s,%s) RETURNING seq""",
                           (version,action,user,now,reason.strip(),Jsonb(candidate))).fetchone()[0]
            latest=dict(seq=seq,version=version,action=action,actor=user,time=now.isoformat(),
                        reason=reason.strip(),policy=candidate)
            history.insert(0,latest)
            pending=latest if action=='Proposed' else None
            if action=='Approved':
                current=latest
        return dict(history=history,current=current,pending=pending,base=latest['seq'],
                    maker=maker,roster=list(desk.analysts),types=sorted(types),
                    impact=impact(rows,desk.analysts,current['policy'],candidate))
