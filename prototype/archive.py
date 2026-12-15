"""Read the fixed 90-day Databricks benchmark. Only workflow state lives locally."""
import json
from datetime import date
from threading import Lock
from psycopg.types.json import Jsonb
from operations import Conflict
from knowledge import sql
from copilot import explain

TABLE = 'workspace.reconiq.scale_gold'
DEFAULT = dict(split=True, combined=True, repost=True)
MATCH = "decision IN ('exact','split','combined','repost')"
PAGE = 25
# The immutable replay has 550 exceptions and 90 each of split, combined and repost.
NONEXACT = 550 + 3 * 90


def rules(desk, user, req):
    if not desk:
        return 1, DEFAULT
    with desk.connection() as db:
        db.execute('SELECT pg_advisory_xact_lock(7491882)')
        db.execute("""CREATE TABLE IF NOT EXISTS rq_archive_rules(
            version int PRIMARY KEY, settings jsonb NOT NULL, actor text,
            saved_at timestamptz DEFAULT now())""")
        db.execute("INSERT INTO rq_archive_rules VALUES (1,%s,'system') ON CONFLICT DO NOTHING",
                   (Jsonb(DEFAULT),))
        version, settings = db.execute(
            'SELECT version,settings FROM rq_archive_rules ORDER BY version DESC LIMIT 1').fetchone()
        if req['op']=='save':
            if user!='checker':
                raise PermissionError('Checker access required.')
            if req['version']!=version:
                raise Conflict('Rules changed. Reload before saving.')
            new=req['settings']
            if new.keys()!=DEFAULT.keys() or any(type(v)!=bool for v in new.values()):
                raise ValueError('Invalid rules')
            if new!=settings:
                version+=1
                settings=new
                db.execute('INSERT INTO rq_archive_rules VALUES (%s,%s,%s)',
                           (version,Jsonb(settings),user))
        return version,settings


def source(settings):
    disabled=[f"'{k}'" for k in DEFAULT if not settings[k]]
    decision="outcome"
    if disabled:
        decision=f"IF(outcome IN ({','.join(disabled)}),'rule_review',outcome)"
    return f"(SELECT *, {decision} AS decision FROM {TABLE}) g"


def filters(req):
    params={}
    parts=['true']
    for key,operator in [('start','>='),('end','<=')]:
        if req.get(key):
            params[key]=date.fromisoformat(req[key]).isoformat()
            parts.append(f'business_date {operator} CAST(:{key} AS DATE)')
    if params.get('start','')>params.get('end','9999'):
        raise ValueError('Check date range')
    q=req.get('q','').strip().upper()
    if q:
        params['q']=q
        parts.append("""(contains(purchase_ref,:q) OR CAST(account_id AS STRING)=:q
                      OR CAST(merchant_id AS STRING)=:q)""")
    state=req.get('state')
    if state=='exceptions':
        parts.append('NOT '+MATCH)
    elif state:
        parts.append('decision=:state')
        params['state']=state
    return ' AND '.join(parts), params


def group(row):
    return dict(ref='S90:'+row['purchase_ref'],batch=row['business_date'],
                priority=1 if abs(row['cleared']-row['posted'])>=50000 else 2,
                cleared=row['cleared'],posted=row['posted'],result=row['decision'],
                matched=row['decision'] in DEFAULT,
                clearing=[dict(clearing_id=e['eid']) for e in row['evidence'] if e['side']=='C'],
                posting=[dict(posting_id=e['eid']) for e in row['evidence'] if e['side']=='P'])


class Archive:
    def __init__(self,args,desk,workspace):
        self.args,self.desk,self.workspace=args,desk,workspace
        self.lock=Lock()
        self.synced=None

    def query(self,statement,**params):
        return sql(self.args.profile,self.args.warehouse,statement,**params)

    def rows(self,src,where,**params):
        return [json.loads(r[0]) for r in self.query(
            f'SELECT to_json(struct(*)) FROM {src} WHERE {where}',**params)]

    def action(self,req,user):
        op=req['op']
        with self.lock:
            version,settings=rules(self.desk,user,req)
            src=source(settings)
            if self.desk and version!=self.synced:
                rows=self.rows(src, f"""outcome <> 'exact' AND EXISTS (
                    SELECT 1 FROM {TABLE}
                    HAVING count(*)=108090 AND count(DISTINCT purchase_ref)=108090
                       AND count(DISTINCT business_date)=90 AND count_if(outcome='exact')=107270
                ) ORDER BY purchase_ref""")
                groups=[group(r) for r in rows]
                if len(groups)!=NONEXACT or len({g['ref'] for g in groups})!=NONEXACT:
                    raise RuntimeError('Unexpected benchmark coverage')
                self.desk.perform('system',dict(op='import',source='scale'),
                    dict(scenario='warehouse',run=version,rule_id=f'S90-v{version}',groups=groups))
                self.synced=version
        data=dict(version=version,settings=settings,user=user,queue=bool(self.desk))
        if op in ('detail','ask'):
            row,=self.rows(src,'purchase_ref=:ref',ref=req['ref'])
            data.update(row=row)
            if op=='ask':
                question=req['question'].strip()
                if not 0<len(question)<=600:
                    raise ValueError('Check question length')
                try:
                    guides=self.workspace.library().search(question,row['business_date'])
                except Exception:
                    guides=[]
                    data['offline']=True
                facts={'control':f"{row['purchase_ref']} on {row['business_date']} · Gold {row['outcome']} · v{version} {row['decision']} · feed completeness unknown. No controlling policy assigned.",
                       'posting':f"Cleared ${row['cleared']/100:.2f} · posted ${row['posted']/100:.2f} USD. Signed event amounts in cents "+json.dumps(row['evidence'])}
                data['answer']=explain(self.args.profile,question,facts,guides)
            return data
        where,params=filters(req)
        if op=='summary':
            data['series']=self.query(f"""SELECT business_date,decision,count(*),
                sum(cleared),sum(posted),sum(abs(cleared-posted)),count_if(NOT {MATCH})
                FROM {src} WHERE {where} GROUP BY business_date,decision ORDER BY 1,2""",**params)
        elif op in ('list','save'):
            page=req.get('page',0)
            if type(page)!=int or not 0<=page<=5000:
                raise ValueError('Invalid page')
            data['rows']=self.query(f"""SELECT purchase_ref,business_date,merchant_id,
                cleared,posted,decision,count(*) OVER () FROM {src} WHERE {where}
                ORDER BY business_date DESC,purchase_ref LIMIT {PAGE} OFFSET {page*PAGE}""",**params)
        else:
            raise ValueError('Unknown action')
        return data
