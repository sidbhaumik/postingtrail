"""Validate baseline provenance, log both scores, emit a portable vote-only report."""
import argparse
import json
from pathlib import Path
import benchmark
import calibration
import grounding
from regression import log
from risk_gate import score


def extract(result,rubric):
    if result['models']!=list(grounding.MODELS) or result['rubric']!=rubric:
        raise ValueError('Judge configuration changed')
    item,=result['decisions']
    if item!=calibration.decision(item['votes']):
        raise ValueError('Inconsistent decision')
    return item['votes']


def build(audit,records,params):
    if (params['mode']!='benchmark' or params['dataset']!=benchmark.VERSION or
            params['rubric']!=grounding.VERSION or params['judges']!=','.join(grounding.MODELS)):
        raise ValueError('Wrong baseline run')
    trials={t['id']:t for t in audit['trials']}
    ids=list(map(int,params['trials'].split(',')))
    candidate=records[0]['result']['rubric'] if records else None
    if candidate not in calibration.PROMPTS:
        raise ValueError('Unknown calibration rubric')
    pairs=[]
    for x,r,i in zip(benchmark.BANK,records,ids,strict=True):
        t=trials[i]
        if (t['example']!=x or r['id']!=x['id'] or
                not t['dataset']==r['dataset']==benchmark.VERSION):
            raise ValueError('Dataset mismatch')
        pairs.append(dict(id=x['id'],before=extract(t['result'],grounding.VERSION),
                          after=extract(r['result'],candidate)))
    return dict(dataset=benchmark.VERSION,models=list(grounding.MODELS),
                baseline=grounding.VERSION,candidate=candidate,pairs=pairs)


def metrics(data):
    rows=calibration.comparison(data)
    result={}
    for side in ('before','after'):
        scored=[(x['id'],x['target'],r[side]) for x,r in zip(benchmark.BANK,rows,strict=True)]
        summary=score(scored)
        for k,v in summary.items():
            if not k.startswith('match_') or side=='after':
                result[('baseline_' if side=='before' else '')+k]=v
        result[side+'_disputed']=sum(d['status']=='disputed' for _,_,d in scored)
        for j in range(2):
            result[f'{side}_judge_{j+1}']=sum(d['votes'][j]==y for _,y,d in scored)/len(rows)
    for change in ('improved','regressed','unresolved'):
        result[change]=sum(r['change']==change for r in rows)
    return result


def publish(w,args):
    run=w.experiments.get_run(args.baseline).run
    if run.info.status.value!='FINISHED':
        raise ValueError('Baseline incomplete')
    params={p.key:p.value for p in run.data.params}
    audit=json.loads(args.audit.read_text())
    records=[json.loads(line) for line in args.replay.read_text().splitlines()]
    data=build(audit,records,params)
    scores=metrics(data)
    saved={m.key:m.value for m in run.data.metrics}
    for x,r in zip(benchmark.BANK,calibration.comparison(data),strict=True):
        if saved['match_'+str(x['id'])]!=int(r['before']['status']==x['target']):
            raise ValueError('MLflow baseline mismatch')
    print({k:v for k,v in scores.items() if not k.startswith('match_')})
    log(w,scores,dict(mode='judge-calibration',baseline_run=args.baseline,
                      dataset=data['dataset'],rubric=data['candidate'],baseline=data['baseline'],
                      judges=','.join(data['models']),examples=len(records)))
    args.output.write_text(json.dumps(data,indent=2)+'\n')
    if not scores['gate_passed']:
        raise SystemExit('Candidate blocked. Comparison saved.')


if __name__=='__main__':
    from databricks.sdk import WorkspaceClient
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',required=True)
    parser.add_argument('--audit',type=Path,required=True)
    parser.add_argument('--replay',type=Path,required=True)
    parser.add_argument('--baseline',required=True)
    parser.add_argument('--output',type=Path,default=Path(__file__).with_name('calibration.json'))
    args=parser.parse_args()
    publish(WorkspaceClient(profile=args.profile),args)
