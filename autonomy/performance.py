"""Recompute the preregistered load and restart comparisons, entirely offline."""
from pathlib import Path
from collections import defaultdict
import argparse
import gzip
import json
import re

from load_trial import BASE, GROUPS, SLOTS, percentile, require, verify


def records(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf8') as stream:
        return [json.loads(line) for line in stream]


def distribution(numbers):
    return [percentile(numbers, q) for q in (.5, .95)]


def load(rows):
    result=verify(rows)
    require(not result['header']['smoke'] and result['jobs']==7200, 'a full trial is required')
    batches={r['batch']:r for r in rows if r['type']=='batch'}
    durations=defaultdict(list)
    fixtures={}
    for row in rows:
        if row['type']!='job':
            continue
        b=batches[row['batch']]
        key=(row['batch'],row['warmup'],row['key'])
        require(key not in fixtures and re.fullmatch('[0-9a-f]{64}',row['input_id']),'input identity')
        fixtures[key]=(row['input_id'],row['workspace'],row['priority'])
        if row['warmup']:
            continue
        durations[b['variant'],b['employees'],b['slots']].append(
            row['startup_ns']+row['claim_ns']+row['compute_ns'])
    batch=list(batches.values())
    platform=dict(min_free_ram_mib=min(b['min_free_ram'] for b in batch)//1048576,
             min_free_disk_mib=min(b['min_free_disk'] for b in batch)//1048576,
             total_samples=sum(b['sample_n'] for b in batch),
             longest_sample_gap_ms=max(b['max_interval_ms'] for b in batch),
             aggregate_max_rss_mib=round(max(b['combined_peak'] for b in batch)/1048576,3),
             **result['header']['machine'])
    index={}
    for series in result['combined']:
        key=(series['variant'],series['employees'],series['slots'])
        series['stats']['claim_to_compute_end_ms']=distribution(durations[key])
        index[key]=series
    tests=[]
    for n in GROUPS:
        base=index['new',n,1]
        by_rep={r['repeat']:r for r in base['trials']}
        for slots in SLOTS[1:]:
            results=[]
            for other in index['new',n,slots]['trials']:
                ref=by_rep[other['repeat']]
                speed=other['jobs_per_s']/ref['jobs_per_s']
                latency=other['stats']['confirmed_ms'][1]/ref['stats']['confirmed_ms'][1]
                results.append(dict(repeat=other['repeat'],throughput_ratio=round(speed,5),
                                    p95_ratio=round(latency,5),within=speed>=1.1 and latency<=1.1))
            tests.append(dict(employees=n,slots=slots,within=all(r['within'] for r in results),
                              trials=results))
    old=index['old',1,1]['stats']['worker_ms'][0]
    new=index['new',1,1]['stats']['worker_ms'][0]
    for series in result['combined']:
        del series['trials']
    return dict(sha=result['header']['candidate'],observed=platform,
                old_ms=old,new_ms=new,premium_ms=round(new-old,5),within_25ms=new-old<=25,
                admission=tests,series=result['combined']),fixtures


def reboots(rows,sha):
    expected={(i,v,p) for i in range(6) for v in ('old','new')
               for p in ('compute','write','committed')}
    groups=defaultdict(list)
    for r in rows:
        i,v,p=r['repeat'],r['variant'],r['phase']
        require((i,v,p) in expected and r['warmup'] is (i==0), 'restart coverage')
        expected.remove((i,v,p))
        require(r['exit']==dict(compute=31,write=32,committed=33)[p]
                and r['before']==int(p=='committed') and r['jobs']==1
                and r['simulated_advance_s']==(1 if p=='committed' else 60)
                and r['lease_to_wait_s']==(60 if v=='new' and p!='committed' else 0)
                and r['sha']==(BASE if v=='old' else sha)
                and 0<r['tick_ns']<r['restart_ns'], 'restart outcome')
        if i:
            groups[v,p].append(r)
    require(not expected, 'missing restart')
    return [dict(variant=v,phase=p,n=len(records),
                 restart_ms=distribution([x['restart_ns'] for x in records]),
                 tick_ms=distribution([x['tick_ns'] for x in records]),
                 simulated_advance_s=records[0]['simulated_advance_s'],
                 lease_to_wait_s=records[0]['lease_to_wait_s'])
            for (v,p),records in sorted(groups.items())]


def report(before,after,restart):
    first,inputs=load(before)
    second,others=load(after)
    require(first['sha']!=second['sha'] and inputs==others,'repeated revision or mismatched workload')
    change=1-second['new_ms']/first['new_ms']
    return dict(baseline=BASE,before=first,after=second,
                improvement_pct=round(100*change,5),within=second['within_25ms'] and change>=.1,
                change_premium_ms=round(second['premium_ms']-first['premium_ms'],5),
                restarts=reboots(restart,second['sha']))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ('before','after','restart'):
        cli.add_argument(key,type=Path)
    args=cli.parse_args()
    print(json.dumps(report(records(args.before),records(args.after),records(args.restart)),
                     allow_nan=False,sort_keys=True,separators=(',',':')))


if __name__=='__main__':
    main()
