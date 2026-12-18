"""Run synthetic judge tests through the deployed app and record a verified MLflow run."""
import argparse
import time
from benchmark import BANK,VERSION
from grounding import MODELS,VERSION as RUBRIC
from regression import log


def score(rows):
    if not rows:
        raise ValueError('No trials')
    metrics={}
    for key,expected,decision in rows:
        metrics[f'match_{key}']=int(decision['status']==expected)
    metrics['accuracy']=sum(metrics.values())/len(rows)
    metrics['coverage']=sum(d['status']!='unavailable' for _,_,d in rows)/len(rows)
    metrics['false_support']=sum(d['status']=='supported' and e!='supported' for _,e,d in rows)
    metrics['gate_passed']=int(len(rows)==len(BANK) and
        {k for k,_,_ in rows}==set(range(1,len(BANK)+1)) and metrics['accuracy']==1)
    return metrics


def run(w,limit,spacing):
    import requests
    url=w.apps.get('reconiq').url.rstrip('/')
    if not url.startswith('https://reconiq-') or not url.endswith('.databricksapps.com'):
        raise ValueError('Unexpected app host')
    rows=[]
    trials=[]
    for x in BANK[:limit]:
        if rows:
            time.sleep(spacing)
        response=requests.post(url+'/api/quality',headers=w.config.authenticate(),timeout=120,
            allow_redirects=False,json=dict(action='run',dataset=VERSION,example=x['id']))
        if response.status_code!=200:
            raise RuntimeError(f"Test {x['id']} returned HTTP {response.status_code}")
        data=response.json()
        result=data['result']
        if result['rubric']!=RUBRIC or result['models']!=list(MODELS):
            raise ValueError('Judge version mismatch')
        decision=result['decisions'][0]
        rows.append((x['id'],x['target'],decision))
        trials.append(data['id'])
        print(x['id'],decision['status'],flush=True)
    metrics=score(rows)
    log(w,metrics,dict(mode='benchmark' if limit==len(BANK) else 'benchmark-sample',
                       dataset=VERSION,rubric=RUBRIC,judges=','.join(MODELS),examples=limit,
                       trials=','.join(map(str,trials))))
    if metrics['accuracy']!=1:
        raise SystemExit('Benchmark mismatch or missing judgment')
    return metrics


if __name__=='__main__':
    from databricks.sdk import WorkspaceClient
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',required=True)
    parser.add_argument('--limit',type=int,default=len(BANK))
    parser.add_argument('--spacing',type=int,default=20)
    args=parser.parse_args()
    if not 1<=args.limit<=len(BANK) or args.spacing<0:
        parser.error('Invalid limit or spacing')
    print(run(WorkspaceClient(profile=args.profile),args.limit,args.spacing))
