"""Standalone customer AI example. Local intake and durable open-item report."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

CLI=Path(__file__).resolve().with_name('orders.py')
STORE=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'IL-LABS/SMAX-Square/orders-v1'

def call(*args):
    task=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(CLI),*args],
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    result=json.loads(task.stdout)
    if task.returncode or result.get('status')=='ERROR':
        raise ValueError(result.get('reason','CLI_ERROR'))
    return result

def cycle():
    call('scan')
    call('audit')
    result=call('sync','--consumer','example-agent')
    if not result['verified'] or result['pending']!=len(result['items']):
        raise ValueError('COUNT_MISMATCH')
    target=STORE/'open-items.json'
    tmp=STORE/(uuid.uuid4().hex+'.tmp')
    with tmp.open('x',encoding='utf8') as f:
        json.dump(result,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,target)
    return {k:result[k] for k in ('status','pending','through','processed','verified')}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--watch',action='store_true')
    args=parser.parse_args()
    while True:
        try:print(json.dumps(cycle()),flush=True)
        except (OSError,ValueError,subprocess.SubprocessError,KeyError) as exc:
            print(json.dumps(dict(status='ERROR',reason=str(exc) if type(exc) is ValueError
                                  else 'LOCAL_AGENT_STOPPED',next='KEEP_LAST_REPORT_AND_CHECK')),flush=True)
            return 1
        if not args.watch:return 0
        time.sleep(10)

if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:pass
