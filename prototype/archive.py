"""Read the fixed 90-day Databricks benchmark. Only workflow state lives locally."""
import json
from datetime import date
from threading import Lock
from psycopg.types.json import Jsonb
from operations import Conflict
from knowledge import sql
from copilot import add_guides, explain

DEFAULT = dict(split=True, combined=True, repost=True)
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


SOURCE = """WITH decisions AS (
    SELECT *, IF((outcome='split' AND :split='off')
              OR (outcome='combined' AND :combined='off')
              OR (outcome='repost' AND :repost='off'),'rule_review',outcome) AS decision
    FROM workspace.reconiq.scale_gold)
"""
DETAIL = SOURCE + "SELECT to_json(struct(*)) FROM decisions WHERE purchase_ref=:ref"
SYNC = SOURCE + """SELECT to_json(struct(*)) FROM decisions
    WHERE outcome <> 'exact' AND EXISTS (
        SELECT 1 FROM workspace.reconiq.scale_gold
        HAVING count(*)=108090 AND count(DISTINCT purchase_ref)=108090
           AND count(DISTINCT business_date)=90 AND count_if(outcome='exact')=107270
    ) ORDER BY purchase_ref"""
FILTERED = SOURCE + """, filtered AS (
    SELECT * FROM decisions
    WHERE business_date BETWEEN CAST(:start AS DATE) AND CAST(:end AS DATE)
      AND (:q='' OR contains(purchase_ref,:q) OR CAST(account_id AS STRING)=:q
           OR CAST(merchant_id AS STRING)=:q)
      AND (:state='' OR decision=:state OR (:state='exceptions' AND
           decision NOT IN ('exact','split','combined','repost'))))
"""
SUMMARY = FILTERED + """SELECT business_date,decision,count(*),
    sum(cleared),sum(posted),sum(abs(cleared-posted)),
    count_if(decision NOT IN ('exact','split','combined','repost'))
    FROM filtered GROUP BY business_date,decision ORDER BY 1,2"""
LIST = FILTERED + """SELECT purchase_ref,business_date,merchant_id,
    cleared,posted,decision,count(*) OVER () FROM filtered
    ORDER BY business_date DESC,purchase_ref LIMIT 25 OFFSET CAST(:skip AS INT)"""


def filters(req):
    start=date.fromisoformat(req.get('start') or '0001-01-01')
    end=date.fromisoformat(req.get('end') or '9999-12-31')
    if start>end:
        raise ValueError('Check date range')
    return dict(start=start.isoformat(),end=end.isoformat(),
                q=req.get('q','').strip().upper(),state=req.get('state') or '')


def incomplete_evidence(row,version,guides):
    # Gold sums an empty side to zero. That total is not an observed event.
    missing=row['outcome']=='missing'
    present,absent=('clearing','posting') if missing else ('posting','clearing')
    amount=row['cleared' if missing else 'posted']
    description=(f"The {present} total is ${amount/100:.2f} USD. "
                 f"No linked {absent} record appears in this snapshot.")
    limits="Feed completeness and cutoff status are unknown. Customer impact is unconfirmed."
    facts={present:description+' Events in cents '+json.dumps(row['evidence']),
           'control':f"{row['purchase_ref']} · {row['business_date']} · v{version} {row['decision']}. {limits}"}
    add_guides(facts,guides)
    return dict(model='Evidence summary',state='record-based',evidence=facts,
                claims=[dict(text=description,sources=[present]),dict(text=limits,sources=['control'])])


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

    def rows(self,statement,**params):
        return [json.loads(r[0]) for r in self.query(statement,**params)]

    def action(self,req,user):
        op=req['op']
        with self.lock:
            version,settings=rules(self.desk,user,req)
            flags={k:'on' if settings[k] else 'off' for k in DEFAULT}
            if self.desk and version!=self.synced:
                rows=self.rows(SYNC,**flags)
                groups=[group(r) for r in rows]
                if len(groups)!=NONEXACT or len({g['ref'] for g in groups})!=NONEXACT:
                    raise RuntimeError('Unexpected benchmark coverage')
                self.desk.perform('system',dict(op='import',source='scale'),
                    dict(scenario='warehouse',run=version,rule_id=f'S90-v{version}',groups=groups))
                self.synced=version
        data=dict(version=version,settings=settings,user=user,queue=bool(self.desk))
        if op in ('detail','ask'):
            row,=self.rows(DETAIL,ref=req['ref'],**flags)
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
                if row['outcome'] in ('missing','unlinked'):
                    data['answer']=incomplete_evidence(row,version,guides)
                    return data
                facts={'control':f"{row['purchase_ref']} on {row['business_date']} · Gold {row['outcome']} · v{version} {row['decision']} · feed completeness unknown. No controlling policy assigned.",
                       'posting':f"Cleared ${row['cleared']/100:.2f} · posted ${row['posted']/100:.2f} USD. Signed event amounts in cents "+json.dumps(row['evidence'])}
                data['answer']=explain(self.args.profile,question,facts,guides)
            return data
        params=dict(filters(req),**flags)
        if op=='summary':
            data['series']=self.query(SUMMARY,**params)
        elif op in ('list','save'):
            page=req.get('page',0)
            if type(page)!=int or not 0<=page<=5000:
                raise ValueError('Invalid page')
            data['rows']=self.query(LIST,skip=str(page*PAGE),**params)
        else:
            raise ValueError('Unknown action')
        return data
