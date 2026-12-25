"""Local-only PostingTrail demo. Only approved knowledge publications write Delta revisions."""
import argparse
import json
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, BoundedSemaphore
from copilot import investigate
from engine import Engine
from scale_metrics import metrics
from executive import report, briefing
from governance import Audit, identity
from archive import Archive
from timeline import timeline
from operations import Desk, Conflict
from management import Workspace, LOCKED
slots = BoundedSemaphore(2)

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--profile', required=True)
parser.add_argument('--warehouse', required=True)
parser.add_argument('--manage', action='store_true')
parser.add_argument('--cases',action='store_true')
args = parser.parse_args()
desk=Desk() if args.cases else None
if desk:
    desk.monitor()
workspace=Workspace(args)
if desk and desk.keys.keys() & workspace.keys.keys():
    raise ValueError("Role keys must be distinct across workspaces")
audit=Audit(desk.connection) if desk else None
archive=Archive(args,desk,workspace)
engine=Engine(args)
lock = Lock()
cache = None


def api(method, suffix='', payload=None):
    command = ['databricks','api',method,'/api/2.0/sql/statements'+suffix,
               '--profile',args.profile,'-o','json']
    if payload:
        command.extend(['--json', json.dumps(payload)])
    return json.loads(subprocess.check_output(command, timeout=65))


def snapshot():
    global cache
    with lock:
        if cache and time.time()-cache['timestamp'] < 30:
            return cache
        result = api('post', payload=dict(warehouse_id=args.warehouse,
                     statement=(ROOT/'snapshot.sql').read_text(),wait_timeout='30s'))
        deadline = time.monotonic()+120
        while result['status']['state'] in ('PENDING','RUNNING') and time.monotonic()<deadline:
            time.sleep(2)
            result = api('get','/'+result['statement_id'])
        if result['status']['state']!='SUCCEEDED':
            raise RuntimeError(result['status'])
        rows = [json.loads(row[0]) for row in result['result']['data_array']]
        if len(rows)!=360 or result['manifest'].get('truncated'):
            raise ValueError('Expected the complete 360-row demo')
        refs = {r['purchase_ref'] for r in rows}
        if len(refs)!=120 or {(r['run_id'],r['purchase_ref']) for r in rows} != {
                (run,ref) for run in (1,2,3) for ref in refs}:
            raise ValueError('Missing or duplicate snapshots')
        cache = dict(rows=rows,timestamp=time.time())
        return cache


class Handler(BaseHTTPRequestHandler):
    event=None

    def log_request(self,code='-',size='-'):
        # Never write query strings or HTTP credentials to stderr.
        print(self.command,code,flush=True)

    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        super().end_headers()

    def send_response(self,code,message=None):
        if self.event:
            try:
                audit.record(self.event,code)
            except Exception:
                print('Audit completion unavailable',flush=True)
            self.event=None
        super().send_response(code,message)

    def begin(self,op=None):
        self.roles=identity(self.headers,desk,workspace)
        if audit:
            try:
                self.event=audit.start(self.roles,self.path[5:],op)
            except Exception:
                self.reply(dict(error='Audit unavailable. Request blocked.'),503)
                return False
        return True

    def do_POST(self):
        host = self.headers.get('Host')
        if (host not in ('127.0.0.1:8765','localhost:8765') or
                self.headers.get('Origin') != 'http://'+host or
                self.headers.get_content_type() != 'application/json'):
            return self.send_error(403)
        if self.path not in ('/api/audit','/api/archive','/api/timeline','/api/investigate','/api/search','/api/engine','/api/scale','/api/executive','/api/cases','/api/knowledge'):
            return self.send_error(404)
        try:
            size = int(self.headers.get('Content-Length',0))
            if not 0<size<=(2900000 if self.path=='/api/knowledge' else 4096):
                return self.send_error(413)
            req = json.loads(self.rfile.read(size))
            if not isinstance(req,dict):
                return self.send_error(400)
            if not self.begin(req.get('op')):
                return
            if self.path=='/api/audit':
                if not audit or not self.roles['canReview']:
                    return self.reply(dict(error='Checker access required.'),403)
                try:
                    return self.reply(audit.recent(self.roles,req.get('before')))
                except ValueError:
                    return self.reply(dict(error='Invalid cursor.'),400)
                except Exception:
                    return self.reply(dict(error='Audit unavailable.'),503)
            if self.path=='/api/archive':
                if not slots.acquire(blocking=False):
                    return self.reply(dict(error='Busy. Retry shortly.'),429)
                try:
                    user=desk.keys.get(self.headers.get('X-Ops-Key'),'reader') if desk else 'reader'
                    return self.reply(archive.action(req,user))
                except Conflict as exc:
                    return self.reply(dict(error=str(exc)),409)
                except PermissionError:
                    return self.reply(dict(error='Checker required.'),403)
                except (ValueError,TypeError,KeyError,AttributeError):
                    return self.reply(dict(error='Check filters or transaction reference.'),400)
                except Exception as exc:
                    print(type(exc).__name__,flush=True)
                    return self.reply(dict(error='Check warehouse and case database. Reload to verify saved rules.'),503)
                finally:
                    slots.release()
            if self.path=='/api/timeline':
                if not slots.acquire(blocking=False):
                    return self.reply(dict(error='Busy. Retry shortly.'),429)
                try:
                    return self.reply(timeline(args,req))
                except (ValueError,KeyError):
                    return self.reply(dict(error='Invalid reference.'),400)
                except Exception as exc:
                    print(type(exc).__name__,flush=True)
                    return self.reply(dict(error='Decision history unavailable.'),503)
                finally:
                    slots.release()
            if self.path=='/api/scale':
                try:
                    return self.reply(metrics(args))
                except Exception as exc:
                    print(type(exc).__name__,flush=True)
                    return self.send_error(503)
            if self.path=='/api/executive':
                selected=req.get('run')
                if type(selected) is not int or selected not in (1,2,3):
                    return self.send_error(400)
                if not slots.acquire(blocking=False):
                    return self.send_error(429)
                try:
                    source=snapshot()
                    try:
                        queue=desk.perform('reader',{'op':'list'}) if desk else None
                    except Exception:
                        queue=None
                    data=report(source,queue,selected)
                    if req.get('brief') is True:
                        data['brief']=briefing(args.profile,data)
                    return self.reply(data)
                except Exception as exc:
                    print(type(exc).__name__,flush=True)
                    return self.send_error(503)
                finally:
                    slots.release()
            if self.path=='/api/cases':
                if not desk:
                    return self.reply(dict(error='Start the server with --cases.'),503)
                user=desk.keys.get(self.headers.get('X-Ops-Key'),'reader')
                try:
                    replay=None
                    if req['op']=='import':
                        if req.get('source')=='scale' or user not in ('jordan','maya'):
                            raise PermissionError('Analyst access required.')
                        replay=engine.execute(dict(run=req['run']))
                    return self.reply(desk.perform(user,req,replay))
                except Conflict as exc:
                    return self.reply(dict(error=str(exc)),409)
                except PermissionError as exc:
                    return self.reply(dict(error=str(exc)),403)
                except ValueError as exc:
                    return self.reply(dict(error=str(exc)),400)
                except Exception as exc:
                    print(type(exc).__name__,flush=True)
                    return self.reply(dict(error='Check the operations database and warehouse.'),503)
            if self.path=='/api/engine':
                try:
                    return self.reply(engine.execute(req))
                except ValueError as error:
                    return self.reply(dict(error=str(error)),400)
                except Exception as error:
                    print(type(error).__name__,flush=True)
                    return self.reply(dict(error='Unable to verify source data. Check warehouse and retry.'),503)
            if self.path=='/api/knowledge':
                try:
                    return self.reply(workspace.action(req,self.headers.get("X-Reconiq-Key")))
                except PermissionError as error:
                    return self.reply(dict(error=str(error)),403)
                except ValueError as error:
                    return self.reply(dict(error=str(error)),400)
                except Exception:
                    return self.reply(dict(error='Check file format or Databricks availability.'),503)
            question = req['question'].strip()
            if not 0<len(question)<=600 or type(req['run']) is not int:
                return self.send_error(400)
            current = cache
            if not current or req['timestamp'] != current['timestamp']:
                return self.send_error(409)
            row = next((r for r in current['rows'] if r['purchase_ref']==req['ref']
                        and r['run_id']==req['run']),None)
            if not row:
                return self.send_error(404)
        except (ValueError,TypeError,KeyError,AttributeError):
            return self.send_error(400)
        if not slots.acquire(blocking=False):
            return self.send_error(429)
        try:
            search_only = self.path == '/api/search'
            try:
                index = workspace.library()
                scope = None if search_only else ({r['doc'] for r in index.rows}-LOCKED)|{row['policy_id']}
                hits = index.search(question,row['as_of'][:10],scope)
                revision = index.revision
            except Exception:
                if search_only:
                    return self.send_error(503)
                hits,revision = [],None
            if search_only:
                result = {}
            else:
                guides = [g for g in hits if g['doc']!=row['policy_id']][:2]
                result = investigate(args.profile,question,row,guides)
            data = json.dumps(dict(result,hits=hits,revision=revision)).encode()
        finally:
            slots.release()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def reply(self,obj,status=200):
        data=json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') not in ('127.0.0.1:8765','localhost:8765'):
            return self.send_error(403)
        if self.path=='/api/whoami':
            return self.reply(identity(self.headers,desk,workspace))
        if self.path in ('/api/knowledge','/api/snapshot') and not self.begin('read'):
            return
        if self.path == '/api/knowledge':
            return self.reply(workspace.info(self.headers.get("X-Reconiq-Key")))
        if self.path == '/api/snapshot':
            try:
                data = json.dumps(snapshot()).encode()
            except Exception as exc:
                print(type(exc).__name__,flush=True)
                return self.send_error(503)
            mime = 'application/json'
        elif self.path in ('/','/index.html','/panel.js','/manage.js','/engine.js','/fraud.js','/timeline.js','/operations.js','/executive.js','/scale.js','/archive.js','/governance.js'):
            name = self.path[1:] or 'index.html'
            data = (ROOT/name).read_bytes()
            mime = 'text/javascript' if name.endswith('.js') else 'text/html'
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    print('http://127.0.0.1:8765',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
