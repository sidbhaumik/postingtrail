"""Save the Databricks responses the offline demo needs. Reads tables and calls models. Writes nothing there.

    python3 demo/record.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID
"""
import argparse
import json
from pathlib import Path
from threading import Lock
import time

from server import GOAL, HERE, RECORDED, STORY, Demo, key
from knowledge import api


class Recorder:
    def __init__(self, profile, warehouse, known):
        self.profile, self.warehouse = profile, warehouse
        self.known, self.used, self.lock = known, {}, Lock()

    def __call__(self, path, payload=None):
        name = key(path, payload)
        with self.lock:  # One call at a time, to stay inside model rate limits.
            if name not in self.used:
                self.used[name] = self.known.get(name) or self.fetch(path, payload)
        return self.used[name]

    def fetch(self, path, payload):
        if 'statement' in payload:
            payload = dict(payload, warehouse_id=self.warehouse)
        for wait in (3, 15, 45, None):
            try:
                result = api(self.profile, path, payload)
                break
            except Exception:
                if wait is None:
                    raise SystemExit(f'Databricks request failed: {path}')
                time.sleep(wait)
        while result.get('status', {}).get('state') in ('PENDING', 'RUNNING'):
            time.sleep(2)
            result = api(self.profile, path + '/' + result['statement_id'])
        # Keep only what the application reads. Drop request IDs and other metadata.
        if 'status' in result:
            if result['status']['state'] != 'SUCCEEDED' or result['result'].get('next_chunk_index'):
                raise SystemExit('Query failed or was truncated')
            return dict(status=dict(state='SUCCEEDED'), result=dict(data_array=result['result']['data_array']))
        if 'data' in result:
            return dict(data=[dict(index=d['index'], embedding=d['embedding']) for d in result['data']])
        print('model', path.split('/')[2], flush=True)
        time.sleep(1)
        return dict(choices=[dict(message=dict(content=result['choices'][0]['message']['content']))])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', required=True)
    parser.add_argument('--warehouse', required=True)
    parser.add_argument('--fresh', action='store_true', help='Also replace saved responses that still match')
    options = parser.parse_args()
    target = HERE / 'responses.json'
    known = json.loads(target.read_text())['responses'] if target.exists() and not options.fresh else {}
    recorder = Recorder(options.profile, options.warehouse, known)
    demo = Demo(recorder, time.time())
    demo.action('snapshot', {})
    demo.action('scale', {})
    for run in (1, 2, 3):
        demo.action('engine', dict(run=run))
        demo.action('executive', dict(run=run, brief=True))
    for ref in STORY:
        demo.action('timeline', dict(ref=ref))
    for ref, run in RECORDED:
        packet = demo.action('investigate', dict(ref=ref, run=run, question=GOAL))
        print(ref, run, packet['state'], packet.get('semantic', {}).get('decisions'), flush=True)
    lines = ',\n'.join(json.dumps(k) + ': ' + json.dumps(v, ensure_ascii=False) for k, v in sorted(recorder.used.items()))
    target.write_text('{"recorded_at": %d, "responses": {\n%s\n}}\n' % (time.time(), lines))
    print(len(recorder.used), 'responses', target.stat().st_size // 1024, 'KB')
