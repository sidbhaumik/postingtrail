"""Single-process demo publisher. Local metadata commits only after Delta verification."""
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock, Thread
import json
import base64
import secrets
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
    if req['format'] in ('pdf','docx'):
        data=base64.b64decode(req.get('binary',''),validate=True)
        result=subprocess.run([sys.executable,str(ROOT/'extract.py'),req['format']],
                              input=data,capture_output=True,timeout=15)
        if result.returncode:
            raise ValueError(result.stderr.decode(errors='replace').splitlines()[-1] if result.stderr else 'Extraction failed.')
        req=dict(req,text=result.stdout.decode(),format='md')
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
        self.state.setdefault('reviews',[])
        self.keys={}
        if args.manage:
            for role in ('author','reviewer'):
                keyfile=folder/(role+'.key')
                if not keyfile.exists():
                    keyfile.write_text(secrets.token_urlsafe(32))
                    keyfile.chmod(0o600)
                key=keyfile.read_text().strip()
                if len(key)<32 or key in self.keys:
                    raise ValueError('Invalid local role key')
                self.keys[key]=role
                launch=folder/(role+'.html')
                launch.write_text(f'<!doctype html><meta name="referrer" content="no-referrer"><a href="http://127.0.0.1:8765/#access={key}">Open Reconiq as {role}</a>')
                launch.chmod(0o600)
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
            if done and self.state['jobs'][0].get('review'):
                review=next(r for r in self.state['reviews'] if r['id']==self.state['jobs'][0]['review'])
                review['status']='Published' if status=='Published' else 'Pending'
            self.save()

    def library(self):
        with self.lock:
            if self.index is None:
                self.index=Library(self.args.profile,self.args.warehouse,self.state['rows'])
            return self.index

    def role(self,key):
        return self.keys.get(key,'reader') if self.args.manage else 'reader'

    def info(self,key=None):
        with self.lock:
            role=self.role(key)
            report=ROOT/'evaluation.json'
            return dict(rows=self.state['rows'],jobs=self.state['jobs'],
                        reviews=self.state['reviews'] if role!='reader' else [],
                        revision=release(self.state['rows']),locked=sorted(LOCKED),role=role,
                        editor=role=='author',report=json.loads(report.read_text()) if report.exists() else None)

    def action(self,req,key=None):
        op=req['op']
        if op=='search':
            q=req['question'].strip()
            if not 0<len(q)<=600:
                raise ValueError('Enter a question up to 600 characters.')
            return dict(hits=self.library().search(q,req['day'],k=5))
        role=self.role(key)
        allowed={'author':{'preview','submit'},'reviewer':{'approve','reject','evaluate'}}
        if op not in allowed.get(role,set()):
            raise PermissionError('This operation requires a different knowledge role.')
        with self.lock:
            if self.busy():
                raise ValueError('Another job is running.')
            rows=self.state['rows']
            if req['revision']!=release(rows):
                raise ValueError('Library changed. Refresh and review again.')
            reviews=self.state['reviews']
            now=datetime.now(timezone.utc).isoformat()
            if op in ('preview','submit'):
                additions=preview(req,rows)
                digest=release(additions)
                if op=='preview':
                    return dict(parts=additions,digest=digest)
                if digest!=req['digest']:
                    raise ValueError('Preview the current file before submission.')
                if any(r['parts'][0]['doc']==additions[0]['doc'] and r['status']=='Pending' for r in reviews):
                    raise ValueError('A revision of this document is already pending.')
                reviews.insert(0,dict(id=secrets.token_hex(12),parts=additions,digest=digest,
                               submitted=now,author=role,status='Pending',format=req['format'],events=[]))
                self.save()
                return dict(submitted=True)
            review_id=None
            if op=='evaluate':
                label='MLflow evaluation'
                additions=[]
            else:
                review=next((r for r in reviews if r['id']==req['id'] and r['status']=='Pending'),None)
                if not review or release(review['parts'])!=review['digest']:
                    raise ValueError('Review is no longer available.')
                note=req['note'].strip()
                if not 1<=len(note)<=600:
                    raise ValueError('Provide a decision reason up to 600 characters.')
                additions=review['parts']
                if op=='approve' and len(rows)+len(additions)>100:
                    raise ValueError('This would exceed the 100 passage limit.')
                review['events'].append(dict(actor=role,decision=op,reason=note,time=now))
                if op=='reject':
                    review['status']='Rejected'
                    self.save()
                    return dict(rejected=True)
                review_id=review['id']
                review['status']='Publishing'
                label=additions[0]['doc']+' · '+additions[0]['version']
            self.state['jobs'].insert(0,dict(label=label,review=review_id,started=datetime.now(timezone.utc).isoformat(),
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
