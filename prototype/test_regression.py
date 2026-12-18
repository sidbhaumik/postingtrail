from copy import deepcopy
import unittest

from regression import FIXTURES,scores


class Regression(unittest.TestCase):
    def test_saved_baseline(self):
        self.assertEqual(scores(FIXTURES),dict(first_hit=10/12,top_three=1,guide_cited=1))

    def test_negative_control(self):
        damaged=deepcopy(FIXTURES)
        damaged[0]['outputs']['cited']=[]
        damaged[0]['outputs']['ranked']=['wrong']*3+['EVD-301:2']
        self.assertEqual(scores(damaged),dict(first_hit=9/12,top_three=11/12,guide_cited=5/6))
        with self.assertRaises(ValueError):
            scores(damaged[:-1])

    def test_hosted_contract(self):
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        from regression import live
        workspace=Mock()
        workspace.apps.get.return_value.url='https://reconiq-test.aws.databricksapps.com'
        responses=[dict(revision='snapshot')]
        for row in FIXTURES:
            doc,part=row['expectations']['target'].split(':')
            responses.append(dict(revision='kb',hits=[dict(doc=doc,part=int(part))],
                                  claims=[dict(sources=['guide1'])],
                                  evidence={'guide1':doc+' · sample §'+part+' · text'}))
        http=Mock()
        http.request.side_effect=[SimpleNamespace(status_code=200,json=lambda d=d:d) for d in responses]
        with patch.dict('sys.modules',requests=http):
            rows,rev=live(workspace)
        self.assertEqual(rev,'kb')
        self.assertEqual(scores(rows)['guide_cited'],1)
        self.assertEqual(http.request.call_args_list[0].args[0],'GET')
        self.assertEqual([r.args[1].split('/')[-1] for r in http.request.call_args_list],
                         ['snapshot']+['investigate']*6+['search']*6)
