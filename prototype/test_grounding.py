import json
import unittest
from grounding import MODELS, assess
from regression import semantic_scores

ANSWER=dict(claims=[dict(text='Pending',sources=['status'])],
            evidence=dict(status='Pending',other='Unrelated sensitive text'))


class Grounding(unittest.TestCase):
    def pair(self,one,two):
        def call(path,body):
            sent=json.loads(body['messages'][1]['content'])
            self.assertEqual(sent['sources'],{'status':'Pending'})
            label=one if MODELS[0] in path else two
            if label is None:
                raise OSError()
            raw='malformed' if label=='bad' else json.dumps(dict(label=label))
            return dict(choices=[dict(message=dict(content=raw))])
        return assess(call,ANSWER)

    def test_isolated_claim_and_verdicts(self):
        for a,b,expected in [('supported','supported','supported'),
                             ('contradicted','unsupported','disputed'),
                             ('unsupported','unsupported','unsupported'),
                             ('contradicted','contradicted','contradicted'),
                             ('supported','bad','unavailable'),
                             (None,'supported','unavailable'),
                             ('invented','invented','unavailable')]:
            self.assertEqual(self.pair(a,b)['decisions'][0]['status'],expected)

    def test_invalid_reference(self):
        with self.assertRaises(ValueError):
            assess(None,dict(ANSWER,evidence={}))

    def test_denominators(self):
        rows=[dict(claim_count=1,judgment=self.pair(a,b)) for a,b in
              [('supported','supported'),('contradicted','contradicted'),
               ('unsupported','unsupported'),('unsupported','supported'),(None,None)]]
        rows.append(dict(claim_count=0))
        metrics=semantic_scores(rows)
        self.assertEqual(metrics['judge_coverage'],.8)
        self.assertEqual(metrics['groundedness'],.25)
        self.assertEqual(metrics['agreement'],.75)
        self.assertEqual(metrics['potential_hallucination_rate'],.5)
        self.assertEqual(metrics['fully_supported_answers'],1)
        self.assertNotIn('groundedness',semantic_scores([dict(claim_count=1)]*6))
