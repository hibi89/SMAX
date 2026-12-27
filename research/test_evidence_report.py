"""Only synthetic inputs and the repository's verified measurements."""
import base64
import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import evidence_report as viewer


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=viewer.check_systems.check()

    def test_numeric_coverage(self):
        result=viewer.brief(self.data)
        self.assertEqual(result['jobs'],14400)
        self.assertEqual(len(result['load']),24)
        self.assertEqual({(row['employees'],row['slots'],row['variant'])
                          for row in result['load']},
                         {(e,s,v) for e in (1,5,10,50) for s in (1,2,4) for v in ('old','new')})
        self.assertEqual(len(result['locks']),5)
        self.assertEqual(result['catchup']['clock'],[5,0])
        self.assertEqual(result['catchup']['revisions'],[4,0])
        self.assertTrue(all(len(rows)==12 for rows in result['locks'].values()))
        self.assertEqual(sum(row['n'] for row in result['recoveries']),30)
        self.assertEqual(result['device']['transfer']['scores']['intent']['missed'],2)
        self.assertEqual(result['device']['regression']['scores']['intent']['missed'],0)
        self.assertEqual(result['capacity']['RESOURCE_EXHAUSTED'],7)

    def test_bytes_and_no_remote_dependencies(self):
        body=viewer.render(self.data)
        self.assertEqual(viewer.render(copy.deepcopy(self.data)),body)
        code=body.split(b'<script>')[1].split(b'</script>')[0]
        self.assertIn(b"script-src 'sha256-"+base64.b64encode(hashlib.sha256(code).digest())+b"'",body)
        self.assertIn(b"default-src 'none'",body)
        self.assertIn(b"connect-src 'none'",body)
        for forbidden in (b'eval(',b'fetch(',b'XMLHttpRequest',b'WebSocket(',b'src=',
                          b'http://',b'https://',b'localStorage',b'<!--SCRIPT',b'<!--STYLE'):
            self.assertNotIn(forbidden,body)

    def test_private_values_do_not_leak_or_open_a_script(self):
        source=copy.deepcopy(self.data)
        payload='</script><script>alert(1)</script>'
        source['policy']['metrics']['simple']['counterexamples']=['discard-private']
        source['work']['after']['series'][0]['prompt']='discard-private'
        source['baseline']=payload
        body=viewer.render(source)
        self.assertNotIn(b'discard-private',body)
        self.assertNotIn(payload.encode(),body)
        self.assertEqual(body.count(b'<script>'),1)
        self.assertEqual(body.count(b'</script>'),1)

    def test_exclusive_publish_and_exact_readback(self):
        with tempfile.TemporaryDirectory() as root, patch.object(
                viewer.check_systems,'check',return_value=self.data) as check:
            dest=Path(root)/'검증.html'
            original=viewer.publish(dest)
            self.assertEqual(original,viewer.publish(dest,True))
            with self.assertRaises(FileExistsError):
                viewer.publish(dest)
            before=dest.read_bytes()
            self.assertEqual(original['sha256'],hashlib.sha256(before).hexdigest())
            for changed in (before[:-1],before+b'\n',b'!'+before[1:]):
                dest.write_bytes(changed)
                with self.assertRaises(ValueError):
                    viewer.publish(dest,True)
                self.assertEqual(dest.read_bytes(),changed)
            self.assertEqual(check.call_count,6)

    def test_failed_input_never_writes_an_output(self):
        with tempfile.TemporaryDirectory() as root, patch.object(
                viewer.check_systems,'check',side_effect=ValueError('invalid')):
            path=Path(root)/'review.html'
            with self.assertRaises(ValueError):
                viewer.publish(path)
            self.assertFalse(path.exists())


if __name__=='__main__':
    unittest.main()
