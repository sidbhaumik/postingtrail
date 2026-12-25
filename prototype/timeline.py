"""Read every decision recorded for one purchase by the corrections pipeline. See corrections/README.md."""
import json
import re

from knowledge import sql

TABLE='workspace.reconiq.corrections_replay_results'
QUERY=f"""SELECT to_json(struct(batch_id,account_id,outcome,cause,cleared,posted,
    transform(clearing,x -> x.id) AS clearing_ids,
    transform(posting,x -> struct(x.id,x.revision,x.cents)) AS postings,
    unix_millis(known_from) AS known_from,unix_millis(known_to) AS known_to))
    FROM {TABLE} WHERE purchase_ref=:ref ORDER BY known_from,known_to NULLS LAST LIMIT 101"""


def timeline(args,req):
    ref=req['ref']
    if not isinstance(ref,str) or not re.fullmatch(r'TXN-[0-9]{1,12}',ref):
        raise ValueError('Invalid reference')
    try:
        rows=[json.loads(r[0]) for r in sql(args.profile,args.warehouse,QUERY,ref=ref)]
    except RuntimeError as exc:
        # The pipeline is optional. Without its tables the rest of the page still works.
        if 'TABLE_OR_VIEW_NOT_FOUND' in str(exc):
            return dict(ref=ref,ready=False,versions=[])
        raise
    if len(rows)>100 or len({(r['batch_id'],r['account_id']) for r in rows})>1:
        raise RuntimeError('Ambiguous history')
    for old,new in zip(rows,rows[1:]):
        if old.get('known_to')!=new['known_from']:
            raise RuntimeError('History has a gap or overlap')
    return dict(ref=ref,ready=True,versions=rows)
