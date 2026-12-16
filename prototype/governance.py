"""Request metadata only. Never record payloads, raw URLs, role keys or errors."""
from uuid import uuid4

ACTIONS = {
    'cases': {'list','assign','approve','return','escalate','import','submit','note'},
    'archive': {'list','ask','detail','summary','save'},
    'knowledge': {'read','search','preview','submit','approve','reject','evaluate'},
}
DDL = """
CREATE TABLE IF NOT EXISTS rq_access_events(
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id uuid NOT NULL, occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor text NOT NULL, resource text NOT NULL, action text NOT NULL,
    status int NOT NULL, UNIQUE(request_id,status));
CREATE OR REPLACE TRIGGER rq_access_guard BEFORE UPDATE OR DELETE OR TRUNCATE
ON rq_access_events FOR EACH STATEMENT EXECUTE FUNCTION rq_no_edits();
"""


def identity(headers,desk,workspace):
    ops=desk.keys.get(headers.get('X-Ops-Key'),'reader') if desk else 'reader'
    policy=workspace.role(headers.get('X-Reconiq-Key'))
    return dict(operations=ops,knowledge=policy,audit=bool(desk),canReview=ops=='checker')


class Audit:
    def __init__(self,connection):
        self.connection=connection
        with connection() as db:
            db.execute(DDL)

    def record(self,event,status):
        with self.connection() as db:
            db.execute("""INSERT INTO rq_access_events(request_id,actor,resource,action,status)
                          VALUES (%s,%s,%s,%s,%s)""",(*event,status))

    def start(self,roles,resource,operation):
        actor=roles['knowledge' if resource=='knowledge' else 'operations']
        action='read'
        if resource in ACTIONS:
            action=operation if isinstance(operation,str) and operation in ACTIONS[resource] else 'unknown'
        event=(uuid4(),actor,resource,action)
        self.record(event,0)
        return event

    def recent(self,roles,before=None):
        if roles['operations']!='checker':
            raise PermissionError('Checker access required.')
        if before is not None and (type(before)!=int or not 0<before<2**63):
            raise ValueError('Invalid cursor')
        with self.connection() as db:
            rows=db.execute("""SELECT a.id,a.occurred_at,a.actor,a.resource,a.action,b.status
                FROM rq_access_events a LEFT JOIN rq_access_events b
                ON a.request_id=b.request_id AND b.status<>0
                WHERE a.status=0 AND a.id<%s ORDER BY a.id DESC LIMIT 51""",
                (before or 2**63-1,)).fetchall()
        return dict(events=[dict(id=i,time=t.isoformat(),actor=u,resource=r,action=a,status=s)
                            for i,t,u,r,a,s in rows[:50]],
                    cursor=rows[49][0] if len(rows)>50 else None)
