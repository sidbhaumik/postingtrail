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
        return 'Investigation'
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
