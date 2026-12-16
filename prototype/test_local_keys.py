from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from local_keys import provision


class LocalKeys(unittest.TestCase):
    def test_rotation(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            old=provision(root,'author')
            self.assertEqual(old,provision(root,'author'))
            new=provision(root,'author',rotate=True)
            self.assertNotEqual(old,new)
            self.assertIn('#access='+new,(root/'author.html').read_text())
            self.assertNotIn(old,(root/'author.html').read_text())
            self.assertTrue(all(p.stat().st_mode & 0o777==0o600 for p in root.iterdir()))
            (root/'checker.key').symlink_to(root/'author.key')
            with self.assertRaises(ValueError):
                provision(root,'checker')
