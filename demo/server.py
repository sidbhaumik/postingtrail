"""PostingTrail without Databricks. Runs the real application code on saved responses.

    python3 demo/server.py

Needs Python 3.11 or later and nothing else. It makes no network requests.
"""
import sys
if sys.version_info < (3, 11):
    sys.exit('The PostingTrail demo needs Python 3.11 or later. This is ' + sys.version.split()[0] + '.')

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock, local
from types import SimpleNamespace
import webbrowser

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'prototype'))

import agent
from cases import Conflict, MemoryDesk
from engine import Engine
from executive import briefing, report
from knowledge import Library, sql
from scale_metrics import metrics
from timeline import timeline

GOAL = 'Investigate the payment and recommend the next policy step.'
# Snapshots with a recorded AI investigation. The first draft was kept, whatever it said.
RECORDED = [('TXN-104831', 1), ('TXN-104831', 3), ('TXN-104829', 1), ('TXN-104829', 2),
            ('TXN-104829', 3), ('TXN-104830', 3), ('TXN-104832', 3), ('TXN-104833', 1)]
STORY = ('TXN-104829', 'TXN-104830', 'TXN-104831', 'TXN-104833')


def key(path, payload):
    body = {k: v for k, v in (payload or {}).items() if k not in ('warehouse_id', 'wait_timeout')}
    return hashlib.sha256(json.dumps([path, body], sort_keys=True).encode()).hexdigest()[:20]


class Missing(Exception):
    """This request was never recorded. The saved data no longer matches the code."""


class Replay:
    """Stands in for the Databricks API. Everything above it is unmodified application code."""
    def __init__(self, file=HERE / 'responses.json'):
        saved = json.loads(Path(file).read_text())
        self.recorded_at, self.responses = saved['recorded_at'], saved['responses']
        self.state = local()

    def __call__(self, path, payload=None):
        found = self.responses.get(key(path, payload))
        if found is None:
            # The app treats model errors as "unavailable". Remember this one so it can't pass as that.
            self.state.missing = True
            raise OSError('Not recorded')
        return found


class Demo:
    def __init__(self, transport, recorded_at):
        self.transport = transport
        self.args = SimpleNamespace(profile=transport, warehouse='saved')
        self.recorded_at = recorded_at
        self.engine = Engine(self.args)
        self.desk, self.opening = None, Lock()

    def snapshot(self):
        records = sql(self.transport, 'saved', (ROOT / 'prototype/snapshot.sql').read_text())
        return dict(rows=[json.loads(r[0]) for r in records], timestamp=self.recorded_at, revision='saved')

    def investigate(self, body):
        ref, run = body['ref'], body['run']
        if (ref, run) not in RECORDED or body['question'] != GOAL:
            raise LookupError('No recorded AI run for this choice.')
        rows = self.snapshot()['rows']
        row, = [r for r in rows if r['purchase_ref'] == ref and r['run_id'] == run]
        return agent.investigate(row, rows, self.transport, self.transport,
                                 lambda: self.engine.execute(dict(run=run)),
                                 lambda: Library(self.transport, 'saved'), GOAL, body.get('simulate') is True)

    def cases(self, body):
        body = dict(body)
        user = body.pop('user', None)
        if user not in ('jordan', 'maya', 'checker') or body.get('source', 'demo') != 'demo':
            raise ValueError('Choose a demo role.')
        if any(type(v) not in (str, int) for v in body.values()):
            raise ValueError('Check the form and try again.')
        with self.opening:
            if self.desk is None:
                desk = MemoryDesk()
                desk.perform('jordan', dict(op='import'), self.engine.execute(dict(run=1)))
                self.desk = desk
        replay = self.engine.execute(dict(run=body.get('run'))) if body.get('op') == 'import' else None
        return self.desk.perform(user, body, replay)

    def executive(self, body):
        if type(body['run']) is not int or body['run'] not in (1, 2, 3):
            raise ValueError('Select run 1, 2 or 3')
        result = report(self.snapshot(), None, body['run'])
        if body.get('brief') is True:
            result['brief'] = briefing(self.transport, result)
        return result

    def action(self, name, body):
        state = getattr(self.transport, 'state', None)
        if state:
            state.missing = False
        actions = {'snapshot': lambda: self.snapshot(), 'timeline': lambda: timeline(self.args, body),
                   'engine': lambda: self.engine.execute(body), 'scale': lambda: metrics(self.args),
                   'executive': lambda: self.executive(body), 'investigate': lambda: self.investigate(body),
                   'cases': lambda: self.cases(body)}
        if name not in actions:
            raise LookupError('Not part of the offline demo.')
        if name == 'timeline' and body.get('ref') not in STORY:
            return dict(ref=body.get('ref'), ready=True, versions=[])
        try:
            result = actions[name]()
        except OSError:
            if state and state.missing:
                raise Missing(name) from None
            raise
        if state and state.missing:
            raise Missing(name)
        return result


def answer(demo, name, body):
    """Returns the HTTP status and reply. The local server and the browser version share this."""
    try:
        return 200, demo.action(name, body)
    except LookupError as exc:  # Includes KeyError, for a missing field.
        return 404, dict(error=str(exc))
    except PermissionError as exc:
        return 403, dict(error=str(exc))
    except Conflict as exc:
        return 409, dict(error=str(exc))
    except (ValueError, TypeError) as exc:
        return 400, dict(error=str(exc))
    except Missing as exc:
        print(f'No saved response for {exc}. Run demo/record.py again.', flush=True)
        return 500, dict(error='Saved data is out of date.')


def page():
    html = (ROOT / 'prototype/index.html').read_text()
    for old, new in [('<script src="governance.js"></script><script src="archive.js"></script>',
                      '<script src="demo.js"></script><script src="quality.js"></script><script src="agent.js"></script>'),
                     ('<script src="manage.js"></script>', ''),
                     ('Synthetic issuer demo', 'Offline demo · Saved synthetic data')]:
        if html.count(old) != 1:
            raise RuntimeError('index.html changed. Update page() in demo/server.py.')
        html = html.replace(old, new)
    return html.encode()


ASSETS = {'demo.js': HERE, 'quality.js': ROOT / 'hosted',
          **{n: ROOT / 'prototype' for n in ('agent.js', 'engine.js', 'executive.js', 'fraud.js', 'operations.js', 'panel.js',
                                             'scale.js', 'timeline.js')}}


def handler(demo, port):
    hosts = (f'127.0.0.1:{port}', f'localhost:{port}')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, data, kind='application/json', status=200):
            data = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(status)
            for name, value in {'Content-Type': kind + '; charset=utf-8', 'Content-Length': str(len(data)),
                                'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                                'Content-Security-Policy': "default-src 'self' 'unsafe-inline'; object-src 'none'; "
                                                           "base-uri 'none'; frame-ancestors 'none'"}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def run(self, body):
            status, result = answer(demo, self.path.removeprefix('/api/'), body)
            self.send(result, status=status)

        def do_GET(self):
            if self.headers.get('Host') not in hosts:
                return self.send({}, status=403)
            name = self.path.partition('?')[0].removeprefix('/')
            if name in ('', 'index.html'):
                return self.send(page(), 'text/html')
            if name in ASSETS:
                return self.send((ASSETS[name] / name).read_bytes(), 'text/javascript')
            if name == 'api/snapshot':
                return self.run({})
            self.send({}, status=404)

        def do_POST(self):
            host = self.headers.get('Host')
            size = self.headers.get('Content-Length', '')
            if host not in hosts or self.headers.get('Origin') != 'http://' + host:
                return self.send({}, status=403)
            if not size.isdecimal() or int(size) > 4096 or not self.path.startswith('/api/'):
                return self.send({}, status=400)
            try:
                body = json.loads(self.rfile.read(int(size)))
            except ValueError:
                body = None
            if not isinstance(body, dict):
                return self.send({}, status=400)
            self.run(body)

    return Handler


def serve(port):
    replay = Replay()
    # Bind first, so port 0 can pick a free port for tests.
    server = ThreadingHTTPServer(('127.0.0.1', port), BaseHTTPRequestHandler)
    server.RequestHandlerClass = handler(Demo(replay, replay.recorded_at), server.server_port)
    return server


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Run PostingTrail on saved data, without Databricks.')
    parser.add_argument('--port', type=int, default=8780)
    parser.add_argument('--no-open', action='store_true', help='Do not open a browser')
    options = parser.parse_args()
    try:
        server = serve(options.port)
    except OSError:
        sys.exit(f'Port {options.port} is in use. Try --port {options.port + 1}.')
    address = f'http://localhost:{options.port}'
    print(f'PostingTrail demo · {address} · Stop with Ctrl+C', flush=True)
    if not options.no_open:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
