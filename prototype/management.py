"""Single-process demo publisher. Local metadata commits only after Delta verification."""
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock, Thread
import json
import re
import subprocess
import sys

from knowledge import Library, chunks, corpus, ingest, release

ROOT = Path(__file__).resolve().parent
LOCKED = {'OPS-101','DATA-204','OPS-203','OPS-205','OPS-206','OPS-201'}


def preview(req, rows):
    code = req['doc'].strip().upper()
    if not re.fullmatch('[A-Z]{2,12}-[0-9]{1,8}',code) or code in LOCKED:
        raise ValueError('Use a supplemental document ID such as TEAM-401.')
    day = date.fromisoformat(req['effective']).isoformat()
    previous = [r for r in rows if r['doc']==code]
    if previous and day<=max(r['effective'] for r in previous):
        raise ValueError('Choose a date later than the last version.')
    version = 'v'+str(1+len({r['version'] for r in previous}))
    text=req['text'].replace('\r\n','\n').strip()
    if not text or len(text.encode())>32768 or '\x00' in text:
        raise ValueError('Use a UTF-8 document up to 32 KiB.')
    if req['format']=='txt':
        lines=text.splitlines()
        text='# '+lines[0]+'\n## Guidance\n'+'\n'.join(lines[1:])
    elif req['format']!='md':
        raise ValueError('Use Markdown or plain text.')
    parts=list(chunks(text))
    if not parts or any(not t or len(t)>180 or len(h)>180 or len(b)>3000 for t,h,b in parts):
        raise ValueError('Check the document title, headings and passage lengths.')
    if len(rows)+len(parts)>100:
        raise ValueError('The demo supports up to 100 indexed passages including history.')
    return [dict(doc=code,version=version,effective=day,part=i,title=t,heading=h,body=b)
            for i,(t,h,b) in enumerate(parts,1)]


class Workspace:
    def __init__(self,args,folder=ROOT/'.knowledge'):
        self.args=args
        folder.mkdir(exist_ok=True,mode=0o700)
        self.file=folder/'state.json'
        self.lock=RLock()
        self.index=None
        self.state=json.loads(self.file.read_text()) if self.file.exists() else dict(rows=corpus(),jobs=[])
        if self.busy():
            self.update('Interrupted · retry',True)

    def save(self):
        temp=self.file.with_suffix('.tmp')
        temp.write_text(json.dumps(self.state))
        temp.replace(self.file)

    def busy(self):
        return bool(self.state['jobs'] and not self.state['jobs'][0]['done'])

    def update(self,status,done=False):
        with self.lock:
            self.state['jobs'][0].update(status=status,done=done)
            self.save()

    def library(self):
        with self.lock:
            if self.index is None:
                self.index=Library(self.args.profile,self.args.warehouse,self.state['rows'])
            return self.index

    def info(self):
        with self.lock:
            report=ROOT/'evaluation.json'
            return dict(**self.state,revision=release(self.state['rows']),locked=sorted(LOCKED),
                        editor=self.args.manage,report=json.loads(report.read_text()) if report.exists() else None)

    def action(self,req):
        op=req['op']
        if op=='search':
            q=req['question'].strip()
            if not 0<len(q)<=600:
                raise ValueError('Enter a question up to 600 characters.')
            return dict(hits=self.library().search(q,req['day'],k=5))
        with self.lock:
            if not self.args.manage:
                raise ValueError('Start the server with --manage to edit.')
            if self.busy():
                raise ValueError('Another job is running.')
            rows=self.state['rows']
            if req['revision']!=release(rows):
                raise ValueError('Library changed. Refresh and review again.')
            if op=='evaluate':
                label='MLflow evaluation'
                additions=[]
            else:
                additions=preview(req,rows)
                if op=='preview':
                    return dict(parts=additions,digest=release(additions))
                if op!='publish' or req['digest']!=release(additions):
                    raise ValueError('Preview the current file before publication.')
                label=additions[0]['doc']+' · '+additions[0]['version']
            self.state['jobs'].insert(0,dict(label=label,started=datetime.now(timezone.utc).isoformat(),
                                             status='Queued',done=False))
            self.save()
            Thread(target=self.run,args=(additions,),daemon=True).start()
            return dict(started=True)

    def run(self,additions):
        try:
            if not additions:
                self.update('Evaluating 12 questions')
                subprocess.run([sys.executable,str(ROOT/'evaluate.py')],check=True,timeout=900)
                self.update('Evaluated',True)
                return
            self.update('Preparing revision')
            rows=self.state['rows']+additions
            index=ingest(self.args.profile,self.args.warehouse,rows,self.update)
            with self.lock:
                previous=self.state['rows']
                self.state['rows']=rows
                try:
                    self.update('Published',True)
                except Exception:
                    self.state['rows']=previous
                    raise
                self.index=index
        except Exception as error:
            print('Knowledge job failed',type(error).__name__,flush=True)
            self.update('Failed · check server and retry',True)
