"""Deterministic, read-only issuer reconciliation. All arithmetic is signed USD cents."""
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from threading import Lock
import time

from knowledge import sql
from settlement import scenarios

DEFAULTS = dict(split=True,combined=True,reversals=True,max_parts=4,
                grace_minutes=0,urgent_cents=20000,sla_minutes=120)
BOUNDS = dict(max_parts=(2,20),grace_minutes=(0,1440),urgent_cents=(1,100000000),
              sla_minutes=(1,10080))


def rules(config):
    if not isinstance(config,dict) or config.keys()-DEFAULTS.keys():
        raise ValueError('Unknown rule')
    result=DEFAULTS | config
    for key,value in result.items():
        if type(value) is not type(DEFAULTS[key]):
            raise ValueError('Invalid type for '+key)
        if key in BOUNDS:
            lo,hi=BOUNDS[key]
            if not lo<=value<=hi:
                raise ValueError(f'{key} must be between {lo} and {hi}')
    return result


def digest(value):
    return sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()[:12]


def total(rows):
    return sum(r['amount_cents'] for r in rows)


def instant(value):
    d=datetime.fromisoformat(value)
    if d.tzinfo is None:
        raise ValueError('Missing timezone')
    return d


def classify(c,p,verified,now,cfg):
    if not verified:
        return 'Blocked'
    if not c:
        return 'Unlinked posting'
    if not p:
        cutoff=max(instant(r['cutoff']) for r in c)
        return 'Pending' if now<cutoff+timedelta(minutes=cfg['grace_minutes']) else 'Missing posting'
    if max(len(c),len(p))>cfg['max_parts']:
        return 'Group limit'
    if any(r['amount_cents']<0 for r in p):
        positives={r['posting_id']:r['amount_cents'] for r in p if r['amount_cents']>0}
        reversed_ids=set()
        for r in p:
            if r['amount_cents']<0:
                ref=r.get('reversal_of')
                if ref in reversed_ids or positives.get(ref)!=-r['amount_cents']:
                    return 'Reversal review'
                reversed_ids.add(ref)
        if not cfg['reversals'] or len(c)!=1 or len(positives)-len(reversed_ids)!=1:
            return 'Reversal review'
        return 'Reposted' if total(c)==total(p) else 'Reversal review'
    if len(c)==len(p)==1:
        return 'Exact' if total(c)==total(p) else 'Amount mismatch'
    if len(c)>1 and len(p)>1:
        return 'Many to many'
    parts=p if len(p)>1 else c
    # Equal fragments without independent sequence evidence might be duplicates.
    if len(set(r['amount_cents'] for r in parts))!=len(parts):
        return 'Possible duplicate'
    if total(c)!=total(p):
        return 'Partial' if total(p)<total(c) else 'Excess posted'
    if len(p)>1 and cfg['split']:
        return 'Split posting'
    if len(c)>1 and cfg['combined']:
        return 'Combined posting'
    return 'Rule disabled'


MATCHED={'Exact','Split posting','Combined posting','Reposted'}


def reconcile(data,run_id,config):
    cfg=rules(config)
    run=next(r for r in data['runs'] if r['run_id']==run_id)
    now=instant(run['as_of'])
    benchmark=next(r for r in data['benchmark'] if r['run_id']==run_id)
    clearing=data['clearing']
    posting=[r for r in data['posting'] if r['first_run']<=run_id]
    manifests=[r for r in data['manifest'] if r['run_id']==run_id]
    expected={r['batch_id']:r for r in manifests}
    if len(expected)!=len(manifests):
        raise ValueError('Duplicate manifest')
    groups=defaultdict(lambda: [[],[]])
    batches=defaultdict(list)
    for side,rows in enumerate((clearing,posting)):
        seen=set()
        for row in rows:
            key=row['posting_id' if side else 'clearing_id']
            if not key or key in seen:
                raise ValueError('Missing or duplicate source ID')
            seen.add(key)
            amount=row['amount_cents']
            if type(amount)!=int or not amount or (not side and amount<0) or row['currency']!='USD':
                raise ValueError('Unsupported amount or currency')
            identity=(row['batch_id'],row['account_id'],row['currency'],row['purchase_ref'])
            if not all(identity):
                raise ValueError('Incomplete purchase identity')
            groups[identity][side].append(row)
            if side:
                batches[row['batch_id']].append(row)
    clear_ok=len(clearing)==run['purchase_count']==benchmark['n'] and total(clearing)==benchmark['cents']
    controls={}
    for batch in sorted(set(expected)|{k[0] for k in groups}):
        rows=batches[batch]
        count=expected.get(batch,{}).get('expected_rows')
        cents=expected.get(batch,{}).get('expected_cents')
        controls[batch]=dict(expected=count,expected_cents=cents,actual=len(rows),actual_cents=total(rows),
                             verified=count==len(rows) and cents==total(rows))
    results=[]
    for (batch,account,_,ref),(c,p) in groups.items():
        result=classify(c,p,clear_ok and controls[batch]['verified'],now,cfg)
        age=max([0]+[int((now-instant(r['cutoff'])).total_seconds()//60) for r in c])
        weight=max(total(c),abs(total(p)))
        matched=result in MATCHED
        reasons=[]
        if result=='Blocked':
            reasons.append('Source control failed')
        if weight>=cfg['urgent_cents']:
            reasons.append('Value threshold')
        if age>=cfg['sla_minutes']:
            reasons.append('SLA reached')
        priority=0 if matched else 3 if result=='Pending' else 1 if reasons else 2
        results.append(dict(ref=ref,account=account,batch=batch,result=result,matched=matched,
            priority=priority,reasons=reasons if priority==1 else [],age=age,cleared=total(c),
            posted=total(p),delta=total(c)-total(p),clearing=c,posting=p))
    results.sort(key=lambda g:(g['priority'] or 4,-g['age'],-abs(g['delta']),g['ref'],g['account'],g['batch']))
    totals={}
    for name,rows in [('clearing',clearing),('posting',posting)]:
        linked=[r for g in results if g['matched'] for r in g[name]]
        open_rows=[r for g in results if not g['matched'] for r in g[name]]
        if len(linked)+len(open_rows)!=len(rows) or total(linked)+total(open_rows)!=total(rows):
            raise ArithmeticError('Source partition imbalance')
        totals[name]=dict(count=len(rows),cents=total(rows),matched=len(linked),matched_cents=total(linked),
                          unresolved=len(open_rows),unresolved_cents=total(open_rows))
    if totals['clearing']['matched_cents']!=totals['posting']['matched_cents']:
        raise ArithmeticError('Matched value imbalance')
    return dict(groups=results,totals=totals,batches=controls,clear_ok=clear_ok,benchmark=benchmark,
                as_of=run['as_of'],config=cfg,rule_id=digest(cfg),run=run_id)


class Engine:
    def __init__(self,args):
        self.args=args
        self.lock=Lock()
        self.loaded=0
        self.data=None

    def execute(self,req):
        run=req.get('run')
        if type(run)!=int or run not in (1,2,3):
            raise ValueError('Select run 1, 2 or 3')
        cfg=rules(req.get('rules',{}))
        if req.get('scenario')=='examples':
            return dict(reconcile(examples(),1,cfg),scenario='examples')
        with self.lock:
            if not self.data or time.time()-self.loaded>60 or req.get('refresh'):
                rows=sql(self.args.profile,self.args.warehouse,Path(__file__).with_suffix('.sql').read_text())
                data=defaultdict(list)
                for source,body in sorted(rows):
                    data[source].append(json.loads(body))
                self.data,self.loaded=data,time.time()
            data,loaded=self.data,self.loaded
        result=reconcile(data,run,cfg)
        return dict(result,scenario='warehouse',loaded=loaded,settlement=scenarios(result))


def examples():
    cases=[('SPLIT',[10000],[3500,6500]),('COMBINED',[5500,4500],[10000]),
           ('PARTIAL',[9000],[2000,3000]),('ORPHAN',[],[21000]),
           ('DUPLICATE',[10000],[5000,5000]),('REPOST',[12500],[12500,-12500,12500])]
    c,p=[],[]
    for ref,left,right in cases:
        base=dict(account_id=100,batch_id='LAB',currency='USD',purchase_ref=ref)
        for i,n in enumerate(left):
            c.append(dict(base,clearing_id=f'C-{ref}-{i}',amount_cents=n,cutoff='2026-12-12T13:30:00Z'))
        for i,n in enumerate(right):
            item=dict(base,posting_id=f'P-{ref}-{i}',amount_cents=n,first_run=1)
            if n<0:
                item['reversal_of']='P-REPOST-0'
            p.append(item)
    return dict(clearing=c,posting=p,runs=[dict(run_id=1,as_of='2026-12-12T15:00:00Z',purchase_count=6)],
                manifest=[dict(run_id=1,batch_id='LAB',expected_rows=11,expected_cents=68500)],
                benchmark=[dict(run_id=1,n=6,cents=51500,matched=None)])
