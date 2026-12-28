"""CIMA on a single laptop. Python 3.11+, no pip or background service required."""
import os
import sys
import pathlib
if __name__=='__main__':
    sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))

import argparse
import ctypes
import datetime as dt
import json
import shutil
import time
from engine import (CPU, HERE, LIMITS, Log, Paused, atomic, code_hash, elapsed, run, utc, writer)
from verify import verify_all, replay
from report import dashboard, publish, portfolio, STATUS
import transfer
from reviewers import discover
import radar

WEEK=7*86400
HOME=(pathlib.Path(os.environ.get('LOCALAPPDATA') or pathlib.Path.home())/'SMAX-CIMA'/'lab-v1')


def power():
    if sys.platform!='win32':return
    # ACLineStatus 0 means running on battery. Do not change power settings.
    buffer=ctypes.create_string_buffer(12)
    if not ctypes.windll.kernel32.GetSystemPowerStatus(buffer) or buffer.raw[0]!=1:raise Paused('POWER')
    mem=(ctypes.c_ulonglong*8)()
    mem[0]=64
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and mem[2]<1200*1024**2:
        raise Paused('MEMORY')


def due(log,lane):
    w=log.last(lane)
    if not w:return 1
    if not log.one(lane,w,'finish'):return w
    if w>=LIMITS['waves']:return None
    return w+1 if elapsed(log.one(lane,w,'start')['manifest']['started'])>=WEEK else 0


def housekeeping(log):
    for lane in ('cpu','ollama'):
        for w in range(1,log.last(lane)+1):
            if not (log.root/f'{lane}-{w:02d}'/'checksums.json').exists() and log.one(lane,w,'finish'):
                publish(log,lane,w)


def discover_local(tag):
    try:return discover(tag)
    except (OSError,TypeError,ValueError,KeyError,AttributeError,ArithmeticError,RecursionError,
            __import__('http').client.HTTPException):return None


def control(log):
    for key in ('STOP','PAUSE'):
        if (log.root/key).exists():raise Paused(key)
    power()


def pause_model(log,why):
    log.status('model_block',utc())
    log.status('model_failure',why)


def lane_tick(log,lane,open_first=False):
    w=due(log,lane)
    if w is None:return 'DONE'
    if not w:return 'SLEEP'
    control(log)
    model=CPU
    tag=''
    if lane=='ollama':
        if (log.root/'cpu-only').exists():return 'DISABLED'
        if log.status('model_failure') and not (log.root/'RETRY').exists():
            if log.status('model_failure')=='LIMIT_REVIEW':return 'LIMIT_REVIEW'
            if elapsed(log.status('model_block'))<3600:return 'BACKOFF'
        if (log.root/'RETRY').exists():
            (log.root/'RETRY').unlink()
            log.status('model_errors','0')
            log.status('model_failure','')
        pref=log.root/'model.txt'
        previous=log.one('ollama',log.last('ollama'),'start')
        tag=previous['manifest']['model']['name'] if previous else (
            pref.read_text(encoding='utf-8-sig').strip() if pref.is_file() else '')
        model=discover_local(tag)
        if not model:return 'NO_MODEL'
        tag=model['name']
    if lane=='ollama':
        count,total=log.spent()
        if count>=LIMITS['day_requests'] or total+140>LIMITS['day_seconds']:return 'DAILY_LIMIT'
    log.status('state_'+lane,'RUNNING')
    log.status('message','측정 중 · '+lane+' · '+str(w)+'회차')
    dashboard(log)
    timer=[0.,0.]
    def checkpoint(step):
        if step in ('test_start','test_end') and discover_local(tag)!=model:raise Paused('MODEL_CHANGED')
        if step=='before_call':
            if time.monotonic()-timer[0]>=60:
                if discover_local(tag)!=model:raise Paused('MODEL_CHANGED')
                timer[0]=time.monotonic()
            if (log.root/'cpu-only').exists():raise Paused('DISABLED')
        if step=='after_call':
            if time.monotonic()-timer[1]>=90:
                dashboard(log)
                timer[1]=time.monotonic()
            time.sleep(2)
        if step=='frozen' and lane=='ollama':log.backup()
    try:
        result=run(log,model,w,checkpoint=checkpoint,paused=lambda:control(log))
    except Paused as e:
        if str(e)=='CHECK_MODEL':
            failures=int(log.status('model_errors') or '0')+1
            log.status('model_errors',str(failures))
            pause_model(log,'LIMIT_REVIEW' if failures>=3 else 'CHECK_MODEL')
        raise
    publish(log,lane,w)
    if lane=='ollama':
        log.status('model_errors','0')
        log.status('model_failure','')
    log.status('backup', 'OK' if log.backup() else 'SKIPPED_DISK')
    print(lane,w,'verified',result['case_arm_count'],'rows /',result['calls'],'reviews',flush=True)
    return 'DONE' if w>=LIMITS['waves'] else 'SLEEP'


def open_local(path):
    if sys.platform=='win32':os.startfile(str(path))
    else:print(path,flush=True)


def loop(log,once=False,show=False):
    log.verify()
    if log.status('mode')=='pilot':raise ValueError('Use a fresh folder for regular runs.')
    housekeeping(log)
    old=''
    opened=False
    while True:
        statuses=[]
        for lane in ('cpu','ollama'):
            try:
                state=lane_tick(log,lane)
            except Paused as exc:state=str(exc)
            log.status('state_'+lane,state)
            statuses.append(state)
            if show and lane=='cpu' and not opened:
                log.status('message','CPU '+STATUS[state]+' · 모델 연결 확인 중')
                dashboard(log)
                open_local(log.root/'index.html')
                opened=True
        message='CPU '+STATUS[statuses[0]]+' · Ollama '+STATUS[statuses[1]]
        log.status('message',message)
        log.status('heartbeat',utc())
        if (log.root/'STOP').exists():
            log.status('message','사용자 정지 · START.cmd로 재개');dashboard(log);break
        if not set(statuses).intersection({'STOP','PAUSE','DISK','POWER','MEMORY'}):radar.update(log)
        dashboard(log)
        if message!=old:print(message,flush=True);old=message
        if log.last('ollama') and log.status('backup_day')!=utc()[:10] and not set(statuses).intersection({'STOP','PAUSE','DISK','POWER','MEMORY'}):
            if log.backup():log.status('backup_day',utc()[:10])
        if once or 'STOP' in statuses or statuses==['DONE','DONE']:break
        if statuses[0]=='DONE' and statuses[1] in ('NO_MODEL','DISABLED') and not log.last('ollama'):break
        for _ in range(60):
            time.sleep(5)
            if (log.root/'STOP').exists():break
            if (log.root/'RETRY').exists() and 'BACKOFF' in statuses:break
            if (log.root/'PAUSE').exists()!=('PAUSE' in statuses):break


def review_exports(log):
    import hashlib
    for lane,w in log.db.execute("SELECT lane,wave FROM events WHERE tag='finish'"):
        p=log.root/f'{lane}-{w:02d}'
        names=json.loads((p/'checksums.json').read_text(encoding='utf-8'))
        if lane=='cpu':
            d=(p/'digits.json').read_bytes()
            if hashlib.sha256(d).hexdigest()!=names['digits.json'] or json.loads(d)!=transfer.evaluate(w):
                raise ValueError('digit replay')
        for f in ('brief.md','report.html','metrics.json','manifest.json','freeze.json','examples.json','trace.jsonl.gz'):
            if hashlib.sha256((p/f).read_bytes()).hexdigest()!=names[f]:raise ValueError(f'file mismatch {p.name}/{f}')


def recover(root,snapshot):
    import sqlite3
    if not snapshot or not snapshot.is_file() or root.exists():raise ValueError('Use an existing snapshot and a NEW --home directory')
    root.mkdir(parents=True)
    shutil.copyfile(snapshot,root/'runs.sqlite')
    with writer(root):
        log=Log(root)
        try:
            print(verify_all(log))
            housekeeping(log);dashboard(log)
        finally:log.close()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command',choices=('watch','once','verify','show','pause','stop','resume','retry',
        'cpu-only','with-model','papers-on','papers-off','restore','pilot','status','backup','export'))
    cli.add_argument('--home',type=pathlib.Path,default=HOME)
    cli.add_argument('--open',action='store_true')
    cli.add_argument('--source',type=pathlib.Path)
    cli.add_argument('--waves',type=int,default=1,choices=range(1,53))
    args=cli.parse_args()
    root=args.home.resolve()
    command=args.command
    if command=='restore':return recover(root,args.source)
    if command=='pilot' and (root==HOME.resolve() or (root/'runs.sqlite').exists()):
        raise ValueError('Provide a NEW --home for the accelerated CPU pilot')
    if command=='watch' and (root/'STOP').exists():
        print('Stopped. Run START.cmd or remove the STOP flag explicitly.');return
    root.mkdir(parents=True,exist_ok=True)
    print('SMAX / CIMA 1.0    ',root,flush=True)
    if command=='show':
        if not (root/'index.html').is_file():print('Run START.cmd first.');return
        return open_local(root/'index.html')
    flags={'pause':'PAUSE','stop':'STOP','retry':'RETRY','papers-on':'literature.on','cpu-only':'cpu-only'}
    if command in flags:
        (root/flags[command]).touch()
        return
    if command in ('resume','with-model','papers-off'):
        for flag in {'resume':['STOP','PAUSE'],'with-model':['cpu-only'],'papers-off':['literature.on']}[command]:
            (root/flag).unlink(missing_ok=True)
        return
    if command=='status':
        print('report:',root/'index.html')
        print('controls:',[p.name for p in root.iterdir() if p.name in flags.values()])
        return
    with writer(root):
        log=Log(root)
        try:
            if command in ('once','watch'):
                loop(log,command=='once',args.open)
            if command=='pilot':
                log.status('mode','pilot')
                log.status('state_ollama','DISABLED')
                log.status('state_cpu','RUNNING')
                for w in range(1,args.waves+1):
                    run(log,CPU,w,salt='pilot-one' if w==1 else 'pilot-'+str(w))
                    publish(log,'cpu',w)
                    print('pilot',w,flush=True)
                log.status('state_cpu','DONE')
                log.status('message','가속 검증 · CPU 합성 실험입니다. 달력상 경과 기간이나 실제 LLM 실행을 뜻하지 않습니다.')
                dashboard(log)
                print(verify_all(log));review_exports(log)
            if command=='verify':
                print(verify_all(log));review_exports(log)
                print('PASS - journal, decisions, routes and exports')
            if command=='backup':
                log.verify()
                print('OK' if log.backup() else 'Low disk space')
            if command=='export':
                print(verify_all(log));housekeeping(log);review_exports(log);portfolio(log);dashboard(log)
                from package_lab import collect
                print(collect(log))
        except KeyboardInterrupt:
            log.status('message','사용자 중지 · 다음 실행에서 이어집니다.');dashboard(log)
        except Exception as e:
            # Never erase an invalid journal on startup. Keep only a local diagnostic.
            with (root/'errors.log').open('a',encoding='utf-8') as f:
                f.write(utc()+' '+command+' '+type(e).__name__+' '+str(e)[:200]+'\n')
            raise
        finally:log.close()


if __name__=='__main__':main()
