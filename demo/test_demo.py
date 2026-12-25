"""The demo must run from saved data alone, with no network, Databricks CLI or packages."""
import http.client
import json
from pathlib import Path
import re
import socket
import subprocess
import threading
import unittest
from unittest.mock import patch

import server
from server import ASSETS, GOAL, HERE, RECORDED, STORY, page


def offline(*args, **kwargs):
    raise AssertionError('The demo tried to leave this computer')


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = server.serve(0)
        cls.port = cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        connect = socket.socket.connect

        def local_only(self, address):
            if address[0] != '127.0.0.1':
                offline()
            return connect(self, address)
        cls.patches = [patch.object(subprocess, 'Popen', offline), patch.object(socket.socket, 'connect', local_only)]
        for p in cls.patches:
            p.start()

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        headers = {'Host': f'localhost:{self.port}', 'Origin': f'http://localhost:{self.port}', **headers}
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        response = connection.getresponse()
        raw = response.read()
        connection.close()
        return response.status, json.loads(raw) if 'json' in response.getheader('Content-Type') else raw.decode()

    def post(self, name, **body):
        status, result = self.call('POST', '/api/' + name, body)
        self.assertEqual(status, 200, (name, body, result))
        return result

    def test_page_and_scripts(self):
        status, html = self.call('GET', '/')
        self.assertEqual(status, 200)
        for name in re.findall(r'src="([^"]+)"', html):
            self.assertEqual(self.call('GET', '/' + name)[0], 200, name)
        self.assertIn('Offline demo', html)

    def test_three_runs(self):
        rows = self.call('GET', '/api/snapshot')[1]['rows']
        self.assertEqual(len(rows), 360)
        for run in (1, 2, 3):
            self.assertEqual(len(self.post('engine', run=run)['groups']) > 0, True)
            result = self.post('executive', run=run, brief=True)
            self.assertEqual(result['trend'][run - 1]['count'], 120)
            self.assertTrue(result['brief']['model'])
        self.assertEqual(self.post('scale')['groups'], 108090)

    def test_timelines(self):
        for ref in STORY:
            self.assertTrue(self.post('timeline', ref=ref)['versions'])
        self.assertEqual(self.post('timeline', ref='TXN-104832')['versions'], [])

    def test_recorded_investigations(self):
        for ref, run in RECORDED:
            for simulate in (False, True):
                result = self.post('investigate', ref=ref, run=run, question=GOAL, simulate=simulate)
                self.assertEqual((result['packet']['ref'], result['packet']['run']), (ref, run))
                self.assertNotEqual(result['state'], 'fallback')

    def case(self, user, ref='TXN-104831', status=200, **body):
        code, result = self.call('POST', '/api/cases', dict(user=user, source='demo', **body, **({'ref': ref} if body['op'] != 'list' else {})))
        self.assertEqual(code, status, result)
        return {c['ref']: c for c in result['cases']}[ref] if code == 200 else result

    def test_case_needs_an_independent_reviewer(self):
        self.server.RequestHandlerClass = server.handler(server.Demo(server.Replay(), 0), self.port)
        case = self.case('maya', op='list')
        self.assertEqual((case['owner'], case['status'], case['version']), ('maya', 'Open', 1))
        form = dict(version=1, note='Both postings checked', evidence='PO-1', reason='Duplicate reviewed')
        self.case('jordan', status=403, op='submit', **form)
        self.case('checker', status=403, op='submit', **form)
        self.assertEqual(self.case('maya', op='submit', **form)['status'], 'Review')
        self.case('maya', status=403, op='approve', version=2, note='Mine')
        self.case('checker', status=409, op='approve', version=1, note='Stale')
        closed = self.case('checker', op='approve', version=2, note='Agreed')
        self.assertEqual([e['action'] for e in closed['events']], ['Opened', 'Submit', 'Approve'])
        self.case('checker', status=400, op='return', version=3, note='Too late')

    def test_later_run_refreshes_a_case(self):
        self.server.RequestHandlerClass = server.handler(server.Demo(server.Replay(), 0), self.port)
        ref = 'TXN-104829'
        self.assertEqual(self.case('jordan', ref, op='list')['result'], 'Blocked')
        self.case('jordan', ref, 400, op='submit', version=1, note='x', evidence='y', reason='Feed restored')
        case = self.case('jordan', ref, op='import', run=3)
        self.assertTrue(case['matched'])
        self.assertEqual(case['events'][0]['state']['result'], 'Blocked')

    def test_bad_case_requests(self):
        for body in ({}, dict(user='admin', op='list'), dict(user='maya', op='list', source='scale'),
                     dict(user='maya', op='note', ref='TXN-104831', version=1, note=['x'])):
            self.assertEqual(self.call('POST', '/api/cases', body)[0], 400, body)

    def test_unrecorded_choices_are_refused(self):
        for body in (dict(ref='TXN-104830', run=1, question=GOAL), dict(ref='TXN-104831', run=1, question='Else'), {}):
            self.assertEqual(self.call('POST', '/api/investigate', body)[0], 404)
        self.assertEqual(self.call('POST', '/api/knowledge', {})[0], 404)
        self.assertEqual(self.call('POST', '/api/executive', dict(run=9))[0], 400)

    def test_stale_recording_is_an_error(self):
        """A changed prompt must not look like an ordinary model outage."""
        with patch.object(server.agent, 'investigate', lambda row, rows, call, *a: self.swallow(call)):
            status, _ = self.call('POST', '/api/investigate', dict(ref=RECORDED[0][0], run=RECORDED[0][1], question=GOAL))
        self.assertEqual(status, 500)

    @staticmethod
    def swallow(call):
        try:
            call('/serving-endpoints/x', dict(changed=True))
        except OSError:
            return dict(state='fallback')

    def test_other_sites_and_paths_are_refused(self):
        self.assertEqual(self.call('POST', '/api/scale', {}, Origin='https://example.com')[0], 403)
        self.assertEqual(self.call('GET', '/', Host='example.com')[0], 403)
        for path in ('/responses.json', '/../README.md', '/server.py'):
            self.assertEqual(self.call('GET', path)[0], 404)

    def test_script_matches_server(self):
        script = (HERE / 'demo.js').read_text()
        listed = [(a, int(b)) for a, b in re.findall(r"\['(TXN-\d+)',(\d)\]", script)]
        self.assertEqual(listed, RECORDED)
        self.assertIn(f"goal:'{GOAL}'", script)

    def test_saved_data_has_no_private_details(self):
        saved = (HERE / 'responses.json').read_text()
        self.assertIsNone(re.search(r'[\w.+-]+@[\w-]+\.\w|/Users/|https?://|databricksapps|dapi[0-9a-f]{8}|eyJ[A-Za-z]', saved))


if __name__ == '__main__':
    unittest.main()
