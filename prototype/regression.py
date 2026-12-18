"""Fixed synthetic regression suite. Only scores and version metadata go to MLflow."""
import argparse
import hashlib
import json
from pathlib import Path
import time

BASELINE=json.loads(Path(__file__).with_name('evaluation.json').read_text())
FIXTURES=BASELINE['examples']


def scores(rows):
    if len(rows)!=12 or [x['expectations'] for x in rows]!=[x['expectations'] for x in FIXTURES]:
        raise ValueError('Expected the complete frozen suite')
    result={}
    for key,subset in [('first_hit',rows),('top_three',rows),('guide_cited',rows[:6])]:
        def passed(row):
            out=row['outputs']
            values={'first_hit':out['ranked'][:1],'top_three':out['ranked'][:3],
                    'guide_cited':out['cited']}[key]
            return row['expectations']['target'] in values
        result[key]=sum(map(passed,subset))/len(subset)
    return result


def live(w):
    import requests
    url=w.apps.get('reconiq').url.rstrip('/')
    if not url.startswith('https://reconiq-') or not url.endswith('.databricksapps.com'):
        raise ValueError('Unexpected app host')
    def request_app(action,**body):
        r=requests.request('GET' if action=='snapshot' else 'POST',url+'/api/'+action,
                           headers=w.config.authenticate(),json=body or None,
                        allow_redirects=False,timeout=210)
        if r.status_code!=200:
            raise RuntimeError(f'{action} returned HTTP {r.status_code}')
        return r.json()
    snapshot=request_app('snapshot')['revision']
    rows=[]
    revisions=set()
    for i,fixture in enumerate(FIXTURES):
        data=request_app('investigate' if i<6 else 'search',revision=snapshot,run=1,
                  ref='TXN-104829',question=fixture['inputs']['question'])
        revisions.add(data.get('revision'))
        if None in revisions or len(revisions)!=1:
            raise RuntimeError('Policy corpus unavailable or changed during evaluation')
        ranked=[f"{h['doc']}:{h['part']}" for h in data['hits']]
        cited=[]
        for claim in data.get('claims',[]):
            for k in claim['sources']:
                if k.startswith('guide'):
                    text=data['evidence'][k]
                    cited.append(text.split()[0]+':'+text.split('§')[1].split()[0])
        rows.append(dict(expectations=fixture['expectations'],outputs=dict(ranked=ranked,cited=cited)))
        print('Evaluated',i+1,fixture['expectations']['target'],flush=True)
    return rows,revisions.pop()


def log(w,metrics,params):
    from databricks.sdk.service import ml
    from databricks.sdk.errors import NotFound
    name='/Users/'+w.current_user.me().user_name+'/Reconiq AI quality'
    api=w.experiments
    try:
        eid=api.get_by_name(name).experiment.experiment_id
    except NotFound:
        eid=api.create_experiment(name).experiment_id
    now=lambda:int(time.time()*1000)
    rid=api.create_run(experiment_id=eid,start_time=now(),run_name='Reconiq '+params['mode']).run.info.run_id
    try:
        api.log_batch(run_id=rid,metrics=[ml.Metric(key=k,value=v,timestamp=now(),step=0) for k,v in metrics.items()],
                      params=[ml.Param(key=k,value=str(v)) for k,v in params.items()])
        saved={m.key:m.value for m in api.get_run(rid).run.data.metrics}
        if any(abs(saved[k]-v)>1e-8 for k,v in metrics.items()):
            raise RuntimeError('MLflow readback mismatch')
    except Exception:
        api.update_run(run_id=rid,status=ml.UpdateRunStatus.FAILED,end_time=now())
        raise
    api.update_run(run_id=rid,status=ml.UpdateRunStatus.FINISHED,end_time=now())
    print(w.config.host+'/#mlflow/experiments/'+eid+'/runs/'+rid)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile')
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    if args.live and not args.profile:
        parser.error('--live requires --profile')
    if args.profile:
        from databricks.sdk import WorkspaceClient
        w=WorkspaceClient(profile=args.profile)
    rows,revision=live(w) if args.live else (FIXTURES,BASELINE['revision'])
    metrics=scores(rows)
    thresholds={'first_hit':10/12,'top_three':1.,'guide_cited':1.}
    failed=[k for k,v in thresholds.items() if metrics[k]<v]
    metrics['gate_passed']=float(not failed)
    print(metrics,flush=True)
    if args.profile:
        from copilot import MODEL,SYSTEM
        log(w,metrics,dict(mode='hosted' if args.live else 'saved-baseline',revision=revision,
                          retrieval_examples=12,answer_examples=6,model=MODEL if args.live else 'unrecorded',
                          prompt=hashlib.sha256(SYSTEM.encode()).hexdigest()[:12] if args.live else 'unrecorded'))
    if failed:
        raise SystemExit('Below baseline: '+', '.join(failed))
