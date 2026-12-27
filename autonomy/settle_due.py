"""Process a bounded batch of already approved synthetic bookings and exit.

    python -B -X utf8 autonomy/settle_due.py demo north

No browser, server, installer, scheduler, credential or local user database.
This command cannot create a company, issue a grant or schedule new work.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import local
import night
import runtime
import studio

MAX_BATCH=16


def regular(path):
    return (path.is_file() and not path.is_symlink() and path.stat().st_nlink==1
            and path.absolute()==path.resolve())


def location(root,workspace):
    root=Path(root).absolute()
    marker=root/'.synthetic-smax'
    if (workspace not in studio.WORKSPACES or root!=root.resolve() or not regular(marker)
            or marker.stat().st_size!=11 or marker.read_bytes()!=b'SMAX-DEMO-1'):
        raise ValueError('Not a Studio directory')
    folder=root/workspace/studio.SYNTHETIC
    source=folder/'company.sqlite3'
    if not regular(source):
        raise ValueError('No isolated Studio database')
    for suffix in ('-wal','-shm','-journal'):
        side=source.with_name(source.name+suffix)
        if side.is_symlink() or (side.exists() and not regular(side)):
            raise ValueError('Unexpected sidecar')
    return source


def admitted(db,workspace,now):
    identity=db.execute('SELECT workspace,space FROM runtime_binding').fetchall()
    if len(identity)!=1 or tuple(identity[0])!=(workspace,studio.SYNTHETIC):
        return 'WRONG_SCOPE'
    state=db.execute('SELECT state,version FROM employee').fetchone()
    if not state or state['state']!='ACTIVE':
        return 'PAUSED' if state and state['state']=='PAUSED' else 'NO_ACTIVE_GRANT'
    if state['version']!=local.VERSION or not runtime.authority(db,local,now):
        return 'RECHECK_APPROVAL'
    if runtime.behind_checkpoint(db,now):
        return 'CLOCK_CHANGED'
    if db.execute("SELECT 1 FROM recurrence").fetchone():
        return 'UNEXPECTED_SOURCE'
    if db.execute("""SELECT 1 FROM queue WHERE status='pending' AND (
               kind IS NOT 'demo' OR source IS NOT NULL OR version IS NOT ?
               OR period IS NOT substr(due,1,7) OR next_at IS NULL OR next_at<due
               OR approval IS NULL OR due IS NULL OR job IS NOT NULL) LIMIT 1""",
               (local.VERSION,)).fetchone():
        return 'UNEXPECTED_SOURCE'
    return None


def process(root,workspace,*,clock=runtime.utc,limit=MAX_BATCH):
    """Drain only the prefix due at entry. Never steal an unexpired lease."""
    if type(limit)!=int or not 1<=limit<=MAX_BATCH:
        raise ValueError('Invalid batch limit')
    source=location(root,workspace)
    start=clock()
    cutoff=night.stamp(start.astimezone(night.KST))
    info=dict(workspace=workspace,status='HOLD',reason='RECHECK',claimed=0,confirmed=0,
              due_remaining=None,expired_manual=0)
    # mode=rw forbids implicit creation, installation and migration.
    with closing(sqlite3.connect(source.as_uri()+'?mode=rw',uri=True,timeout=8)) as db:
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        high=None
        previous=start
        while True:
            with db:
                db.execute('BEGIN IMMEDIATE')
                at=clock()
                if at<previous:
                    return dict(info,reason='CLOCK_CHANGED')
                previous=at
                denied=admitted(db,workspace,at)
                if denied:
                    return dict(info,reason=denied)
                if high is None:
                    high=db.execute('SELECT coalesce(max(id),0) FROM queue').fetchone()[0]
                    # An expired manual slot has no retained ledger bytes. It
                    # must be resubmitted deliberately, never replayed here.
                    info['expired_manual']=runtime.expire_manual(db,at)
                due=db.execute("""SELECT count(*) FROM queue WHERE status='pending'
                                AND next_at<=? AND id<=?""",(cutoff,high)).fetchone()[0]
                info['due_remaining']=due
                if not due:
                    return dict(info,status='DONE' if info['confirmed'] else 'IDLE',reason='NO_DUE')
                if info['claimed']>=limit:
                    return dict(info,status='PARTIAL',reason='BATCH_LIMIT')
                first=db.execute("""SELECT id FROM queue WHERE status='pending'
                                  ORDER BY due,id LIMIT 1""").fetchone()
                if not first or first['id']>high:
                    return dict(info,reason='LIST_CHANGED')
                ticket,_=runtime.claim_due(db,local,at)
                if not ticket:
                    state=db.execute('SELECT status FROM queue WHERE id=?',(first['id'],)).fetchone()
                    if state and state['status']=='issue':
                        return dict(info,reason='BOOKING_CHANGED',due_remaining=None)
                    return dict(info,reason='IN_PROGRESS')
                if ticket.queue_id!=first['id'] or ticket.kind!='demo':
                    raise ValueError('Unexpected claim')
                info['claimed']+=1
            # No write transaction spans computation. Expiry, pause, version,
            # actor scope and the booking are checked again at publication.
            result=runtime.execute(local,source.parent,ticket,clock,connection=db)
            if not result:
                return dict(info,reason='RECHECK_OUTPUT',due_remaining=None)
            info['confirmed']+=1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('studio_root',type=Path)
    parser.add_argument('workspace',choices=tuple(studio.WORKSPACES))
    opts=parser.parse_args()
    try:
        result=process(opts.studio_root,opts.workspace)
    except (OSError,ValueError,TypeError,sqlite3.Error,KeyError,IndexError):
        result=dict(status='HOLD',reason='VERIFY_STUDIO')
    print(json.dumps(result,sort_keys=True))
    return {'DONE':0,'IDLE':0,'PARTIAL':3}.get(result['status'],2)


if __name__=='__main__':
    raise SystemExit(main())
