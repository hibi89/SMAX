"""Disposable upgrade rehearsal. Accepts a pinned *source checkout*, never a user database.

python -B probe_upgrade.py --baseline ../../sys-baseline
"""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile

import local

BASE = 'aec8afb9814e3e6b3ad34d2524ebe02d3177f95a'
FILES = ('moa.py','night.py','follow.py','local.py')
OLD = """import sys, os
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import local, night, sqlite3
from contextlib import closing
from unittest.mock import patch
root=Path(sys.argv[1])
def call(a,**kw):
    rev=local.transact(root,{'action':'state'})['rev']
    return local.transact(root,dict(action=a,rev=rev,version=local.VERSION,**kw))
if sys.argv[2]=='create':
    for a in ['hire','test','request','approve']: call(a)
    call('run',mode='sample',period='2026-11')
    start=datetime(2026,12,25,20,tzinfo=night.KST)
    with patch.object(night,'instant',return_value=start):
        for i in [1,2,3]:
            call('schedule',consent=True,kind='demo',period='2026-12',
                 due=(start+timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M'))
        call('cancel',id=2)
    night.tick(local,root,start+timedelta(hours=1))
else:
    with closing(sqlite3.connect((root/'company.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        for r in db.execute('SELECT * FROM jobs'):
            if local.report(r)['id']!=r['id']: raise ValueError('Old ID unreadable')
"""


def inventory(db):
    if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':
        raise ValueError('Invalid synthetic copy')
    queue={r['job']:r['id'] for r in db.execute("SELECT * FROM queue WHERE status='done'")}
    refs={}
    for row in db.execute('SELECT * FROM jobs'):
        doc=local.report(row)
        if 'due' in doc:
            old=hashlib.sha256(('scheduled/'+doc['due']+'/'+row['version']).encode()).hexdigest()
            if old != row['id'] or old not in queue:
                raise ValueError('Legacy scheduled key mismatch')
        refs[row['id']]=(row['checksum'],queue.get(row['id']))
    if not set(queue)<=refs.keys():
        raise ValueError('Missing legacy job')
    return refs,[tuple(r) for r in db.execute('SELECT id,status,job FROM queue ORDER BY id')]


def _copy(source, dest):
    """Only this rehearsal's newly created SQLite fixture is eligible."""
    src=source/'company.sqlite3'
    if (source.parent!=dest.parent or source.name!='synthetic-old' or dest.name!='synthetic-copy'
            or src.absolute()!=src.resolve() or src.stat().st_nlink!=1):
        raise ValueError('Rehearsal path required')
    dest.mkdir()
    with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as before, \
         closing(sqlite3.connect(dest/'company.sqlite3')) as after:
        before.row_factory=after.row_factory=sqlite3.Row
        old, queue=inventory(before)
        before.backup(after)
        if inventory(after)!=(old,queue):
            raise ValueError('Backup changed')
        local.initialize(after)
        with after:
            after.executemany('INSERT INTO legacy_job VALUES(?,?,?)',[
                (key,slot,checksum) for key,(checksum,slot) in old.items()])
            if inventory(after)!=(old,queue):
                raise ValueError('Upgrade mismatch')
    return old,queue


def run(baseline):
    def git(*args):
        return subprocess.check_output(['git','-C',str(baseline),*args])
    if git('rev-parse','HEAD').decode().strip()!=BASE:
        raise ValueError('Wrong baseline checkout')
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        old=work/'synthetic-old'
        copy=work/'synthetic-copy'
        engine=work/'source'
        engine.mkdir()
        for file in FILES:
            (engine/file).write_bytes(git('show',BASE+':autonomy/'+file))
        def verify_old(root,mode):
            subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',OLD,str(root),mode],
                           check=True,cwd=engine,timeout=30)
        verify_old(old,'create')
        path=old/'company.sqlite3'
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        try:
            with closing(local.connect(old)):
                raise AssertionError('In-place upgrade')
        except ValueError:
            pass
        ids,queue=_copy(old,copy)
        if [q[1] for q in queue]!=['done','cancelled','pending']:
            raise AssertionError('Baseline queues')
        for _ in range(2):
            state=local.transact(copy,{'action':'state'})
            if state['state']!='DRAFT' or [t['status'] for t in state['night']['tasks']].count('cancelled')!=2:
                raise AssertionError('Old approval reused')
            if len(state['jobs'])!=len(ids):
                raise AssertionError('Legacy output count')
            for key,(checksum,slot) in ids.items():
                report=local.transact(copy,dict(action='read',id=key))
                if hashlib.sha256(local.moa.encode(report).encode()).hexdigest()!=checksum:
                    raise AssertionError('Legacy hash changed')
            verify_old(copy,'verify')
            verify_old(old,'verify')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=before:
            raise AssertionError('Original was touched')
        print(json.dumps(dict(baseline=BASE,original_unchanged=True,mapped_jobs=len(ids),
                         before=['done','cancelled','pending'],after=['done','cancelled','cancelled'],
                         fresh_approval_required=True,restarts=2,predecessor_readable=True)))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',type=Path,required=True)
    run(p.parse_args().baseline)
