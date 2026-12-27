"""Crash recovery for the standalone synthetic Moa bundle.

The local service uses a single SQLite commit. The standalone CLI also needs
files. Keep the claim in demo.db and publish the receipt last. Readers consult
the database; a receipt copied out alone is not a completion signal.
"""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import secrets
import sqlite3
import stat


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,input TEXT,result TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS bundle_stage(
 id INTEGER PRIMARY KEY CHECK(id=1),run TEXT REFERENCES runs(id),
 token TEXT NOT NULL,manifest TEXT NOT NULL,state TEXT NOT NULL);
"""
NAMES = ('review.json','open.json','proof.json','receipt.json')


def file_digest(engine, path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or path.absolute() != path.resolve() or getattr(info,'st_file_attributes',0)&1024):
        raise ValueError('Untrusted path in private review')
    return engine.digest(path.read_bytes())


def materialize(engine, row):
    run, raw, result, stamp = row
    source = json.loads(raw)
    if source.get('synthetic') is not True or run != engine.digest(raw.encode()):
        raise ValueError('Invalid staging source')
    out = {k:engine.encode(v).encode() for k,v in
           engine.artifacts(source,json.loads(result)).items()}
    receipt = dict(run=run,workspace=source['workspace'],period=source['period'],
                   created=stamp,payments=0,files={k:engine.digest(v) for k,v in out.items()})
    out['receipt.json'] = engine.encode(receipt).encode()
    return out


def replace(source, destination):
    os.replace(source,destination)


def recover(engine, folder):
    """Return a verified report, or quarantine. Never overwrite unknown bytes."""
    folder = Path(folder).absolute()
    with closing(sqlite3.connect(folder/'demo.db')) as db:
        row = db.execute('SELECT run,token,manifest,state FROM bundle_stage WHERE id=1').fetchone()
        if not row:
            return engine.verify(folder)
        run, token, encoded, state = row
        if state != 'STAGED' or not re.fullmatch('[0-9a-f]{24}', token):
            raise ValueError('Private review is quarantined')
        parent = folder / ('.stage-' + token)
        try:
            if parent.resolve()!=parent or not parent.is_dir():
                raise ValueError('Staging directory changed')
            stored = db.execute('SELECT id,input,result,created FROM runs WHERE id=?',(run,)).fetchone()
            if not stored:
                raise ValueError('Missing staged run')
            all_files = materialize(engine,stored)
            manifest = json.loads(encoded)
            if set(manifest) != set(NAMES):
                raise ValueError('Incomplete manifest')
            for name in NAMES:
                pending, target = parent/name, folder/name
                old, wanted = manifest[name]
                if engine.digest(all_files[name]) != wanted:
                    raise ValueError('Manifest mismatch')
                current = file_digest(engine,target)
                staged = file_digest(engine,pending)
                if staged is not None and staged != wanted:
                    raise ValueError('Temporary file changed')
                if current != wanted:
                    if current != old or staged != wanted:
                        raise ValueError('Unexpected file before replace')
                    replace(pending,target)
                if file_digest(engine,target) != wanted:
                    raise ValueError('Unexpected file after replace')
            with db:
                db.execute('BEGIN IMMEDIATE')
                if not all(file_digest(engine,folder/name) == manifest[name][1] for name in NAMES):
                    raise ValueError('Final artifact mismatch')
                if db.execute("""DELETE FROM bundle_stage WHERE id=1 AND token=? AND state='STAGED'
                                 AND manifest=?""",(token,encoded)).rowcount != 1:
                    raise ValueError('Concurrent staging change')
        except (ValueError,TypeError,KeyError):
            with db:
                db.execute("UPDATE bundle_stage SET state='QUARANTINED' WHERE token=?",(token,))
            raise
    # Only digest-verified leftovers of this completed private stage may be removed.
    for name in NAMES:
        if file_digest(engine,parent/name) == manifest[name][1]:
            (parent/name).unlink()
    try:
        parent.rmdir()
    except OSError:
        pass
    return engine.verify(folder)


def publish(engine, folder, data, report):
    folder = Path(folder).absolute()
    if folder != folder.resolve():
        raise ValueError('Invalid private review path')
    raw = engine.encode(data)
    run = engine.digest(raw.encode())
    result = engine.encode(report)
    with closing(sqlite3.connect(folder/'demo.db')) as db:
        db.executescript(SCHEMA)
        if db.execute('SELECT 1 FROM bundle_stage').fetchone():
            recover(engine,folder)
        if any((folder/name).exists() for name in NAMES):
            engine.verify(folder)
        saved = db.execute('SELECT id,input,result,created FROM runs WHERE id=?',(run,)).fetchone()
        if saved and saved[1:3]!=(raw,result):
            raise ValueError('Stored result mismatch')
        row = saved or (run,raw,result,datetime.now(timezone.utc).isoformat())
        all_files = materialize(engine,row)
        token = secrets.token_hex(12)
        stage = folder/('.stage-'+token)
        stage.mkdir(mode=0o700)
        manifest = {}
        for name in NAMES:
            content = all_files[name]
            with (stage/name).open('xb') as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            if (stage/name).read_bytes()!=content:
                raise ValueError('Staged readback failed')
            manifest[name] = [file_digest(engine,folder/name),engine.digest(content)]
        with db:
            db.execute('BEGIN IMMEDIATE')
            if not saved:
                db.execute('INSERT INTO runs VALUES(?,?,?,?)',row)
            db.execute("INSERT INTO bundle_stage VALUES(1,?,?,?,'STAGED')",
                       (run,token,engine.encode(manifest)))
    return recover(engine,folder)
