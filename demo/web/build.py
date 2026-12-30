"""Packages the demo as static files that run in a web browser.

    python3 demo/web/build.py OUTPUT_FOLDER
"""
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from server import ASSETS, ROOT, page  # noqa: E402

REPO = 'https://github.com/sidbhaumik/postingtrail'
MODULES = ('agent', 'copilot', 'engine', 'executive', 'grounding', 'knowledge', 'operations', 'scale_metrics',
           'settlement', 'timeline')
DATA = ('engine.sql', 'platform_metrics.sql', 'snapshot.sql', 'policies.js')


def files():
    app = ROOT / 'prototype'
    return [ROOT / 'demo' / n for n in ('server.py', 'cases.py', 'responses.json')] + [HERE / 'browser.py'] + \
        [app / f'{n}.py' for n in MODULES] + [app / n for n in DATA] + sorted((app / 'documents').glob('*.md'))


def build(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    html = page().decode()
    icon = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Cpath d='M32 4 60 32 32 60 4 32Z' fill='%23102339'/%3E%3Cpath d='M32 18 46 32 32 46 18 32Z' fill='%2368ead6'/%3E%3C/svg%3E"
    for old, new in [('<title>', f'<link rel=icon href="{icon}"><meta name=description content="Investigate a synthetic card payment in your browser. Nothing to install."><title>'),
                     ('Offline demo · Saved synthetic data', f'Browser demo · Synthetic data · <a style="color:#08685f" href="{REPO}">View the code</a>'),
                     ('<script src="demo.js">', '<script src="web.js"></script><script src="demo.js">')]:
        if html.count(old) != 1:
            raise RuntimeError('The page changed. Update build() in demo/web/build.py.')
        html = html.replace(old, new)
    (out / 'index.html').write_text(html)
    for name, folder in {**ASSETS, 'web.js': HERE, 'worker.js': HERE}.items():
        (out / name).write_bytes((folder / name).read_bytes())
    with zipfile.ZipFile(out / 'app.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for file in files():
            # A fixed date keeps the output the same until the content changes.
            archive.writestr(zipfile.ZipInfo(file.relative_to(ROOT).as_posix(), (2026, 1, 1, 0, 0, 0)), file.read_bytes(),
                             zipfile.ZIP_DEFLATED)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(sys.argv[1])
