"""Content-free inference telemetry and caller-owned response feedback."""
from contextlib import contextmanager
from uuid import UUID
from psycopg.types.json import Jsonb

DDL="""
CREATE TABLE IF NOT EXISTS ai_response(
    request_id uuid PRIMARY KEY, recorded_at timestamptz NOT NULL DEFAULT now(),
    surface text NOT NULL, outcome text NOT NULL, latency_ms int NOT NULL,
    model text NOT NULL, prompt text NOT NULL, checks jsonb NOT NULL);
CREATE INDEX IF NOT EXISTS ai_recent ON ai_response(recorded_at DESC);
CREATE TABLE IF NOT EXISTS ai_rating(
    request_id uuid PRIMARY KEY REFERENCES ai_response(request_id),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    rating text NOT NULL CHECK (rating IN ('helpful','incorrect','citation','unclear')));
CREATE OR REPLACE TRIGGER ai_response_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON ai_response FOR EACH STATEMENT EXECUTE FUNCTION prevent_edits();
CREATE OR REPLACE TRIGGER ai_rating_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON ai_rating FOR EACH STATEMENT EXECUTE FUNCTION prevent_edits();
"""


@contextmanager
def connection(store):
    with store.connection() as db:
        db.execute("SELECT set_config('search_path',quote_ident(%s),true)",(store.schema,))
        yield db


def surface(action,body):
    if action=='investigate':
        return 'Investigation agent' if body.get('agent') is True else 'Investigation'
    if action=='archive' and body.get('op')=='ask':
        return 'History'
    if action=='cases' and body.get('op')=='brief':
        return 'Case brief'
    if action=='executive' and body.get('brief') is True:
        return 'Executive'


def record(store,rid,label,result,stats,elapsed):
    ok=isinstance(result,dict)
    answer=(result.get('answer') or result.get('brief') or result) if ok else {}
    if not isinstance(answer,dict) or answer.get('state')=='record-based':
        return
    claims=answer.get('claims',[])
    state=answer.get('state','generated' if claims else 'fallback') if ok else 'error'
    stats.update(claims=len(claims),citations=sum(len(c['sources']) for c in claims),
                 policy=sum(any(k=='policy' or k.startswith('guide') for k in c['sources']) for c in claims))
    if answer.get('semantic'):
        stats['semantic']=answer['semantic']
    model=stats.pop('model','—')
    prompt=stats.pop('prompt','—')
    with connection(store) as db:
        db.execute("""INSERT INTO ai_response(request_id,surface,outcome,latency_ms,model,prompt,checks)
                      VALUES (%s,%s,%s,%s,%s,%s,%s)""",(rid,label,state,elapsed,model,prompt,Jsonb(stats)))
    if claims:
        answer['responseId']=str(rid)


def rate(store,user,body):
    rid=UUID(str(body.get('responseId')))
    rating=body.get('rating')
    if rating not in ('helpful','incorrect','citation','unclear'):
        raise ValueError()
    with connection(store) as db:
        saved=db.execute("""INSERT INTO ai_rating(request_id,rating)
            SELECT r.request_id,%s FROM ai_response r JOIN activity a USING(request_id)
            WHERE r.request_id=%s AND r.outcome='generated' AND a.actor=%s AND a.status=200
            ON CONFLICT DO NOTHING RETURNING rating""",(rating,rid,user)).fetchone()
        if not saved:
            raise PermissionError()
    return dict(saved=True)


def summary(store):
    with connection(store) as db:
        rows=db.execute("""SELECT surface,model,prompt,count(*),
              count(*) FILTER(WHERE outcome='generated'),
              count(*) FILTER(WHERE outcome='fallback'),
              count(*) FILTER(WHERE outcome='insufficient'),
              count(*) FILTER(WHERE outcome='error'),
              percentile_disc(0.95) WITHIN GROUP(ORDER BY latency_ms),
              sum((checks->>'calls')::int),sum((checks->>'rejected')::int),
              sum((checks->>'claims')::int),sum((checks->>'policy')::int),
              count(rating),count(*) FILTER(WHERE rating='helpful'),
              count(*) FILTER(WHERE rating='incorrect'),count(*) FILTER(WHERE rating='citation'),
              count(*) FILTER(WHERE rating='unclear')
            FROM ai_response LEFT JOIN ai_rating USING(request_id)
            WHERE ai_response.recorded_at>=now()-interval '30 days'
            GROUP BY surface,model,prompt ORDER BY 4 DESC,surface""").fetchall()
        verdicts=db.execute("""SELECT checks->'semantic'->>'rubric',
              checks->'semantic'->'models',item->>'status',count(*)
            FROM ai_response CROSS JOIN LATERAL
              jsonb_array_elements(checks->'semantic'->'decisions') AS item
            WHERE recorded_at>=now()-interval '30 days'
            GROUP BY 1,2,3 ORDER BY 1,3""").fetchall()
    keys='surface model prompt requests generated fallback insufficient errors p95 calls rejected claims policy ratings helpful incorrect citation unclear'.split()
    return dict(rows=[dict(zip(keys,r)) for r in rows],
                judgments=[dict(rubric=r,models=m,status=s,count=n) for r,m,s,n in verdicts])


DDL+="""
CREATE TABLE IF NOT EXISTS ai_trial(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, created timestamptz DEFAULT now(),
 actor text NOT NULL, dataset text NOT NULL, example int NOT NULL, snapshot jsonb NOT NULL,
 result jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS ai_review(
 trial bigint REFERENCES ai_trial(id), step text CHECK(step IN ('review','resolve')),
 actor text NOT NULL, created timestamptz DEFAULT now(), label text NOT NULL, reason text NOT NULL,
 PRIMARY KEY(trial,step));
CREATE OR REPLACE TRIGGER ai_trial_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON ai_trial FOR EACH STATEMENT EXECUTE FUNCTION prevent_edits();
CREATE OR REPLACE TRIGGER ai_review_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON ai_review FOR EACH STATEMENT EXECUTE FUNCTION prevent_edits();
"""


def risk(store,user,role,body,bank,version,evaluate):
    action=body.get('action','report')
    if role not in ('analyst','checker'):
        raise PermissionError()
    if action=='run':
        if role!='analyst':
            raise PermissionError()
        key=body['example']
        if type(key)!=int or not 1<=key<=len(bank):
            raise ValueError()
        example=bank[key-1]
        if body['dataset']!=version:
            raise ValueError()
        result=evaluate(dict(evidence={'source':example['evidence']},
                             claims=[dict(text=example['claim'],sources=['source'])]))
        with connection(store) as db:
            trial=db.execute("""INSERT INTO ai_trial(actor,dataset,example,snapshot,result)
                VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                (user,version,key,Jsonb(example),Jsonb(result))).fetchone()[0]
        return dict(id=trial,result=result)
    if action in ('review','resolve'):
        reason=body['reason'].strip()
        label=body['label']
        if role!='checker':
            raise PermissionError()
        if label not in ('supported','unsupported','contradicted') or not 8<=len(reason)<=400:
            raise ValueError()
        with connection(store) as db:
            saved=db.execute("""INSERT INTO ai_review(trial,step,actor,label,reason)
                SELECT id,%s,%s,%s,%s FROM ai_trial t WHERE id=%s AND actor<>%s
                AND (%s='review' OR EXISTS(SELECT FROM ai_review r WHERE r.trial=t.id
                     AND r.step='review' AND r.label=%s))
                ON CONFLICT DO NOTHING RETURNING trial""",
                (action,user,label,reason,int(body['id']),user,action,label)).fetchone()
            if not saved:
                raise PermissionError()
        return dict(saved=True)
    if action!='report':
        raise ValueError()
    with connection(store) as db:
        trials=db.execute("""SELECT id,created::text,actor,dataset,snapshot,result,
            (SELECT jsonb_object_agg(step,to_jsonb(r)) FROM ai_review r WHERE trial=t.id)
            FROM ai_trial t ORDER BY id DESC""").fetchall()
        trends=db.execute("""SELECT (recorded_at AT TIME ZONE 'UTC')::date::text,model,prompt,
            item->>'status',count(*) FROM ai_response CROSS JOIN LATERAL
            jsonb_array_elements(checks->'semantic'->'decisions') item
            WHERE recorded_at>=now()-interval '30 days' GROUP BY 1,2,3,4 ORDER BY 1 DESC,2,3""").fetchall()
    return dict(dataset=version,bank=bank,role=role,
        trials=[dict(id=i,time=t,actor=a,dataset=v,example=x,result=y,history=h or {},
                     canReview=role=='checker' and a!=user) for i,t,a,v,x,y,h in trials],
        trends=[dict(day=d,model=m,prompt=p,status=s,count=n) for d,m,p,s,n in trends])


DDL+="""
CREATE TABLE IF NOT EXISTS ai_retest(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, created timestamptz NOT NULL DEFAULT now(),
 actor text NOT NULL, dataset text NOT NULL, example int NOT NULL, result jsonb NOT NULL);
CREATE OR REPLACE TRIGGER ai_retest_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON ai_retest FOR EACH STATEMENT EXECUTE FUNCTION prevent_edits();
"""


def retest(store,user,role,body,bank,version,rubric,evaluate):
    if role!='analyst':
        raise PermissionError()
    key=body['example']
    if (type(key)!=int or not 1<=key<=len(bank) or body['dataset']!=version
            or body['rubric']!=rubric):
        raise ValueError()
    x=bank[key-1]
    result=evaluate(dict(evidence={'source':x['evidence']},
                         claims=[dict(text=x['claim'],sources=['source'])]))
    if result['rubric']!=rubric:
        raise ValueError()
    with connection(store) as db:
        rid=db.execute("""INSERT INTO ai_retest(actor,dataset,example,result)
            VALUES (%s,%s,%s,%s) RETURNING id""",(user,version,key,Jsonb(result))).fetchone()[0]
    return dict(id=rid,result=result)


def repeats(store,version,rubric,models):
    with connection(store) as db:
        rows=db.execute("""SELECT id,created::text,example,result FROM ai_retest
              WHERE dataset=%s AND result->>'rubric'=%s AND result->'models'=%s
              ORDER BY id DESC LIMIT 100""",(version,rubric,Jsonb(models))).fetchall()
    return [dict(id=i,time=t,example=k,result=r) for i,t,k,r in rows]
