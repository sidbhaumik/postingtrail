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


def live(w,semantic=False,spacing=0):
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
        if semantic and 0<i<6 and spacing:
            time.sleep(spacing)
        data=request_app('investigate' if i<6 else 'search',revision=snapshot,run=1,
                  ref='TXN-104829',question=fixture['inputs']['question'],judge=semantic and i<6)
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
        if semantic and i<6:
            rows[-1]['judgment']=data.get('semantic')
            rows[-1]['claim_count']=len(data.get('claims',[]))
            print('Verdicts', [d['status'] for d in (data.get('semantic') or {}).get('decisions',[])],flush=True)
        print('Evaluated',i+1,fixture['expectations']['target'],flush=True)
    return rows,revisions.pop()


def semantic_scores(rows):
    from grounding import MODELS, VERSION, STATES, LABELS
    from collections import Counter
    counts=Counter()
    complete=0
    per_question={}
    for i,row in enumerate(rows[:6]):
        key=f'answer_{i+1}_fully_supported'
        per_question[key]=0
        block=row.get('judgment')
        if not block:
            counts['unavailable']+=row['claim_count']
            continue
        if block['models']!=list(MODELS) or block['rubric']!=VERSION:
            raise ValueError('Judge configuration changed')
        decisions=block['decisions']
        if len(decisions)!=row['claim_count']:
            raise ValueError('Incomplete judgment')
        if decisions and all(d['status']=='supported' for d in decisions):
            complete+=1
            per_question[key]=1
        for d in decisions:
            if d['status'] not in STATES:
                raise ValueError('Unknown status')
            counts[d['status']]+=1
    total=sum(counts.values())
    evaluated=total-counts['unavailable']
    result={f'claims_{k}':counts[k] for k in STATES}
    result.update(per_question)
    result.update(fully_supported_answers=complete,judge_coverage=evaluated/total if total else 0)
    if evaluated:
        result.update(groundedness=counts['supported']/evaluated,
                      potential_hallucination_rate=(counts['unsupported']+counts['contradicted'])/evaluated,
                      agreement=sum(counts[k] for k in LABELS)/evaluated)
    return result


def calibrate(w):
    from grounding import controls,MODELS,VERSION
    def call(path,body):
        try:
            return w.api_client.do('POST',path,body=body)
        except Exception as exc:
            raise OSError('Judge unavailable') from exc
    rows=controls(call)
    metrics={'control_accuracy':sum(r['target']==r['status'] for r in rows)/len(rows)}
    for i in range(len(MODELS)):
        metrics[f'judge_{i+1}_accuracy']=sum(r['target']==r['votes'][i] for r in rows)/len(rows)
    log(w,metrics,dict(mode='judge-controls',rubric=VERSION,judges=','.join(MODELS),examples=len(rows)))
    if metrics['control_accuracy']<1:
        raise SystemExit('Judge control failed or unavailable')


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
    parser.add_argument('--semantic',action='store_true',help='Require paired semantic verdicts for live answers')
    parser.add_argument('--controls',action='store_true',help='Score labeled controls only')
    parser.add_argument('--spacing',type=int,default=0,help='Seconds between semantic requests')
    args=parser.parse_args()
    if args.spacing<0:
        parser.error('Use nonnegative spacing')
    if args.controls and (not args.profile or args.live or args.semantic):
        parser.error('--controls requires only --profile')
    if args.semantic and not args.live:
        parser.error('--semantic requires --live')
    if args.live and not args.profile:
        parser.error('--live requires --profile')
    if args.profile:
        from databricks.sdk import WorkspaceClient
        w=WorkspaceClient(profile=args.profile)
    if args.controls:
        calibrate(w)
        raise SystemExit(0)
    rows,revision=live(w,args.semantic,args.spacing) if args.live else (FIXTURES,BASELINE['revision'])
    metrics=scores(rows)
    thresholds={'first_hit':10/12,'top_three':1.,'guide_cited':1.}
    failed=[k for k,v in thresholds.items() if metrics[k]<v]
    extra={}
    if args.semantic:
        from grounding import VERSION, MODELS
        extra=dict(rubric=VERSION,judges=','.join(MODELS))
        metrics.update(semantic_scores(rows))
        if metrics['fully_supported_answers']!=6:
            failed.append('semantic support or coverage')
    metrics['gate_passed']=float(not failed)
    print(metrics,flush=True)
    if args.profile:
        from copilot import MODEL,SYSTEM
        log(w,metrics,dict(**extra,mode='semantic' if args.semantic else 'hosted' if args.live else 'saved-baseline',revision=revision,
                          retrieval_examples=12,answer_examples=6,model=MODEL if args.live else 'unrecorded',
                          prompt=hashlib.sha256(SYSTEM.encode()).hexdigest()[:12] if args.live else 'unrecorded'))
    if failed:
        raise SystemExit('Below baseline: '+', '.join(failed))
