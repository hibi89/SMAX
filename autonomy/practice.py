"""Separate synthetic lessons. The only transferable object is an unsigned form."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import json
import sqlite3

import moa
import policy
import runtime

ACTIONS={
    'practice.list':{'lesson'},'practice.submit':{'lesson','answer','reason'},
    'practice.copy':{'attempt'},'practice.reset':set(),
}
LESSONS={1:'CREDIT',2:'LOST_RETURN',3:'REWRITE'}
RULES={
    'CREDIT':('resolve','credit','감액 C1이 원청구 I11에 연결되어 있습니다. 순입고 95개와 청구량이 일치합니다.'),
    'LOST_RETURN':('hold','lost','반품 RT1이 사라졌습니다. 입고 수량만 늘어 차액이 0원이므로 증빙을 다시 확인하세요.'),
    'REWRITE':('hold','rewrite','청구 I11의 수량이 바뀌었습니다. 원청구의 변경 근거가 필요합니다.'),
}
VERSION=moa.digest(Path(__file__).read_bytes()+moa.INPUT.read_bytes())
SCHEMA="""
CREATE TABLE IF NOT EXISTS runtime_binding(workspace TEXT NOT NULL,space TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exercise(id INTEGER PRIMARY KEY CHECK(id=1),epoch INTEGER,revision INTEGER);
INSERT OR IGNORE INTO exercise VALUES(1,1,0);
CREATE TABLE IF NOT EXISTS attempt(
 id INTEGER PRIMARY KEY,epoch INTEGER,lesson INTEGER,input_revision TEXT,answer TEXT,
 reason TEXT,try_index INTEGER,feedback TEXT,correct INTEGER,at_utc TEXT,UNIQUE(epoch,lesson,try_index));
CREATE TABLE IF NOT EXISTS command_receipt(
 workspace TEXT,space TEXT,actor TEXT,action TEXT,request_id TEXT,body_digest TEXT NOT NULL,
 run_id INTEGER,receipt TEXT,completed_utc TEXT,PRIMARY KEY(workspace,space,actor,action,request_id));
"""


def prompt(lesson):
    if type(lesson) is not int or lesson not in LESSONS:
        raise policy.Problem(422,'UNKNOWN_LESSON')
    data=moa.load()
    selected={row['id']:row for row in moa.review(data)}
    # Deliberately omit verdict, labels and history before an answer.
    def values(key):
        line=selected[key]['lines'][0]
        return {k:line[k] for k in ('net','bill','difference','proof')}
    return dict(lesson=lesson,base=values('BASE'),today=values(LESSONS[lesson]),input_revision=VERSION)


def connect(root,workspace):
    path=root.parent/'practice-demo.sqlite3'
    if path.resolve()!=path.absolute() or (path.exists() and path.stat().st_nlink!=1):
        raise policy.Problem(403,'SCOPE_DENIED')
    db=sqlite3.connect(path,timeout=5)
    db.row_factory=sqlite3.Row
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='exercise'").fetchone():
            db.executescript('BEGIN IMMEDIATE;'+SCHEMA)
            db.execute("""INSERT INTO runtime_binding SELECT ?,'practice'
                          WHERE NOT EXISTS (SELECT 1 FROM runtime_binding)""",(workspace,))
            db.commit()
        return db
    except Exception:
        db.close()
        raise


def handle(folder,command,version,clock):
    req=command.req
    # Resolve this partition only after the office session and action have been checked.
    session=replace(command.session,space='practice')
    cmd=policy.Command(session,dict(req,scope_ref=session.scope_ref),version,clock())
    with closing(connect(folder,session.workspace)) as db,db:
        db.execute('BEGIN' if cmd.read else 'BEGIN IMMEDIATE')
        at=clock()
        cmd.check(db,at)
        epoch,rev=db.execute('SELECT epoch,revision FROM exercise').fetchone()
        if cmd.read:
            lesson=req.get('lesson',1)
            question=prompt(lesson)
            attempts=[dict(r) for r in db.execute("""SELECT id,lesson,answer,reason,try_index,
                      feedback,correct FROM attempt WHERE epoch=? ORDER BY id DESC LIMIT 25""",(epoch,))]
            return dict(question=question,attempts=attempts,revision=rev,space='practice')
        replay=cmd.replay(db,at)
        if replay:
            return replay
        policy.match(cmd.expected,rev)
        if cmd.action=='practice.submit':
            lesson=req.get('lesson')
            case=prompt(lesson)
            answer,reason=req.get('answer'),req.get('reason')
            if answer not in ('hold','resolve') or reason not in ('credit','lost','rewrite','zero'):
                raise policy.Problem(422,'ANSWER_REQUIRED')
            index=db.execute('SELECT count(*)+1 FROM attempt WHERE epoch=? AND lesson=?',
                             (epoch,lesson)).fetchone()[0]
            key=db.execute("""INSERT INTO attempt(epoch,lesson,input_revision,answer,reason,try_index,at_utc)
                       VALUES(?,?,?,?,?,?,?)""",(epoch,lesson,case['input_revision'],answer,reason,
                                                index,runtime.iso(at))).lastrowid
            expected,justification,feedback=RULES[LESSONS[lesson]]
            ok=(answer,reason)==(expected,justification)
            db.execute('UPDATE attempt SET feedback=?,correct=? WHERE id=?',(feedback,int(ok),key))
            db.execute('UPDATE exercise SET revision=revision+1')
            result=dict(attempt=key,try_index=index,feedback=feedback,correct=ok,revision=rev+1)
        elif cmd.action=='practice.reset':
            db.execute('UPDATE exercise SET epoch=epoch+1,revision=revision+1')
            db.execute('DELETE FROM command_receipt')
            result=dict(revision=rev+1)
        else:
            if not db.execute('SELECT 1 FROM attempt WHERE id=? AND epoch=?',
                              (policy.strict_int(req.get('attempt'),1),epoch)).fetchone():
                raise policy.Problem(403,'ATTEMPT_REQUIRED')
            result=dict(source='custom',title='정산 검토 담당자',goal=policy.GOALS[1])
        return cmd.complete(db,at,result)
