"""Copy a single *synthetic* Studio partition to a fresh directory.

Only the issuing owner's local, trusted backups are accepted. Checksums detect
corruption. They do not authenticate files from other people. Stop the UI first.
"""
from contextlib import closing
from pathlib import Path
import argparse
import json
import sqlite3

import local
import moa
import policy
import runtime
import snapshot_checks


def inspect(db):
    scope=db.execute('SELECT workspace,space FROM runtime_binding').fetchone()
    if tuple(scope) not in (('north','office-demo'),('south','office-demo')):
        raise ValueError('Only synthetic Studio data is supported')
    if db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or db.execute(
            'PRAGMA foreign_key_check').fetchall():
        raise ValueError('Inconsistent database')
    if db.execute("SELECT 1 FROM run_slot WHERE state='RUNNING'").fetchone():
        raise ValueError('Pause work first')
    return dict(workspace=scope[0],space=scope[1],**snapshot_checks.history(db))


def checked_path(folder):
    path=Path(folder).absolute()/'company.sqlite3'
    if (path!=path.resolve() or not path.is_file() or path.stat().st_nlink!=1
            or path.stat().st_size>128*1024*1024):
        raise ValueError('Unexpected database file')
    return path


def copydb(src,dest):
    with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as source, \
            closing(sqlite3.connect(dest)) as target:
        source.row_factory=target.row_factory=sqlite3.Row
        source.execute('PRAGMA trusted_schema=OFF')
        target.execute('PRAGMA trusted_schema=OFF')
        source.execute('BEGIN')
        receipt=inspect(source)
        source.backup(target)
        target.execute('PRAGMA journal_mode=DELETE')
        if inspect(target)!=receipt:
            raise ValueError('Backup mismatch')
    return receipt


def backup(folder,out):
    src=checked_path(folder)
    out=Path(out).absolute()
    if out!=out.resolve():
        raise ValueError('Unexpected backup folder')
    out.mkdir(exist_ok=False,parents=True)
    copy=out/'company.sqlite3'
    receipt=copydb(src,copy)
    receipt['digest']=moa.digest(copy.read_bytes())
    (out/'receipt.json').write_text(moa.encode(receipt),encoding='utf8')
    return receipt


def restore(folder,new_root):
    src=checked_path(folder)
    raw=src.with_name('receipt.json')
    if (src.parent!=raw.resolve().parent or raw.is_symlink() or raw.stat().st_nlink!=1
            or set(p.name for p in src.parent.iterdir())!={'company.sqlite3','receipt.json'}):
        raise ValueError('Unexpected backup bundle')
    if raw.stat().st_size>16*1024*1024:
        raise ValueError('Backup receipt too large')
    receipt=json.loads(raw.read_bytes())
    if (not isinstance(receipt,dict) or type(receipt.get('format')) is not int
            or receipt['format'] not in (1,2)):
        raise ValueError('Unsupported backup format')
    if receipt.pop('digest',None)!=moa.digest(src.read_bytes()) or receipt.get('workspace') not in ('north','south'):
        raise ValueError('Backup digest mismatch')
    target=Path(new_root).absolute()
    if target!=target.resolve():
        raise ValueError('Unexpected destination')
    target.mkdir(exist_ok=False,parents=True)
    dest=target/receipt['workspace']/'office-demo'
    dest.mkdir(parents=True)
    checked=copydb(src,dest/'company.sqlite3')
    expected=checked
    if receipt['format']==1:
        # Older receipts omitted closes and industry results. Always run the
        # current full validation, then compare the historical subset exactly.
        expected=dict(format=1,**{k:checked[k] for k in
                      ('workspace','space','jobs','case_events','cases')})
    if moa.encode(expected)!=moa.encode(receipt):
        raise ValueError('Backup receipt mismatch')
    receipt=checked
    with closing(local.connect(dest)) as db,db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN IMMEDIATE')
        at=runtime.utc()
        for row in db.execute("""SELECT * FROM delegation WHERE state IN
                ('ACTIVE','PAUSED','DRAFT','TESTED','PENDING_APPROVAL')""").fetchall():
            policy.block(db,row,local.VERSION,'REAUTHORIZE_AFTER_RESTORE',at)
        # Restored request IDs cannot acknowledge a new action by accident.
        db.execute('DELETE FROM command_receipt')
        db.execute('DELETE FROM manual_head')
        db.execute('DELETE FROM recurrence')
        db.execute("UPDATE queue SET status='cancelled',source=NULL WHERE status='pending'")
        runtime.interrupt(db,'RESTORED_COPY',at)
        db.execute("UPDATE employee SET state='DRAFT' WHERE state<>'NONE'")
        db.execute("UPDATE runtime_binding SET delegation='none'")
        db.execute("""UPDATE proposal SET state='HOLD',revision=revision+1,reason='RESTORE'
                 WHERE state IN ('PROPOSED','EVALUATED','ACTIVE')""")
        db.execute("""UPDATE bora_head SET version=(SELECT version FROM bora_version
                     WHERE version=1 AND valid=1),revision=revision+1 WHERE version IS NOT NULL""")
        if inspect(db)!=receipt:
            raise ValueError('Restore changed evidence')
    # Only mark a successfully verified directory as launchable.
    (target/'.synthetic-smax').write_text('SMAX-DEMO-1',encoding='ascii')
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('backup','restore'))
    parser.add_argument('source',type=Path)
    parser.add_argument('new_directory',type=Path)
    args=parser.parse_args()
    doc=(backup if args.mode=='backup' else restore)(args.source,args.new_directory)
    print(moa.encode(dict(jobs=len(doc['jobs']),case_events=doc['case_events'])))
