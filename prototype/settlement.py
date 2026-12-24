"""Read-only issuer USD controls. Separate simulated statement and journal inputs."""
from collections import defaultdict
from datetime import datetime


def fixtures(stress):
    # Statement columns: count, adjusted principal, interchange income, network cost, payable.
    statements={'P17':(1,84999,1275,20,83744),'P18':(119,1466630,21999,2380,1447011)}
    # Journal: receivables debit, fee debit, interchange credit, settlement payable credit.
    journals={'P17':(84999,20,1275,83744),'P18':(1466630,2380,21999,1447011)}
    events=[]
    if stress:
        events=[('R1','P18','CLR-104830','Partial reversal',-2000),
                ('F1','P18','CLR-104831','Refund',-3000),
                ('A1','P18','CLR-104832','Adjustment',500)]
        statements['P18']=(119,1462130,21932,2880,1443078)
        journals['P18']=(1462130,2880,21932,1442878)
    return statements,journals,events


def duplicates(rows):
    # Require a repeated network reference, not just equal dollar values.
    seen=set()
    repeated=[]
    for ref,amount in rows:
        if not ref or type(amount)!=int or amount<=0:
            raise ValueError('Invalid presentment')
        if ref in seen:
            repeated.append(dict(ref=ref,cents=amount))
        seen.add(ref)
    return repeated


def calculate(report,statements,journals,events,presentments):
    groups=defaultdict(list)
    source={}
    for group in report['groups']:
        groups[group['batch']].append(group)
        for c in group['clearing']:
            key=(group['batch'],c['clearing_id'])
            if key in source or c['currency']!='USD':
                raise ValueError('Invalid clearing')
            source[key]=c['amount_cents']
    seen=set()
    changes=defaultdict(list)
    credits=defaultdict(int)
    for eid,b,ref,kind,n in events:
        key=(b,ref)
        if (not eid or eid in seen or key not in source or type(n)!=int or not n
                or kind not in ('Partial reversal','Refund','Adjustment')
                or (kind!='Adjustment' and n>0)):
            raise ValueError('Invalid linked event')
        seen.add(eid)
        credits[key]+=max(0,-n)
        if credits[key]>source[key] or (kind=='Partial reversal' and -n>=source[key]):
            raise ValueError('Invalid credit amount')
        changes[b].append(dict(id=eid,ref=ref,kind=kind,cents=n))
    batches=[]
    now=datetime.fromisoformat(report['as_of'])
    due=datetime.fromisoformat('2026-12-12T15:00:00+00:00')
    for b in sorted(set(report['batches'])|set(statements)|set(journals)|set(presentments)|set(groups)):
        items=groups[b]
        rows=[c for g in items for c in g['clearing']]
        gross=sum(c['amount_cents'] for c in rows)
        principal=gross+sum(e['cents'] for e in changes[b])
        interchange=(principal*150+5000)//10000
        cost=20*len(rows)
        net=principal-interchange+cost
        issues=[]
        if not report['clear_ok'] or not report['batches'].get(b,{}).get('verified') or not rows:
            issues.append('Source blocked')
        statement=statements.get(b)
        journal=journals.get(b)
        if not statement:
            issues.append('Missing statement')
        if not journal:
            issues.append('Missing journal')
        cash_gap=ledger_gap=imbalance=None
        if statement:
            count,amount,inc,fee,cash=statement
            if any(type(v)!=int for v in statement):
                raise ValueError('Invalid statement')
            for name,expected,observed in [('Presentment count',len(rows),count),
                    ('Principal',principal,amount),('Interchange',interchange,inc),
                    ('Network fee',cost,fee),('Statement arithmetic',amount-inc+fee,cash)]:
                if expected!=observed:
                    issues.append(name)
            cash_gap=cash-net
            if cash_gap:
                issues.append('Settlement difference')
        if journal:
            if any(type(v)!=int for v in journal):
                raise ValueError('Invalid journal')
            debit,expense,income,payable=journal
            imbalance=debit+expense-income-payable
            if imbalance:
                issues.append('Unbalanced GL')
            if (debit,expense,income,payable)!=(principal,cost,interchange,net):
                issues.append('GL account difference')
            if statement:
                ledger_gap=payable-cash
                if ledger_gap:
                    issues.append('GL payable difference')
        repeated=duplicates(presentments.get(b,[]))
        if repeated:
            issues.append('Repeated presentment')
        breaks=[g for g in items if not g['matched']]
        aged=[g for g in breaks if g['result'] not in ('Pending','Blocked')]
        batches.append(dict(batch=b,gross=gross,count=len(rows),events=changes[b],principal=principal,
            interchange=interchange,fee=cost,net=net,statement=statement,journal=journal,
            cash_gap=cash_gap,ledger_gap=ledger_gap,imbalance=imbalance,issues=issues,
            repeated=repeated,minutes=max(0,int((now-due).total_seconds()//60)) if issues else 0,
            open=len(breaks),exposure=sum(abs(g['delta']) for g in aged),
            oldest=max((g['age'] for g in aged),default=0)))
    return batches


def scenarios(report):
    refs={(g['batch'],c['clearing_id']):c['amount_cents'] for g in report['groups'] for c in g['clearing']}
    if any(refs.get((b,r),0)<=abs(n) for _,b,r,_,n in fixtures(True)[2]):
        return None
    results={}
    for stress in (False,True):
        # Separate duplicate evidence stream. No duplicate is auto-netted against cash.
        stream={'P18':[('NET-104831',24500),('NET-104831',24500)]} if stress else {}
        results['stress' if stress else 'standard']=calculate(report,*fixtures(stress),stream)
    return results
