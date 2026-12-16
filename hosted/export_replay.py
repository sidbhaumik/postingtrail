"""Export only the known synthetic demo openings and automatic escalations."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'prototype'))
from operations import connect


def export(dest):
    with connect() as db:
        rows=db.execute("SELECT ref,version,data FROM rq_case_events ORDER BY ref,version").fetchall()
    if len(rows)!=10 or len({r[0] for r in rows})!=5:
        raise ValueError('Unexpected local case inventory')
    for ref,v,event in rows:
        if (not re.fullmatch('TXN-1048(29|3[0-3])',ref) or v not in (1,2)
            or event['action']!=('Opened' if v==1 else 'SLA escalation')
            or event['actor'] not in ('jordan','maya','system') or event['evidence']
            or event['note'] not in ('','Routed to checker queue')
            or event['state']['owner'] not in ('jordan','maya')
            or event['state']['run']!=1 or event['state']['status']!='Open'):
            raise ValueError('Only reviewed synthetic events may be staged')
    with (dest/'replay_seed.json').open('x') as out:
        json.dump(rows,out)


if __name__=='__main__':
    export(Path(sys.argv[1]))
