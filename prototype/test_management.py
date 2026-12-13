import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from knowledge import Library, corpus, release
from management import Workspace, preview

DOC=dict(doc='EVD-301',effective='2026-12-13',format='txt',text='New title\nRevised guidance')


class ManagementTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.args=SimpleNamespace(profile='demo',warehouse='demo',manage=True)
        self.ws=Workspace(self.args,self.folder)

    def test_locked_and_invalid(self):
        for change in [dict(doc='OPS-101'),dict(effective='2026-12-01'),
                       dict(format='pdf'),dict(text='Title only'),dict(text='x'*33000)]:
            with self.assertRaises(ValueError):
                preview({**DOC,**change},corpus())

    @patch('knowledge.embed',return_value=[[1]])
    def test_effective_version(self,_):
        lib=Library.__new__(Library)
        lib.profile='demo'
        lib.rows=corpus()+preview(DOC,corpus())
        lib.vectors=[[1]]*len(lib.rows)
        for day,version in [('12','demo-v1'),('13','v2')]:
            matches=lib.search('q','2026-12-'+day,{'EVD-301'})
            self.assertEqual({x['version'] for x in matches},{version})

    def test_preview_digest(self):
        req=dict(**DOC,op='preview',revision=release(corpus()))
        resp=self.ws.action(req)
        req.update(op='publish',digest=resp['digest'],text='Title\nOther body')
        with self.assertRaises(ValueError):
            self.ws.action(req)
        self.args.manage=False
        with self.assertRaises(ValueError):
            self.ws.action(req)

    @patch('management.ingest')
    def test_failure_and_restart(self,mock):
        self.ws.state['jobs']=[dict(done=False)]
        mock.side_effect=RuntimeError('synthetic failure')
        self.ws.run(preview(DOC,corpus()))
        self.assertEqual(Workspace(self.args,self.folder).state['rows'],corpus())
        self.assertTrue(self.ws.state['jobs'][0]['status'].startswith('Failed'))
        mock.side_effect=None
        self.ws.run(preview(DOC,corpus()))
        self.assertEqual(Workspace(self.args,self.folder).state['rows'][-1]['version'],'v2')
