"""Create a fresh allowlisted deployment tree. Never sync the working directory."""
from pathlib import Path
import shutil
import argparse
import re

ROOT=Path(__file__).resolve().parent
FILES="""agent.py agent.js archive.py archive.js benchmark.py calibration.py calibration.json focused.json grounding.py copilot.py engine.py settlement.py engine.js fraud.js timeline.py timeline.js engine.sql executive.py executive.js
knowledge.py operations.py panel.js policies.js scale.js scale_metrics.py platform_metrics.sql
snapshot.sql documents/CTL-302.md documents/EVD-301.md documents/REV-303.md""".split()


def stage(dest, lakebase=None, analysts=(), checkers=()):
    if (analysts or checkers) and (not lakebase or not analysts):
        raise ValueError('Cases require Lakebase and at least one analyst')
    emails=[e.lower() for e in (*analysts,*checkers)]
    if len(set(emails))!=len(emails) or any(not re.fullmatch(r'[a-z0-9._+-]+@[a-z0-9.-]+',e) for e in emails):
        raise ValueError('Use separate workspace emails for each role')
    if lakebase and not re.fullmatch(r'projects/[a-z0-9-]+/branches/[a-z0-9-]+/endpoints/[a-z0-9-]+',lakebase):
        raise ValueError('Expected a Lakebase endpoint resource path')
    dest.mkdir(mode=0o700)
    src=ROOT.parent/'prototype'
    for folder,names in [(ROOT,['app.py','lakebase_store.py','cloud_cases.py','workflow.py','quality.py','app.yaml','requirements.txt','workspace.js']),(src,FILES)]:
        for name in names:
            target=dest/name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(folder/name,target)
    if lakebase:
        with (dest/'app.yaml').open('a') as config:
            config.write('  - name: LAKEBASE_ENDPOINT\n    value: "'+lakebase+'"\n')
            config.write('  - name: RECONIQ_ACTIVITY\n    value: "enabled"\n')
            if analysts:
                config.write('  - name: RECONIQ_ANALYSTS\n    value: "'+','.join(analysts).lower()+'"\n')
                if checkers:
                    config.write('  - name: RECONIQ_CHECKERS\n    value: "'+','.join(checkers).lower()+'"\n')
    if analysts:
        (dest/'operations.js').write_text((ROOT/'rule_editor.js').read_text()+'\n'+(src/'operations.js').read_text())
        with (dest/'workspace.js').open('a') as script:
            script.write('\nwindow.cloudCases=true\n'+(ROOT/'quality.js').read_text()+'\n'+(ROOT/'risk.js').read_text())
    html=(src/'index.html').read_text().replace('governance.js','workspace.js')
    if analysts:
        html=html.replace('<script src="workspace.js">','<script src="agent.js"></script><script src="workspace.js">')
    for name in ['operations.js','manage.js']:
        if name=='operations.js' and analysts:
            continue
        html=html.replace(f'<script src="{name}"></script>','')
    html=html.replace('Synthetic issuer demo','Workspace · Case operations' if analysts else 'Workspace · Read only')
    (dest/'index.html').write_text(html)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('dest',type=Path)
    parser.add_argument('--lakebase',metavar='ENDPOINT')
    parser.add_argument('--analyst',action='append',default=[])
    parser.add_argument('--checker',action='append',default=[])
    args=parser.parse_args()
    stage(args.dest,args.lakebase,args.analyst,args.checker)
