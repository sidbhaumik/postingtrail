"""The packaged files must work on their own, without the rest of the repository or any threads."""
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

import server

sys.path.insert(0, str(server.HERE / 'web'))
from build import build  # noqa: E402

CALLS = [('snapshot', {}), ('scale', {}), ('timeline', dict(ref='TXN-104831')), ('cases', dict(user='maya', op='list')),
         ('nothing', {}), ('cases', dict(user='admin', op='list'))] + \
    [('engine', dict(run=run)) for run in (1, 2, 3)] + [('executive', dict(run=run, brief=True)) for run in (1, 2, 3)] + \
    [('investigate', dict(ref=ref, run=run, question=server.GOAL)) for ref, run in server.RECORDED]
NOW = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+\+00:00')  # Clock times differ between the two runs.
RUN = '''
import json, sys, threading
def refuse(*_): raise RuntimeError("can't start new thread")
threading.Thread.start = refuse
sys.path[:0] = [sys.argv[1] + '/demo', sys.argv[1] + '/demo/web']
import browser
print(json.dumps([json.loads(browser.reply(name, json.dumps(body))) for name, body in json.load(sys.stdin)]))
'''


def steady(value):
    if isinstance(value, dict):
        return {k: steady(v) for k, v in value.items() if k != 'loaded'}
    if isinstance(value, str):
        return NOW.sub('now', value)
    return [steady(v) for v in value] if isinstance(value, list) else value


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.out = Path(cls.folder.name) / 'site'
        build(cls.out)

    def test_page_has_its_scripts(self):
        html = (self.out / 'index.html').read_text()
        names = re.findall(r'src="([^"]+)"', html)
        self.assertEqual(names[0], 'web.js')  # It must replace fetch before the app uses it.
        for name in [*names, 'worker.js']:
            self.assertTrue((self.out / name).is_file(), name)

    def test_package_gives_the_same_answers(self):
        app = Path(self.folder.name) / 'app'
        with zipfile.ZipFile(self.out / 'app.zip') as archive:
            archive.extractall(app)
        done = subprocess.run([sys.executable, '-I', '-B', '-c', RUN, str(app)], input=json.dumps(CALLS),
                              capture_output=True, text=True, timeout=60, cwd=app)
        self.assertEqual(done.returncode, 0, done.stderr)
        replay = server.Replay()
        demo = server.Demo(replay, replay.recorded_at)
        for call, actual in zip(CALLS, json.loads(done.stdout), strict=True):
            expected = json.loads(json.dumps(server.answer(demo, *call)))
            self.assertEqual(steady(actual), steady(expected), call)

    def test_same_input_gives_the_same_package(self):
        again = Path(self.folder.name) / 'again'
        build(again)
        self.assertEqual((again / 'app.zip').read_bytes(), (self.out / 'app.zip').read_bytes())


if __name__ == '__main__':
    unittest.main()
