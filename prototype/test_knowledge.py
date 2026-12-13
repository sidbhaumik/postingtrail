import unittest
from unittest.mock import patch
from knowledge import Library, chunks, corpus, release, unit


class KnowledgeTests(unittest.TestCase):
    def test_chunking(self):
        self.assertEqual(list(chunks('# Title\n## A\none two three\n## B\nfour',2)),
                         [('Title','A','one two'),('Title','A','three'),('Title','B','four')])
        with self.assertRaises(ValueError):
            list(chunks('untitled'))

    def test_release(self):
        rows=corpus()
        self.assertEqual(len(rows),len({(r['doc'],r['part']) for r in rows}))
        self.assertNotEqual(release(rows),release(rows[:-1]))
        self.assertEqual(release(rows),release(corpus()))

    @patch('knowledge.embed',return_value=[[1.,0.]])
    def test_filter_before_ranking(self,_):
        lib=Library.__new__(Library)
        lib.profile='test'
        lib.rows=[dict(doc='future',effective='2027-01-01'),
                  dict(doc='other',effective='2026-01-01'),
                  dict(doc='eligible',effective='2026-12-12')]
        lib.vectors=[[1.,0.],[1.,0.],unit([1.,1.])]
        hits=lib.search('query','2026-12-12',{'future','eligible'},1)
        self.assertEqual(hits[0]['doc'],'eligible')
        self.assertEqual(lib.search('query','2025-12-12'),[])
