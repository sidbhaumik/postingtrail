"""Local demo only. Create private files before writing any credential bytes."""
import os
import secrets
from tempfile import NamedTemporaryFile


def private_write(path,text):
    with NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as tmp:
        tmp.write(text)
    os.replace(tmp.name,path)


def provision(folder,name,rotate=False):
    folder.mkdir(mode=0o700,exist_ok=True)
    folder.chmod(0o700)
    path=folder/(name+'.key')
    if path.is_symlink():
        raise ValueError('Refusing linked key')
    if rotate or not path.exists():
        private_write(path,secrets.token_urlsafe(32))
    path.chmod(0o600)
    key=path.read_text().strip()
    if len(key)<32:
        raise ValueError('Invalid local key')
    if name!='postgres':
        fragment='access' if name in ('author','reviewer') else 'ops'
        private_write(folder/(name+'.html'),
            f'<!doctype html><meta name="referrer" content="no-referrer"><a href="http://127.0.0.1:8765/#{fragment}={key}">Open PostingTrail as {name.title()}</a>')
    return key
