"""Evaluate a running PostingTrail instance using synthetic questions only."""
import json
import os
import urllib.request as http
from pathlib import Path
import mlflow
from mlflow.genai.scorers import scorer

BASE='http://127.0.0.1:8765'
QUESTIONS=[
 ('What personal information must I remove from a case screenshot?', 'EVD-301:2'),
 ('What should be in the notes when another team takes over?', 'EVD-301:1'),
 ('How do I distinguish a zero-row file from a missing manifest?', 'CTL-302:1'),
 ('What happens to previous evidence after a late corrected delivery?', 'CTL-302:2'),
 ('Can we tell the customer they lost money from a warehouse gap?', 'REV-303:1'),
 ('Do two equal entries prove a double charge?', 'REV-303:2'),
 ('The feed missed its deadline. Who handles the missing batch?', 'DATA-204:1'),
 ('Which checks are needed before closing a matched purchase?', 'OPS-101:1'),
 ('How should I handle a discrepancy between clearing and posted amounts?', 'OPS-205:1'),
 ('The posting window is still open. When should I check again?', 'OPS-201:1'),
 ('Who verifies a missing posting after the cutoff passes?', 'OPS-203:1'),
 ('Which purchase link should I choose among multiple posting candidates?', 'OPS-206:1')
]


@scorer
def first_hit(outputs,expectations)->bool:
    return outputs['ranked'][:1]==[expectations['target']]


@scorer
def top_three(outputs,expectations)->bool:
    return expectations['target'] in outputs['ranked']


@scorer
def guide_cited(outputs,expectations)->bool:
    return expectations['target'] in outputs['cited']


def main():
    if not os.getenv('MLFLOW_TRACKING_URI'):
        mlflow.set_tracking_uri('sqlite:////private/tmp/reconiq-evaluation.db')
    if not os.getenv('MLFLOW_EXPERIMENT_ID'):
        mlflow.set_experiment('Reconiq policy evaluation')
    stamp=json.load(http.urlopen(BASE+'/api/snapshot',timeout=180))['timestamp']
    results=[]
    for i,(question,target) in enumerate(QUESTIONS):
        path='/api/investigate' if i<6 else '/api/search'
        req=http.Request(BASE+path,json.dumps(dict(timestamp=stamp,question=question,run=1,
            ref='TXN-104829')).encode(),{'Content-Type':'application/json','Origin':BASE})
        payload=json.load(http.urlopen(req,timeout=210))
        if not payload['revision']:
            raise RuntimeError('Search unavailable')
        hits=[f"{r['doc']}:{r['part']}" for r in payload['hits']]
        cited=[]
        for claim in payload.get('claims',[]):
            for key in claim['sources']:
                if key.startswith('guide'):
                    passage=payload['evidence'][key]
                    cited.append(passage.split(' ')[0]+':'+passage.split('§')[1].split(' ')[0])
        results.append(dict(inputs=dict(question=question),outputs=dict(ranked=hits,cited=cited,
            claims=payload.get('claims',[])),expectations=dict(target=target)))
        print(target,hits,cited,flush=True)
    report={'revision':payload['revision'],'examples':results}
    for name,data,scorers in [('retrieval',results,[first_hit,top_three]),('answers',results[:6],[guide_cited])]:
        ev=mlflow.genai.evaluate(data=data,scorers=scorers)
        report[name]=ev.metrics
        print(name,ev.metrics)
    target=Path(__file__).with_name('evaluation.json')
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,indent=2)+'\n')
    tmp.replace(target)


if __name__=='__main__':
    main()
