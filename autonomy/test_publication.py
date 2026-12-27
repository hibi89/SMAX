"""A10. Exact crash boundaries on a private synthetic folder."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sqlite3
from contextlib import closing
import subprocess
import sys
import unittest

import moa
import publication

KILL = """import sys, os, moa, publication
from pathlib import Path
wanted=sys.argv[2]
def crash(src,dest):
    if wanted=='before': os._exit(24)
    os.replace(src,dest)
    if wanted==dest.name: os._exit(24)
publication.replace=crash
moa.save(Path(sys.argv[1]),moa.load())
"""


class Publications(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)

    def stop(self, where):
        out=subprocess.run([sys.executable,'-B','-c',KILL,str(self.root),where],
                           cwd=moa.HERE,timeout=15)
        self.assertEqual(out.returncode,24)
        with closing(sqlite3.connect(self.root/'demo.db')) as db:
            self.assertEqual(db.execute('SELECT state FROM bundle_stage').fetchone(),('STAGED',))
        with self.assertRaises((ValueError,FileNotFoundError)):
            moa.verify(self.root)

    def test_before_replace(self):
        self.stop('before')
        self.assertEqual(moa.recover(self.root),moa.review(moa.load()))

    def test_after_first_replace(self):
        self.stop('review.json')
        expected=moa.review(moa.load())
        self.assertEqual(moa.recover(self.root),expected)
        self.assertEqual(moa.recover(self.root),expected)

    def test_after_receipt_before_commit(self):
        self.stop('receipt.json')
        self.assertEqual(moa.recover(self.root),moa.review(moa.load()))

    def test_unknown_bytes_quarantined(self):
        self.stop('open.json')
        target=self.root/'review.json'
        target.write_bytes(b'[]')
        for _ in range(2):
            with self.assertRaises(ValueError):
                moa.recover(self.root)
        with closing(sqlite3.connect(self.root/'demo.db')) as db:
            self.assertEqual(db.execute('SELECT state FROM bundle_stage').fetchone(),('QUARANTINED',))
        self.assertEqual(target.read_bytes(),b'[]')

    def test_change_between_verification_and_use(self):
        original=publication.replace
        def tamper(source,target):
            original(source,target)
            if target.name=='receipt.json':
                (target.parent/'proof.json').write_bytes(b'false')
        with patch.object(publication,'replace',tamper), self.assertRaises(ValueError):
            moa.save(self.root,moa.load())
        with self.assertRaises(ValueError):
            moa.verify(self.root)


if __name__=='__main__':
    unittest.main()
