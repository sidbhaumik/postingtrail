"""Read-only validation and phase benchmark. No deployment or compute mutation."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'prototype'))
from knowledge import sql


def audit(profile,warehouse,job_run):
    def query(statement,**params):
        return sql(profile,warehouse,statement,**params)

    [(raw,unique,valid,bad,days,groups,matched,missing,orphan,spikes,cleared,posted,_)]=query(
        (ROOT/'verify.sql').read_text())
    rows=query("""SELECT to_json(struct(r.*)) FROM workspace.reconiq.scale_runs r
                  WHERE job_run=:job_run ORDER BY recorded_at""",job_run=job_run)
    phases=[json.loads(record) for record, in rows]
    if [p['phase'] for p in phases]!=['history','increment','retry']:
        raise ValueError('Expected a completed verification run')
    for key in ('events','quarantined','matched','groups_n','clearing_cents','posting_cents'):
        if phases[1][key]!=phases[2][key]:
            raise ValueError(f'Unexpected replay change in {key}')
    for key,value in [('events',raw),('quarantined',bad),('matched',matched),('groups_n',groups),
                      ('clearing_cents',cleared),('posting_cents',posted)]:
        if phases[0][key]+phases[1][key]!=int(value):
            raise ValueError(f'Rollup mismatch in {key}')
    return dict(events=int(raw),unique=int(unique),valid=int(valid),quarantined=int(bad),
                days=int(days),groups=int(groups),matched=int(matched),missing=int(missing),
                posting_only=int(orphan),spike_days=int(spikes),cleared=int(cleared),posted=int(posted),
                phases=phases)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',required=True)
    parser.add_argument('--warehouse',required=True)
    parser.add_argument('--job-run',required=True)
    print(json.dumps(audit(**vars(parser.parse_args())),indent=2))
