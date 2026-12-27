"""Publish an offline, deterministic view of the checked, synthetic measurements.

    python -I -S -B -X utf8 research/evidence_report.py new-review.html
    python -I -S -B -X utf8 research/evidence_report.py new-review.html --verify

The source tree is needed to build or verify. The resulting file is standalone.
"""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import check_systems

ASSETS=HERE/'review'


def brief(report):
    """Only display aggregates, never tokens, prompts, user records or machine paths."""
    answer={key:report[key] for key in ('source_count','baseline','source','locks','desk','team','axi','catchup')}
    stages=[report['work'][name] for name in ('before','after')]
    answer['jobs']=sum(row['n'] for stage in stages for row in stage['series'])
    answer['admissions']=stages[1]['admission']
    answer['load']=[]
    for row in stages[1]['series']:
        values={k:row[k] for k in ('variant','employees','slots','peak_slots','jobs_per_s','n',
                                     'unique_ok','held','errors','timeout','worker_cpu_s')}
        for key in ('queue_ms','compute_ms','worker_ms','confirmed_ms','commit_ms'):
            values[key]=row['stats'][key]
        answer['load'].append(values)
    answer['original_worker_ms']=stages[0]['new_ms']
    answer['new_worker_ms']=stages[1]['new_ms']
    answer['recoveries']=report['work']['restarts']
    answer['capacity']=report['cost']['admission']
    answer['decisions']=report['history']['visible']
    answer['studio']={k:report['studio'][k] for k in ('grants','damaged_opened','zoom')}
    policy=report['policy']
    answer['policy']=dict(reopened=policy['reopened'],
        metrics={name:{key:policy['metrics'][name][key] for key in ('manual','n')}
                 for name in ('simple','candidate')})
    trials={}
    for name in ('transfer','regression'):
        observed=report['device'][name]
        trial={k:observed[k] for k in ('n','risk','input_tokens','output_tokens',
                                      'model_calls_including_preparation','observed_max_gpu_c')}
        trial['scores']={}
        for method,r in observed['results'].items():
            trial['scores'][method]=dict(correct=r['correct'],missed=len(r['missed']),
                extra=len(r['extra']),median=r['p50_ns']/1e6,tail=r['p95_ns']/1e6,
                calls_estimate=r['routed_calls_estimate'],screen=r['screen'])
        trials[name]=trial
    answer['device']=trials
    return answer


def asset(filename):
    src=ASSETS/filename
    if not src.is_file() or src.is_symlink() or src.resolve()!=src.absolute():
        raise ValueError('Unexpected report input')
    return src.read_text(encoding='utf8').replace('\r\n','\n').rstrip()


def render(report):
    # The whole script is hashed. No remote dependencies, eval, service workers
    # or external requests. A modified script will require a fresh build.
    data=json.dumps(brief(report),ensure_ascii=True,sort_keys=True,allow_nan=False,
                    separators=(',',':')).replace('<',r'\u003c')
    js="'use strict';\nconst evidence="+data+";\n"+asset('view.js')
    signature=base64.b64encode(hashlib.sha256(js.encode()).digest()).decode('ascii')
    html=asset('index.html')
    for key,value in (('SCRIPT_HASH',signature),('STYLE',asset('view.css')),('SCRIPT',js)):
        token='<!--'+key+'-->'
        if html.count(token)!=1:
            raise ValueError('Template conflict')
        html=html.replace(token,value)
    raw=(html+'\n').encode()
    if len(raw)>384*1024 or raw.count(b'<script>')!=1 or raw.count(b'</script>')!=1:
        raise ValueError('Output review required')
    return raw


def publish(path,verify=False):
    report=check_systems.check()
    body=render(report)
    if verify:
        if (not path.is_file() or path.is_symlink() or path.stat().st_size!=len(body)
                or path.read_bytes()!=body):
            raise ValueError('This file does not match the verified measurements and view')
    else:
        with path.open('xb') as stream:
            stream.write(body)
        if path.read_bytes()!=body:
            raise ValueError('Output readback failed')
    return dict(inputs=report['source_count'],bytes=len(body),sha256=hashlib.sha256(body).hexdigest())


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file',type=Path)
    cli.add_argument('--verify',action='store_true')
    args=cli.parse_args()
    print(json.dumps(publish(args.file,args.verify),sort_keys=True))


if __name__=='__main__':
    main()
