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
        self.author=(self.folder/'author.key').read_text()
        self.reviewer=(self.folder/'reviewer.key').read_text()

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
        resp=self.ws.action(req,self.author)
        req.update(op='submit',digest=resp['digest'],text='Title\nOther body')
        with self.assertRaises(ValueError):
            self.ws.action(req,self.author)
        self.args.manage=False
        with self.assertRaises(PermissionError):
            self.ws.action(req,self.author)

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

    def submit(self):
        req=dict(**DOC,op='preview',revision=release(corpus()))
        digest=self.ws.action(req,self.author)['digest']
        self.ws.action(dict(req,op='submit',digest=digest),self.author)
        self.assertEqual(self.ws.info()['reviews'],[])
        review=self.ws.info(self.reviewer)['reviews'][0]
        return dict(id=review['id'],revision=req['revision'],op='approve',note='Reviewed')

    def test_permissions_and_rejection(self):
        req=self.submit()
        for key in (None,'fake',self.author):
            with self.assertRaises(PermissionError):
                self.ws.action(req,key)
        with self.assertRaises(PermissionError):
            self.ws.action(dict(req,op='publish'),self.reviewer)
        self.ws.action(dict(req,op='reject'),self.reviewer)
        with self.assertRaises(ValueError):
            self.ws.action(req,self.reviewer)
        self.assertEqual(self.ws.state['rows'],corpus())

    @patch('management.Thread')
    @patch('management.ingest')
    def test_approval_failure_retry(self,ingest,thread):
        req=self.submit()
        ingest.side_effect=RuntimeError('test')
        for expected in ['Pending','Published']:
            self.ws.action(req,self.reviewer)
            self.ws.run(*thread.call_args.kwargs['args'])
            self.assertEqual(self.ws.state['reviews'][0]['status'],expected)
            ingest.side_effect=None
        self.assertEqual(self.ws.state['rows'][-1]['version'],'v2')
        self.assertEqual(len(self.ws.state['reviews'][0]['events']),2)
