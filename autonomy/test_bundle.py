from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

import bundle
import local
import moa
import snapshot
import studio
from test_office import Client,Fixture


class Deliverables(Fixture):
    def test_fresh_archive_starts_on_local_python(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            copies=[]
            for name in ('검증 공간','again'):
                out=root/name
                receipt=bundle.build(out)
                copies.append(receipt)
                self.assertEqual([p.name for p in (out/'example').iterdir()],['index.html'])
                with ZipFile(out/'SMAX-Studio.zip') as z:
                    self.assertEqual(z.namelist(),sorted(z.namelist()))
                    self.assertFalse(any(p.endswith(('.db','.sqlite3','.env','.key')) for p in z.namelist()))
                    self.assertFalse(any('test_' in p or 'expected.json' in p for p in z.namelist()))
                    for file,checksum in receipt['sources'].items():
                        self.assertEqual(moa.digest(z.read(file)),checksum)
                    if name=='검증 공간':
                        z.extractall(out/'extracted')
            self.assertEqual(copies[0],copies[1])
            script="""import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
import studio
p,http,url=studio.start(Path(sys.argv[1]))
try:
    assert p.invoke(p.initial,dict(action='overview'))['counts']['total']==0
finally:
    http.server_close()
"""
            child=subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',script,str(root/'local')],
                     cwd=root/'검증 공간'/'extracted'/'autonomy',timeout=20)
            self.assertEqual(child.returncode,0)

    def test_quota_and_fixture_change_keep_local_data(self):
        self.a.activate()
        key=self.a.run()
        with self.assertRaises(ValueError):
            bundle.static_page(bundle.fixtures(),limit=200)
        with patch.dict(bundle.PINNED,{'input.json':'wrong'}),self.assertRaises(ValueError):
            bundle.fixtures()
        self.assertEqual(self.a.call('read',id=key)['lines'][0]['difference'],120000)

    def test_same_machine_restore_needs_new_grant(self):
        self.a.activate()
        key=self.a.run()
        self.a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        self.a.run('credit')
        self.a.call('schedule',due='2026-12-29T11:00',consent=True)
        with TemporaryDirectory() as tmp:
            backup=Path(tmp)/'점검 사본'
            target=Path(tmp)/'새 장소'
            info=snapshot.backup(self.folder,backup)
            saved=snapshot.restore(backup,target)
            self.assertEqual(saved['jobs'],info['jobs'])
            client=Client((fresh:=studio.Studio(target,lambda:self.now)),fresh.initial)
            self.assertEqual(client.state['state'],'DRAFT')
            self.assertEqual(client.state['counts']['closed'],1)
            self.assertEqual(client.state['counts']['queued'],0)
            self.fail_as(403,lambda:client.run())
            self.assertEqual(client.call('read',id=key),self.a.call('read',id=key))
            self.assertEqual(client.call('case',id=1)['events'],self.a.call('case',id=1)['events'])
            self.assertEqual(self.a.refresh()['state'],'ACTIVE')
            self.assertEqual(self.a.state['counts']['queued'],1)
            self.assertEqual(client.activate()['state'],'ACTIVE')
            self.assertNotEqual(client.run(),key)

    def test_tampered_backup_is_not_launchable(self):
        self.a.activate()
        self.a.run()
        with TemporaryDirectory() as tmp:
            backup=Path(tmp)/'check'
            target=Path(tmp)/'blocked'
            snapshot.backup(self.folder,backup)
            file=backup/'company.sqlite3'
            with file.open('ab') as stream:
                stream.write(b'X')
            with self.assertRaises(ValueError):
                snapshot.restore(backup,target)
            self.assertFalse((target/'.synthetic-smax').exists())
            self.assertEqual(self.a.refresh()['counts']['outputs'],1)


if __name__=='__main__':
    unittest.main()
