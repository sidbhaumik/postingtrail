"""Create a fresh allowlisted deployment tree. Never sync the working directory."""
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parent
FILES="""archive.py archive.js copilot.py engine.py engine.js engine.sql executive.py executive.js
knowledge.py operations.py panel.js policies.js scale.js scale_metrics.py platform_metrics.sql
snapshot.sql documents/CTL-302.md documents/EVD-301.md documents/REV-303.md""".split()


def stage(dest):
    dest.mkdir(mode=0o700)
    src=ROOT.parent/'prototype'
    for folder,names in [(ROOT,['app.py','app.yaml','requirements.txt','workspace.js']),(src,FILES)]:
        for name in names:
            target=dest/name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(folder/name,target)
    html=(src/'index.html').read_text().replace('governance.js','workspace.js')
    for name in ['operations.js','manage.js']:
        html=html.replace(f'<script src="{name}"></script>','')
    html=html.replace('Synthetic issuer demo','Workspace · Read only')
    (dest/'index.html').write_text(html)


if __name__=='__main__':
    stage(Path(sys.argv[1]))
