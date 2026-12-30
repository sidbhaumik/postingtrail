import json
import os
from pathlib import Path
import unittest
from uuid import uuid4

import benchmark
import calibration
import grounding
from compare_judges import build, metrics
from hosted import quality
from hosted.lakebase_store import Activity
from operations import connect


class CalibrationTests(unittest.TestCase):
    def test_readme_scores_match_saved_votes(self):
        root=Path(__file__).resolve().parent
        readme=(root.parent/'README.md').read_text()
        scores=metrics(json.loads((root/'focused.json').read_text()))
        false_claims=sum(x['target']!='supported' for x in benchmark.BANK)
        for text in (f"**{scores['baseline_false_support']} of {false_claims}**",
                     f"**{round(scores['baseline_accuracy']*108)} of 108** ({scores['baseline_accuracy']:.0%})",
                     f"{scores['before_disputed']} of 108 |"):
            self.assertIn(text,readme)
        for name in ('calibration.json','focused.json'):
            study=metrics(json.loads((root/name).read_text()))
            self.assertLessEqual(study['accuracy'],study['baseline_accuracy'])
            self.assertEqual(study['baseline_gate_passed'],0)
        saved=json.loads((root/'evaluation.json').read_text())
        self.assertIn(f"{round(saved['retrieval']['first_hit/mean']*12)} of 12, and {round(saved['retrieval']['top_three/mean']*12)} of 12",readme)
        self.assertIn(f"{round(saved['answers']['guide_cited/mean']*6)} of 6",readme)

    def test_deployed_studies(self):
        for study in calibration.snapshots():
            self.assertEqual(len(study['rows']),108)
            self.assertEqual(sum(r['change'] in ('regressed','stable') for r in study['rows']),94)
            self.assertNotEqual(study['candidate'],grounding.VERSION)

    def test_production_isolation(self):
        prompts=[]
        def call(path,payload):
            prompts.append(payload['messages'][0]['content'])
            self.assertNotIn('target',payload['messages'][1]['content'])
            return {'choices':[{'message':{'content':'{"label":"supported"}'}}]}
        a=dict(evidence={'source':'A'},claims=[dict(text='A',sources=['source'])])
        grounding.assess(call,a,rubric=calibration.FOCUSED)
        self.assertEqual(grounding.assess(call,a)['rubric'],grounding.VERSION)
        self.assertEqual(prompts,[calibration.FOCUSED]*2+[grounding.RUBRIC]*2)

    def test_baseline_provenance(self):
        params=dict(mode='benchmark',dataset=benchmark.VERSION,rubric=grounding.VERSION,
                    judges=','.join(grounding.MODELS),trials=','.join(str(x['id']) for x in benchmark.BANK))
        def item(x,rubric):
            return dict(id=x['id'],dataset=benchmark.VERSION,example=x,actor='private',
                        result=dict(models=list(grounding.MODELS),rubric=rubric,
                                    decisions=[calibration.decision([x['target']]*2)]))
        audit=dict(trials=[item(x,grounding.VERSION) for x in benchmark.BANK])
        records=[item(x,calibration.VERSION) for x in benchmark.BANK]
        self.assertNotIn('private',json.dumps(build(audit,records,params)))
        with self.assertRaises(ValueError):
            build(audit,records[:-1],params)
        with self.assertRaises(ValueError):
            build(audit,records,dict(params,mode='benchmark-sample'))
        records[0]['result']['decisions'][0]['status']='unsupported'
        with self.assertRaises(ValueError):
            build(audit,records,params)

    def test_fail_closed(self):
        data=json.loads(Path(__file__).with_name('calibration.json').read_text())
        for k,v in [('dataset','other'),('models',data['models'][::-1]),('candidate','unknown'),
                    ('pairs',data['pairs'][1:]),('pairs',data['pairs'][::-1])]:
            with self.assertRaises(ValueError):
                calibration.comparison(dict(data,**{k:v}))
        for x,p in zip(benchmark.BANK,data['pairs'],strict=True):
            p['after']=[x['target']]*2
        self.assertEqual(metrics(data)['gate_passed'],1)
        data['pairs'][1]['after']=['supported']*2
        self.assertEqual(metrics(data)['false_support'],1)
        data['pairs'][0]['after']=['supported','unavailable']
        self.assertEqual(metrics(data)['gate_passed'],0)
        self.assertLess(metrics(data)['coverage'],1)
        with self.assertRaises(ValueError):
            calibration.decision(['supported','unexpected'])

    @unittest.skipUnless(os.getenv('RQ_TEST_POSTGRES'),'Local PostgreSQL')
    def test_isolated_retests(self):
        schema='test_'+uuid4().hex
        store=Activity(connect,schema)
        version=calibration.FOCUSED_VERSION
        models=list(grounding.MODELS)
        def run(role,key=1):
            def evaluate(a):
                self.assertEqual(a['claims'][0]['text'],benchmark.BANK[0]['claim'])
                return dict(models=models,rubric=version,decisions=[calibration.decision(['supported']*2)])
            return quality.retest(store,'user',role,dict(example=key,dataset=benchmark.VERSION,rubric=version),
                                  benchmark.BANK,benchmark.VERSION,version,evaluate)
        try:
            store.setup()
            for role in ('reader','checker'):
                with self.assertRaises(PermissionError):
                    run(role)
            with self.assertRaises(ValueError):
                run('analyst',0)
            result=run('analyst')
            rows=quality.repeats(store,benchmark.VERSION,version,models)
            self.assertEqual(rows[0]['result'],result['result'])
            self.assertEqual(quality.repeats(store,benchmark.VERSION,grounding.VERSION,models),[])
            with quality.connection(store) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM ai_trial').fetchone()[0],0)
        finally:
            with connect() as db:
                db.execute('DROP SCHEMA IF EXISTS '+schema+' CASCADE')
