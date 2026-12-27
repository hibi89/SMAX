from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sqlite3
import unittest

import local
import moa
import restore_drill
import snapshot
from test_office import Fixture


class History(Fixture):
    def setUp(self):
        super().setUp()
        a=self.a
        a.activate()
        a.run()
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        for rev in (0,1):
            if rev:
                a.run('credit')
            report=a.call('briefing')
            a.call('close',rev,day=report['day'],snapshot_id=report['snapshot_id'])
        self.stage=self.root/'transfer'
        self.destination=self.root/'target'

    def rejected(self,pattern):
        with self.assertRaisesRegex(ValueError,pattern):
            snapshot.backup(self.folder,self.stage)
        self.assertFalse((self.stage/'receipt.json').exists())
        self.assertEqual(self.a.refresh()['counts']['outputs'],2)

    def test_mismatched_head(self):
        self.sql('UPDATE cases SET amount=1 WHERE id=1')
        self.rejected('Case summary')

    def test_missing_intermediate_event(self):
        self.sql("""INSERT INTO case_log (cid,revision,stamp,actor,phase,reason,amount,job,detail)
                 SELECT cid,5,stamp,actor,phase,reason,amount,job,detail FROM case_log WHERE revision=3""")
        self.rejected('Case history gap')

    def test_damaged_append(self):
        self.sql("""INSERT INTO day_close(day,revision,prior_close,snapshot_id,cutoff,basis,body,digest,at_utc)
            SELECT day,3,id,snapshot_id,cutoff,'bad-doc','{}',digest,at_utc FROM day_close WHERE id=2""")
        with self.assertRaises(ValueError):
            snapshot.backup(self.folder,self.stage)
        self.assertFalse((self.stage/'receipt.json').exists())

    def test_stale_carry(self):
        self.sql("UPDATE carry SET active=1")
        self.rejected('Carry mismatch')

    def test_backup_legacy_fields_still_require_complete_content(self):
        receipt=snapshot.backup(self.folder,self.stage)
        legacy={k:receipt[k] for k in ('workspace','space','jobs','case_events','cases','digest')}
        legacy['format']=1
        (self.stage/'receipt.json').write_text(moa.encode(legacy),encoding='utf8')
        saved=snapshot.restore(self.stage,self.destination)
        self.assertEqual(saved['format'],2)
        self.assertEqual(saved['closes'],receipt['closes'])
        self.assertEqual(saved['counts']['closed'],1)
        self.assertEqual(self.a.refresh()['state'],'ACTIVE')

    def test_receipt_update_cannot_hide_inconsistent_copy(self):
        receipt=snapshot.backup(self.folder,self.stage)
        dbfile=self.stage/'company.sqlite3'
        with closing(sqlite3.connect(dbfile)) as db,db:
            db.execute("UPDATE cases SET reason='other'")
        receipt['digest']=moa.digest(dbfile.read_bytes())
        (self.stage/'receipt.json').write_text(moa.encode(receipt),encoding='utf8')
        with self.assertRaisesRegex(ValueError,'Case summary'):
            snapshot.restore(self.stage,self.destination)
        self.assertFalse((self.destination/'.synthetic-smax').exists())

    def test_original_receipt_different_report_not_admitted(self):
        receipt=snapshot.backup(self.folder,self.stage)
        receipt['counts']['closed']=0
        (self.stage/'receipt.json').write_text(moa.encode(receipt),encoding='utf8')
        with self.assertRaisesRegex(ValueError,'receipt mismatch'):
            snapshot.restore(self.stage,self.destination)
        self.assertFalse((self.destination/'.synthetic-smax').exists())

    def test_self_contained_drill_does_not_attest_hardware(self):
        with TemporaryDirectory() as folder,patch('socket.socket',side_effect=AssertionError('socket')):
            root=Path(folder)
            out=root/'다른 폴더'
            data=restore_drill.make(out)
            with self.assertRaisesRegex(ValueError,'receipt'):
                restore_drill.verify(out,root/'실패','bad')
            self.assertFalse((root/'실패').exists())
            result=restore_drill.verify(out,root/'복구',data['receipt'])
            self.assertEqual(result['history'],data['history'])
            self.assertEqual(result['physical_second_pc'],'NOT_VERIFIED')
            self.assertEqual((result['before'],result['after'],result['old_queue']),(2,3,0))
            with self.assertRaises(FileExistsError):
                restore_drill.verify(out,root/'복구',data['receipt'])
