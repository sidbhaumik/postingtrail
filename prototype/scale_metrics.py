"""Read-only aggregates for the separate 90-day benchmark."""
import json
from pathlib import Path
from knowledge import sql


def summarize(rows):
    result = dict(days=[],runs=[],rejected=[],outcomes=[])
    for kind, raw in rows:
        result[kind].append(json.loads(raw))
    days = result['days']
    days.sort(key=lambda d:d['business_date'])
    result['runs'].sort(key=lambda r:r['recorded_at'],reverse=True)
    if not days:
        raise ValueError('No reconciled days')
    result['outcomes'].sort(key=lambda o:-o['records'])
    result.update(groups=sum(d['groups_n'] for d in days),
                  matched=sum(d['matched'] for d in days),
                  rejected_count=sum(q['records'] for q in result['rejected']))
    return result


def metrics(args):
    query = Path(__file__).with_name('platform_metrics.sql').read_text()
    return summarize(sql(args.profile,args.warehouse,query))
