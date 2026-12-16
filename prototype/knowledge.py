"""Versioned demo corpus. Only the ingestion command writes to Unity Catalog."""
import argparse
import ast
import datetime as dt
import hashlib
import json
import math
import re
import subprocess
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).parent
MODEL = 'databricks-gte-large-en'
TABLE = 'workspace.reconiq.kb_passages_v1'


def api(profile, path, payload=None):
    if callable(profile):
        return profile(path,payload)
    with NamedTemporaryFile(mode='w') as tmp:
        cmd = ['databricks','api','post' if payload else 'get',path,'--profile',profile,'-o','json']
        if payload:
            json.dump(payload,tmp)
            tmp.flush()
            cmd += ['--json','@'+tmp.name]
        return json.loads(subprocess.check_output(cmd, timeout=90))


def sql(profile, warehouse, statement, **params):
    path = '/api/2.0/sql/statements'
    response = api(profile,path,dict(statement=statement,warehouse_id=warehouse,
        parameters=[dict(name=k,value=v,type='STRING') for k,v in params.items()],wait_timeout='30s'))
    deadline = time.monotonic()+150
    while response['status']['state'] in ('PENDING','RUNNING') and time.monotonic()<deadline:
        time.sleep(2)
        response = api(profile,path+'/'+response['statement_id'])
    if response['status']['state']!='SUCCEEDED':
        raise RuntimeError(response['status'])
    if response.get('manifest',{}).get('truncated') or response.get('result',{}).get('next_chunk_index'):
        raise RuntimeError('Corpus exceeds inline limit')
    return response.get('result',{}).get('data_array',[])


def unit(vector):
    norm=math.sqrt(sum(x*x for x in vector))
    if not norm or not math.isfinite(norm):
        raise ValueError('Invalid vector')
    return [x/norm for x in vector]


def embed(profile,texts):
    data=api(profile,f'/serving-endpoints/{MODEL}/invocations',dict(input=texts))['data']
    if len(data)!=len(texts):
        raise ValueError('Incomplete embeddings')
    return [unit(d['embedding']) for d in sorted(data,key=lambda d:d['index'])]


def chunks(markdown,limit=180):
    title,*sections=re.split(r'^## ',markdown.strip(),flags=re.M)
    if not title.startswith('# ') or not sections:
        raise ValueError('Expected Markdown title and sections')
    for section in sections:
        heading,body=section.split('\n',1)
        words=body.split()
        if not words or not heading.strip():
            raise ValueError('Empty section')
        for start in range(0,len(words),limit):
            yield title[2:].strip(),heading.strip(),' '.join(words[start:start+limit])


def corpus():
    original=ast.literal_eval((ROOT/'policies.js').read_text().split('const policies = ',1)[1].strip())
    docs={code:f'# {title}\n## Procedure\n{body}' for code,title,body in original}
    for file in sorted((ROOT/'documents').glob('*.md')):
        if file.stem in docs or not re.fullmatch('[A-Z]+-[0-9]+',file.stem):
            raise ValueError(file)
        docs[file.stem]=file.read_text()
    return [dict(doc=code,part=i,title=t,heading=h,body=b,version='demo-v1',effective='2026-12-01')
            for code,source in docs.items() for i,(t,h,b) in enumerate(chunks(source),1)]


def release(rows):
    return hashlib.sha256(json.dumps([MODEL,rows],sort_keys=True).encode()).hexdigest()


def ingest(profile,warehouse,rows=None,stage=lambda message:None):
    rows=rows or corpus()
    key=release(rows)
    sql(profile,warehouse,"""CREATE TABLE IF NOT EXISTS workspace.reconiq.kb_passages_v1
        (revision STRING, model STRING, passage STRING, embedding ARRAY<FLOAT>) USING DELTA""")
    if not sql(profile,warehouse,'SELECT 1 FROM workspace.reconiq.kb_passages_v1 WHERE revision=:key LIMIT 1',key=key):
        stage("Embedding passages")
        vectors=[]
        for start in range(0,len(rows),12):
            vectors.extend(embed(profile,[f"{r['title']} {r['heading']} {r['body']}" for r in rows[start:start+12]]))
        stage("Writing Delta revision")
        batch=[dict(passage=json.dumps(r),embedding=v) for r,v in zip(rows,vectors,strict=True)]
        sql(profile,warehouse,"""INSERT INTO workspace.reconiq.kb_passages_v1
        SELECT :key,:model,x.passage,x.embedding FROM
        (SELECT explode(from_json(:batch,'ARRAY<STRUCT<passage:STRING,embedding:ARRAY<FLOAT>>>')) x)""",
            key=key,model=MODEL,batch=json.dumps(batch))
    stage("Verifying Delta revision")
    index=Library(profile,warehouse,rows)
    print(key,len(index.rows),'passages verified')
    return index


class Library:
    def __init__(self,profile,warehouse,rows=None):
        rows=rows or corpus()
        self.profile=profile
        self.revision=release(rows)
        data=sql(profile,warehouse,"""SELECT passage,to_json(embedding) FROM workspace.reconiq.kb_passages_v1
            WHERE revision=:key AND model=:model""",key=self.revision,model=MODEL)
        pairs={p:unit(json.loads(v)) for p,v in data}
        self.rows=[json.loads(p) for p in pairs]
        if len(data)!=len(pairs) or set(pairs)!={json.dumps(r) for r in rows}:
            raise ValueError('Incomplete index. Run ingestion.')
        self.vectors=[pairs[json.dumps(row)] for row in self.rows]

    def search(self,question,day,allowed=None,k=3):
        day=dt.date.fromisoformat(day)
        latest={}
        for row in self.rows:
            if dt.date.fromisoformat(row["effective"])<=day:
                latest[row["doc"]]=max(row["effective"],latest.get(row["doc"],""))
        vector=embed(self.profile,[question])[0]
        ranked=[]
        for row,v in zip(self.rows,self.vectors,strict=True):
            if latest.get(row['doc'])!=row['effective'] or (allowed is not None and row['doc'] not in allowed):
                continue
            score=sum(x*y for x,y in zip(v,vector,strict=True))
            ranked.append(dict(row,score=round(score,5)))
        return sorted(ranked,key=lambda r:-r['score'])[:k]


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',required=True)
    parser.add_argument('--warehouse',required=True)
    args=parser.parse_args()
    ingest(args.profile,args.warehouse)
