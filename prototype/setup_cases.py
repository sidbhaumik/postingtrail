"""Provision local demo secrets once. Never write credentials into Git."""
from pathlib import Path
import secrets

folder=Path(__file__).resolve().parent/'.knowledge'
folder.mkdir(mode=0o700,exist_ok=True)
for name in ('postgres','jordan','maya','checker'):
    path=folder/(name+'.key')
    if not path.exists():
        path.write_text(secrets.token_urlsafe(32))
    path.chmod(0o600)
    if name!='postgres':
        launcher=folder/(name+'.html')
        launcher.write_text(f'<!doctype html><meta name="referrer" content="no-referrer"><a href="http://127.0.0.1:8765/#ops={path.read_text().strip()}">Open Reconiq as {name.title()}</a>')
        launcher.chmod(0o600)
