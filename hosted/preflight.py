"""Rehearse synthetic PostingTrail evidence without submitting decisions or running inference."""
import argparse
import time


def verify_snapshot(rows):
    keys={(r['run_id'],r['purchase_ref']) for r in rows}
    refs={r['purchase_ref'] for r in rows}
    if len(rows)!=360 or len(refs)!=120 or keys!={(run,k) for run in range(1,4) for k in refs}:
        raise ValueError('Incomplete replay')
    indexed={(r['run_id'],r['purchase_ref']):r for r in rows}
    for run in range(1,4):
        target=indexed[run,'TXN-104831']
        if target['amount_cents']!=24500 or target['posts']!=[24500,24500] or target['policy_id']!='OPS-206':
            raise ValueError('Duplicate scenario changed')
        refs=target.get('evidence') or []
        if not target['verified'] or len(refs)!=2 or not all(refs) or len(set(refs))!=2:
            raise ValueError('Expected two distinct posting references in a verified batch')
    delivery=[indexed[i,'TXN-104829'] for i in range(1,4)]
    if [(row['policy_id'],row['verified'],row.get('expected_rows'),row['received_rows'])
            for row in delivery]!=[('DATA-204',False,None,0),('OPS-203',True,0,0),('OPS-101',True,1,1)]:
        raise ValueError('Delivery scenario changed')


def verify_executive(report,revision):
    if not revision or report.get('revision')!=revision:
        raise ValueError('Executive and transaction snapshots differ')
    items=[item for item in report['items'] if item['ref']=='TXN-104831']
    if report['run']!=3 or len(items)!=1 or not items[0]['review'] or items[0]['cents']!=24500:
        raise ValueError('Run 03 must include the $245 purchase in review')


def check(request,role):
    identity=request('whoami')
    if identity['operations']!=role:
        raise ValueError('Unexpected role')
    report=request('quality',{'action':'report'})
    if report['role']!=role or len(report['bank'])!=108:
        raise ValueError('Check governance dataset or identity')
    print('Governance available for',role)
    cases=request('cases',{'op':'list','source':'demo','ref':'TXN-104831'})
    target,=[c for c in cases['cases'] if c['ref']=='TXN-104831']
    print('Case',target['status'],'run',target['run'],[e['action'] for e in target['events']])
    decisions=[e for e in target['events'] if e['action'] in ('Submit','Return','Approve')]
    if (target['status']!='Closed' or target['run']!=1
            or [e['action'] for e in decisions][-4:]!=['Submit','Return','Submit','Approve']
            or decisions[-1]['actor']==decisions[-2]['actor']):
        raise ValueError('Demo case history or independent review changed')
    if role=='checker':
        return
    snapshot=request('snapshot')
    verify_snapshot(snapshot['rows'])
    report=request('executive',{'run':3})
    verify_executive(report,snapshot.get('revision'))
    for run in range(1,4):
        data=request('engine',{'run':run})
        if not data.get('settlement'):
            raise ValueError('Settlement scenarios missing')
        b,=[x for x in data['settlement']['stress'] if x['batch']=='P18']
        if (b['cash_gap'],b['imbalance'])!=(500,200):
            raise ValueError('Settlement exceptions changed')
    print('Both transaction scenarios and three settlement runs verified')


if __name__=='__main__':
    import requests
    from databricks.sdk import WorkspaceClient
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',required=True)
    parser.add_argument('--role',choices=['analyst','checker'],required=True)
    args=parser.parse_args()
    w=WorkspaceClient(profile=args.profile)
    host=w.apps.get('reconiq').url.rstrip('/')
    if not host.startswith('https://reconiq-') or not host.endswith('.databricksapps.com'):
        raise ValueError('Unexpected app host')
    with requests.Session() as session:
        def request(path,body=None):
            start=time.monotonic()
            r=session.request('GET' if body is None else 'POST',host+'/api/'+path,
                              json=body,headers=w.config.authenticate(),allow_redirects=False,timeout=180)
            print(path,r.status_code,round(time.monotonic()-start,2),'seconds',flush=True)
            if r.status_code!=200:
                raise RuntimeError('Preflight failed at '+path)
            return r.json()
        check(request,args.role)
