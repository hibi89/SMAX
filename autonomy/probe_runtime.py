"""Two-connection, synthetic SYS-01 experiment. Run from the autonomy directory.

The same file can be piped to python -B - from an older checkout. No production DB.
The pause case has an explicit compute gate, not a claim about normal compute time.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter_ns
from unittest.mock import patch
import argparse
import json
import sqlite3

import local
import night


def ms(start):
    return round((perf_counter_ns() - start) / 1_000_000, 4)


def approve(folder, scheduled=True):
    at = datetime(2026, 12, 26, 20, tzinfo=night.KST)
    due = at + timedelta(hours=2)
    rev = 0
    with patch.object(night, 'instant', return_value=at):
        for action in ('hire', 'test', 'request', 'approve'):
            rev = local.transact(folder, dict(action=action, version=local.VERSION, rev=rev))['rev']
        if scheduled:
            rev = local.transact(folder, dict(action='schedule', version=local.VERSION, rev=rev,
                                 due=due.strftime('%Y-%m-%dT%H:%M'), kind='demo',
                                 period='2026-12', consent=True))['rev']
    return rev, due


def probe(path, case, gate_ms=200):
    entered, release, asking = Event(), Event(), Event()
    original = local.compute
    result = dict(path=path, case=case, gate_ms=gate_ms if case == 'pause' else None,
                  begin=None, begin_ms=None, pause_ms=None, pause_first=None, error=None)

    def gated(text):
        entered.set()
        if not release.wait(12):
            raise TimeoutError('compute gate')
        return original(text)

    def execute():
        start = perf_counter_ns()
        try:
            if path == 'manual':
                local.transact(folder, dict(action='run', version=local.VERSION, rev=rev,
                                            period='2026-12', mode='sample'))
            else:
                night.tick(local, folder, due)
        except ValueError as exc:
            if type(exc).__name__ != 'Fenced' or case != 'pause':
                raise
            result['error'] = 'FENCED'
        result['worker_ms'] = ms(start)

    def pause():
        start = perf_counter_ns()
        asking.set()
        stopped = local.transact(folder, dict(action='pause', version=local.VERSION, rev=rev))
        result['pause_ms'] = ms(start)
        if stopped['state'] != 'PAUSED':
            raise AssertionError('pause not committed')

    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rev, due = approve(folder, path == 'scheduled')
        with closing(local.connect(folder)) as db, ThreadPoolExecutor(2) as pool, \
                patch.object(local, 'compute', gated):
            if case == 'single':
                release.set()
            f = pool.submit(execute)
            try:
                if not entered.wait(10):
                    if f.done():
                        f.result()
                    raise TimeoutError('compute not reached')
                if case == 'writer':
                    db.execute('PRAGMA busy_timeout=0')
                    start = perf_counter_ns()
                    try:
                        db.execute('BEGIN IMMEDIATE')
                        result['begin'] = 'ACQUIRED'
                    except sqlite3.OperationalError as exc:
                        result['begin'] = exc.sqlite_errorname
                    finally:
                        result['begin_ms'] = ms(start)
                        db.rollback()
                elif case == 'pause':
                    p = pool.submit(pause)
                    if not asking.wait(5):
                        raise TimeoutError('pause not started')
                    try:
                        p.result(gate_ms / 1000)
                        result['pause_first'] = True
                    except TimeoutError:
                        result['pause_first'] = False
            finally:
                release.set()
            f.result(15)
            if case == 'pause':
                p.result(15)
            result['jobs'], result['case_log'] = db.execute(
                'SELECT (SELECT count(*) FROM jobs),(SELECT count(*) FROM case_log)').fetchone()
            if result['jobs']:
                report = local.report(db.execute('SELECT * FROM jobs').fetchone())
                line, = report['lines']
                proof = {r['id'] for r in line['proof']}
                if (line['net'], line['due'], line['bill'], line['difference'], report['payments']) != (
                        95, 2280000, 2400000, 120000, 0) or not {'RT1', 'I11'} <= proof:
                    raise AssertionError('control output')
            result['integrity'] = db.execute('PRAGMA quick_check').fetchone()[0]
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--gate-ms', type=int, default=200)
    parser.add_argument('--expect', choices=('old', 'new'), required=True)
    args = parser.parse_args()
    failures = []
    for trial in range(args.repeat + 1):
        for path in ('scheduled', 'manual'):
            for case in ('single', 'writer', 'pause'):
                row = probe(path, case, args.gate_ms)
                row.update(trial=trial, warmup=not trial, variant=args.expect)
                old = args.expect == 'old'
                count = int(case != 'pause' or old)
                ok = (row['integrity'] == 'ok' and row['jobs'] == row['case_log'] == count
                      and (case != 'writer' or row['begin'] == ('SQLITE_BUSY' if old else 'ACQUIRED'))
                      and (case != 'pause' or row['pause_first'] == (not old)))
                print(json.dumps(dict(row, ok=ok), sort_keys=True), flush=True)
                if not ok:
                    failures.append((trial, path, case))
    if failures:
        raise SystemExit('invariants failed: ' + str(failures))


if __name__ == '__main__':
    main()
