"""Offline evidence replay. No network, model, local DB, psutil, Edge or Git needed.

This checks saved observations and recomputes their metrics. It does not turn
an unperformed test into a pass, nor establish an independent assessment.
"""
from collections import Counter
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import math
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'research'),str(ROOT/'autonomy')]
import compare_axi_local
import compare_runtime
import desk_trial
import device_trial
import intent_trial
import model_trial
import performance
import probe_teams
from model_trial import require, unique

EVIDENCE=ROOT/'docs'/'autonomy'/'systems'/'evidence'
REVISIONS={
    "first_lock": "e645a1fa9ec50dcf624f1fdbd8c78959d093c680",
    "ids": "18c82e1e59ded114ef42b882a00296aad9f6b14d",
    "bora": "87002888e8d16227d3c126baccb140cbc3f97ff5",
    "team": "6ee56ee51757aee6de5fd2a27b3d450008f8bbcb",
    "load1": "5732a252f4af120833e009aa46964f6e66fd1b92",
    "load2": "f22278a24090f541e8b83c8a6f89a353f7546934",
    "axi": "f916b37237a50519aba0cb978fd9a01ba0b25fb4",
    "desk": "ba94b2a8d99016a91465635fd6d0e57dfb9d1b5d",
    "cpu": "280967d327d54626f48bf30210e0d0ec0334d615",
    "gpu": "930fce1207649321d5826f973fe11b7076ecbb19",
    "bad_device": "d2ca22a8f648b4fdd2a69cdb5273c6ac9f7ba97e",
    "transfer": "8a98936a3806dcecdb2303eb2352798075e7757f",
    "grants": "3f16d4039495eb07aa842642179226ab24693ed9",
    "restore": "c1d93d9ae702de2b5e7e352f155b5daeda901f71",
    "zoom": "c456006d03467bb318e89fd1da937bb9a4f46533",
    "capacity": "e1cc62b61a6cf5f2eb418f72125ef438c9be3a43",
    "history": "54865ef5691c6a2883f279dc10dea98ca39d4635",
    "revision": "09303602271358715e5de23d03a506259042458a",
    "due": "ac0d66e707be0ba34d20dad86e0252f2da8412ae",
    "repeat": "70095e219f752ee42438042029f0421ad63aac8d",
    "clock": "9b9eb84b5c4bab6c668bed73623ef776c31643f9"
}


def reject_number(_):
    raise ValueError('not a finite JSON value')


def parse(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=reject_number)


def snapshot(store=EVIDENCE):
    # Hash raw text with normalized line endings; check compressed input unchanged.
    files={}
    for folder in sorted(set(REVISIONS.values())):
        for path in sorted((store/folder).glob('*.jsonl*')):
            require(path.is_file() and not path.is_symlink() and path.stat().st_size<=4_000_000,
                    'source file')
            data=path.read_bytes()
            if path.suffix!='.gz':
                data=data.replace(b'\r\n',b'\n')
            files[path.relative_to(store).as_posix()]=hashlib.sha256(data).hexdigest()
    return files


def source(key,file='metrics.jsonl'):
    path=EVIDENCE/REVISIONS[key]/file
    if path.suffix=='.gz':
        with gzip.open(path,'rb') as stream:
            data=stream.read(4000001)
    else:
        data=path.read_bytes()
    require(len(data)<=4000000,'oversize source')
    return [parse(line) for line in data.splitlines()]


def duration(n):
    return type(n) in (int,float) and math.isfinite(n) and n>=0


def check_locks(rows,candidate):
    sequence=['old','new','new','old']
    plan=[(block,path,mode,i) for block in range(4) for i in range(11)
          for path in ('scheduled','manual') for mode in ('single','writer','pause')]
    for planned,r in zip(plan,rows,strict=True):
        block,mode,i=r['block'],r['case'],r['trial']
        key=(block,r['path'],mode,i)
        require(type(block) is int and type(i) is int and key==planned and
                r['variant']==sequence[block] and r['warmup'] is (i==0),
                'lock crossover coverage')
        new=r['variant']=='new'
        expected=int(mode!='pause' or not new)
        require(r['sha']==(candidate if new else performance.BASE)
                and r['jobs']==r['case_log']==expected and r['integrity']=='ok' and r['ok'] is True,
                'publication outcome')
        error='FENCED' if not expected and r['path']=='manual' else None
        require(type(r['jobs']) is int and type(r['case_log']) is int and r['error']==error,
                'exception or invalid job count')
        require(duration(r['worker_ms']), 'worker clock')
        if mode!='pause':
            require(r['pause_ms'] is r['pause_first'] is r['gate_ms'] is None,'extra pause')
        if mode!='writer':
            require(r['begin'] is r['begin_ms'] is None,'extra contention')
        if mode=='pause':
            require(r['pause_first'] is new and duration(r['pause_ms']) and r['gate_ms']==200,
                    'pause lost or changed gate')
        if mode=='writer':
            require(r['begin']==('ACQUIRED' if new else 'SQLITE_BUSY') and duration(r['begin_ms']),
                    'writer outcome')
    return list(compare_runtime.summary(rows))


def check_load():
    before=source('load1','jobs.jsonl.gz')
    after=source('load2','jobs.jsonl.gz')
    recomputed=performance.report(before,after,source('load2','restart.jsonl'))
    for name,stage in (('load1','before'),('load2','after')):
        measured=recomputed[stage]
        summaries=source(name)
        expected=[dict(kind='configuration',sha=REVISIONS[name],baseline=performance.BASE,
                       **measured['observed'])]
        expected.extend(dict(kind='workload',**v) for v in measured['series'])
        expected.extend(dict(kind='admission',**v) for v in measured['admission'])
        require(measured['sha']==REVISIONS[name] and summaries==expected,'wrong load aggregate')
    return recomputed


def check_policy():
    public,evaluation,approval,healthy,drill=source('bora')
    require(public['added']==18 and public['preserved']==19 and public['linked']==14 and
            len(public['manual'])==4 and not public['sent'],'public example')
    data=evaluation['metrics']
    require(set(data)=={'current','candidate','simple'},'missing comparator')
    for item in data.values():
        require(item['n']==180 and item['linked']+item['manual']==180 and item['risk_n']==50
                and item['false_links']==item['risk_misses']==0, 'risk sample')
    require(approval['case']=='A20' and healthy['result']=='ACTIVE' and drill['result']=='ROLLED_BACK'
            and drill['policy']['version']==evaluation['base_version'] and
            drill['check']['metrics']['risk_misses']==1 and
            drill['reopened']==sum(r['check']['metrics']['linked'] for r in (healthy,drill)),
            'wrong rollback')
    return dict(public=public,metrics=data,reopened=drill['reopened'])


def check_cost():
    sample,=source('load2','budget.jsonl')
    audit=sample['ledger']
    require(audit['attempts']==3 and audit['unsettled']==0
            and audit['charged_micro']==sample['model_calls']==sample['external_actions']==0
            and sample['admission']['pending']==sample['admission']['running']==0,'quota outcome')
    counts=Counter('executed' if r.get('steps') else r['state'] for r in sample['outputs'])
    require(counts=={'RESOURCE_EXHAUSTED':7,'executed':3},'incorrect oversubscription')
    return dict(admission=dict(counts),ledger=audit)


def check_model():
    cpu=source('cpu')
    model_trial.check_prefix(cpu)
    require(cpu[-1]['kind']=='hold' and cpu[-1]['balance']['attempts']==0 and
            cpu[-1]['free_mib']<cpu[-1]['minimum_mib'],'preflight result')
    partial=source('cpu','partial.jsonl')
    require(len(partial)==8 and partial[0]['digest']==model_trial.PIN and
            [r['id'] for r in partial[1:]]==[q['id'] for q in [model_trial.PREP,*model_trial.inputs()[:6]]],
            'mixed rehearsal')
    settings,=source('bad_device','settings.jsonl')
    device_trial.validate_device(settings)
    gate,=source('bad_device')
    require(settings['offloaded']==37 and gate==dict(offload_request=37,requests=0,ready=False,
            reason='WARMUP_GRAPH'), 'failed device gate')
    return dict(incomplete_desktop_calls=len(partial)-1,desktop_status=cpu[-1]['kind'],
          broken_device=gate,original=device_trial.review(source('gpu')),
          regression=intent_trial.review(source('transfer','regression.jsonl')),
          transfer=intent_trial.review(source('transfer')))


def screen_results(rows,old):
    meta,*screens=rows
    require(meta['sha']==REVISIONS['restore' if old else 'zoom']
            and meta['external']==meta['script_errors']==0
            and meta['views']==len(screens)==80,'browser provenance')
    needed={(width,factor,name) for width in (360,390,768,1366,1920) for factor in (1,2)
            for name in ('home','decisions','people','work','market/workers','lab/practice','reports','keys')}
    failures=0
    for screen in screens:
        key=(screen['width'],screen['zoom'],screen['view'])
        require(key in needed and screen['px']*key[1]==key[0] and screen['dpr']==key[1],
                'zoom coverage')
        needed.remove(key)
        errors=screen['issues']
        require(isinstance(errors,list),'layout observation')
        broken=old and (screen['px']<200 or (key[2]=='keys' and screen['px']<=1080))
        require(bool(errors)==broken,'unexpected layout outcome')
        failures+=bool(errors)
    require(not needed and failures==meta['issues'],'summary disagreement')
    return dict(tested=len(screens),failed=failures)


def paired(rows,cases,previous,current):
    require(len(rows)==2*len(cases),'paired count')
    for i,row in enumerate(rows):
        prior=i<len(cases)
        case=cases[i%len(cases)]
        require(row['case']==case and row['sha']==(previous if prior else current),
                'wrong revision or scenario')
        yield prior,case,row


def check_studio():
    admissions=[]
    for old,case,row in paired(source('grants'),('same','office','market','receipt'),
                                '0888591871fa858e5ab52cf1821cd34d21d3b7aa',REVISIONS['grants']):
        blocked=case!='same' and not old
        why='SIMULATION_CHANGED' if case=='receipt' else 'POLICY_CHANGED'
        require(row['outputs']==row['open_decisions']==int(not blocked)
                and row['incidents']==int(blocked) and row['queued']==0
                and row['grant']==('BLOCKED' if blocked else 'ACTIVE')
                and row.get('recovered')==(1 if blocked else None)
                and row['reason']==(why if blocked else None)
                and row['observed']==('FAIL' if old and case!='same' else 'PASS'),'grant evidence')
        if case!='same':
            admissions.append(row['outputs'])
    wrongly_opened=[]
    why={'summary':'Case summary mismatch','gap':'Case history gap','closing':'CORRUPT_CLOSE'}
    for old,case,row in paired(source('restore'),('valid','summary','closing','gap'),
                               REVISIONS['grants'],REVISIONS['restore']):
        require(row['passed'] is (not old or case=='valid') and row['original']==2
                and row['launchable'] is (old or case=='valid')
                and row['reason']==(None if old else why.get(case)),'restore evidence')
        if case!='valid':
            wrongly_opened.append(row['launchable'])
    drill,=source('restore','kit.jsonl')
    require(drill['history_equal'] and drill['receipt_checked'] and drill['old_permission']=='BLOCKED'
            and drill['old_queue']==0 and (drill['before'],drill['after'])==(2,3)
            and drill['old_compatible']==dict(jobs=1,case_events=1)
            and drill['physical_second_pc']=='NOT_RUN','restore evidence scope')
    forecast,resumed,changes,*races=source('capacity')
    capacity=forecast['example']
    require(forecast['same_snapshot'] and capacity['outbound']==capacity['waiting']==0
            and [r['result'] for r in capacity['scenarios']]==
                ['ALLOW','CHECK_BUDGET','DEFER_OPTIONAL','CALL_LIMIT','BYTE_LIMIT']
            and resumed['amounts']==[120000,0] and resumed['second']=='CALL_LIMIT'
            and resumed['same_snapshot'] and resumed['sockets']==resumed['dns']==0
            and resumed['outputs']==2 and resumed['closed']==1 and changes['sampled']==60
            and changes['used']+changes['unchanged']==60 and changes['used']==6
            and len(races)==32 and all(r==dict(shared=i,results=['CALL_LIMIT','CHECK_BUDGET'],used=10)
                                       for i,r in enumerate(races)),'quota observations')
    return dict(grants=[sum(admissions[:3]),sum(admissions[3:])],
                damaged_opened=[sum(wrongly_opened[:3]),sum(wrongly_opened[3:])],
                zoom=[screen_results(source('zoom','before.jsonl'),True),
                      screen_results(source('zoom'),False)],
                drill=drill,status=dict(races=len(races),changes=changes,resumed=resumed))


def check_history():
    old,new=source('history')
    wanted=dict(runs=34,bookings=18,events=34,stop=1,drafts=105,audit=127)
    original=dict(runs=15,bookings=15,events=30,stop=0,drafts=100,audit=50)
    require(old['sha']=='0f2971067d80401a6d1be6be5203687595fa2d33' and new['sha']==REVISIONS['history']
            and old['expected']==new['expected']==wanted and old['actual']==original
            and new['actual']==wanted and not old['passed'] and new['passed']
            and old['external']==new['external']==old['issues']==new['issues']==0,
            'missing or conflicting history')
    restored,=source('history','upgrade.jsonl')
    require(restored['baseline']==performance.BASE and restored['original_unchanged']
            and restored['predecessor_readable'] and restored['mapped_jobs']==2
            and restored['before']==['done','cancelled','pending']
            and restored['after']==['done','cancelled','cancelled']
            and restored['fresh_approval_required'] and restored['restarts']==2,'copy evidence')
    return dict(visible=[original,wanted],upgrade=restored)


def check_revisions(rows,current):
    """The old and corrected job counts are both part of this experiment."""
    expected={
        'new_base':('TRACKING',1,'fenced','blocked'),
        'new_lost':('OPEN',2,'fenced','blocked'),
        'same_credit':('CLOSED',2,'ok','same'),
        'receipt_only':('CLOSED',2,'ok','same'),
        'different_period':('CLOSED',3,'ok','same'),
        'newer_booking':('TRACKING',2,'fenced','blocked'),
        'older_booking':('CLOSED',3,'ok','same'),
        'old_catchup':('CLOSED',3,'ok','same'),
    }
    before={
        'new_base':('CLOSED',2,'ok','same',2),
        'new_lost':('OPEN',2,'fenced','new',3),
        'newer_booking':('CLOSED',3,'ok','same',3),
        'old_catchup':('CLOSED',3,'ok','new',4),
    }
    counts=[0,0]
    require(len(rows)==2*len(expected),'revision coverage')
    for pos,r in enumerate(rows):
        side,k=divmod(pos,len(expected))
        name=tuple(expected)[k]
        reference=expected[name]
        good=side==1 or name not in before
        phase,n,late,retry,end=(*reference,reference[1]) if good else before[name]
        require(type(r['outputs']) is int and type(r['after_retry']) is int
                and type(r['live']) is int and r['live']==0 and r['corrupt'] is False,
                'revision integrity')
        require(r['sha']==(current if side else '08549645749bc9d7296af676378f4dc01482ceff')
                and r['case']==name and (r['phase'],r['outputs'],r['late'],r['retry'],r['after_retry'])
                ==(phase,n,late,retry,end) and r['final']==(phase if good else 'CLOSED')
                and r['observed']==('PASS' if good else 'FAIL'),'revision outcome')
        counts[side]+=int(not good)
    return counts


def check_bookings(rows,recovery):
    names=('intact','time','audit','revision','receipt','source','period')
    errors=[0,0]
    require(len(rows)==2*len(names),'booking coverage')
    for i,r in enumerate(rows):
        side,j=divmod(i,len(names))
        accepted=int(j==0 or not side)
        failed=bool(accepted and j)
        require(r['case']==names[j] and r['sha']==REVISIONS['due' if side else 'revision']
                and type(r['outputs']) is int and r['outputs']==accepted and type(r['incidents']) is int
                and r['incidents']==1-accepted and r['status']==('done' if accepted else 'issue')
                and r['observed']==('FAIL' if failed else 'PASS'),'booking outcome')
        errors[side]+=int(failed)
    require(recovery['browser_and_server_closed'] is True and recovery['real_lease'] is True
            and recovery['premature_attempt']=='IN_PROGRESS' and recovery['third_process']=='IDLE'
            and recovery['lease_s']==60 and duration(recovery['restart_after_exit_s'])
            and recovery['restart_after_exit_s']>=59 and duration(recovery['drain_s'])
            and recovery['drain_s']>0,'real lease')
    facts=dict(attempts=7,booked=7,unique_confirmations=6,pending_future=1,cases=1,
               amount_krw=120000,payments=0,external=0,page_errors=0,outputs_before=0,reopened_reports=6)
    require(all(type(recovery[k]) is int and recovery[k]==v for k,v in facts.items()),'reopened reviews')
    workers=recovery['workers']
    require(len(workers)==2 and all(w['workspace']=='north' and w['exit']==0 and
        w['status'] in ('DONE','IDLE') and w['reason']=='NO_DUE' and type(w['confirmed']) is int
        and type(w['claimed']) is int and 0<=w['confirmed']==w['claimed'] and w['due_remaining']==0
        and (w['status']=='DONE')==(w['confirmed']>0) for w in workers)
        and sum(w['confirmed'] for w in workers)==recovery['unique_confirmations'],'two workers')
    return dict(unapproved=errors,lease_s=recovery['lease_s'],wall_s=recovery['drain_s'],
                restart_s=recovery['restart_after_exit_s'],**facts)


def check_clock(rows):
    """Count false confirmations, and verify the same-instant control on both builds."""
    plan=('manual_rewind','before_commit','after_renew','second_renew','after_expiry','same_instant')
    require(len(rows)==2*len(plan),'clock denominator')
    wrong=[0,0]
    for i,row in enumerate(rows):
        after,k=divmod(i,len(plan))
        name=plan[k]
        accepted=1 if not after or name=='same_instant' else 0
        passed=bool(after or name=='same_instant')
        require(row['sha']==(REVISIONS['clock'] if after else '73c3c0eea9a2a5f83482ebef0ce9a3c568db6af0')
                and row['case']==name and type(row['accepted']) is int and row['accepted']==accepted
                and row['observed']==('PASS' if passed else 'FAIL'),'clock decision')
        wrong[after]+=int(accepted and name!='same_instant')
        if name in ('manual_rewind','same_instant'):
            require(row['outputs']==2 and row['phase_after']==('CLOSED' if passed else 'TRACKING')
                    and row['prior_health']==('CLOCK_CHANGED' if after and name=='manual_rewind' else 'NEVER'),
                    'clock recovery')
        else:
            code='EXPIRED' if name=='after_expiry' else 'CLOCK_REVERSED'
            renewal=bool(not after and name=='second_renew') if k in (3,4) else None
            require(row['extra_renewal'] is renewal and row['reason']==(code if after else 'VERIFIED')
                    and type(row['outputs']) is type(row['attempts']) is int
                    and row['outputs']==1 and row['attempts']==after+1,'clock lease')
    return wrong


def check_catchup():
    a=check_revisions(source('revision'),REVISIONS['revision'])
    b=check_revisions(source('due','revisions.jsonl'),REVISIONS['due'])
    require(a==b,'recheck differs')
    recovery,=source('due','recovery.jsonl')
    return dict(revisions=b,clock=check_clock(source('clock')),**check_bookings(source('due'),recovery))


def check():
    files=snapshot()
    reference=parse((EVIDENCE/'raw-digests.json').read_bytes())
    require(files==reference,'raw file inventory or digest changed')
    original=check_locks(source('first_lock'),REVISIONS['first_lock'])
    candidates=check_locks(source('load2','locks.jsonl'),REVISIONS['load2'])
    broken,fixed=source('ids')
    require(broken['keys']==1 and broken['observed']=='FAIL' and fixed['keys']==fixed['stores']==4
            and fixed['observed']=='PASS','id regression')
    dashboard=source('desk')
    require(all(x['sha']==(desk_trial.PREVIOUS if x['variant']=='before' else REVISIONS['desk'])
                for x in dashboard),'changed browser revision')
    return dict(source_count=len(files),baseline=performance.BASE,source=REVISIONS,
          locks=dict(initial=original,second=candidates,
                     integrated=check_locks(source('history','locks.jsonl'),REVISIONS['history']),
                     corrected=check_locks(source('repeat','locks.jsonl'),REVISIONS['repeat']),
                     current=check_locks(source('clock','locks.jsonl'),REVISIONS['clock'])),
          catchup=check_catchup(),
          history=check_history(),work=check_load(),cost=check_cost(),
          policy=check_policy(),team=probe_teams.verify(source('team')),
          desk=desk_trial.summary(dashboard,20),axi=compare_axi_local.summary(source('axi')),
          device=check_model(),studio=check_studio(),scope='LOCAL_SYNTHETIC_EVIDENCE_ONLY')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--json',action='store_true')
    args=cli.parse_args()
    data=check()
    if args.json:
        print(json.dumps(data,sort_keys=True,allow_nan=False))
    else:
        print('Verified',data['source_count'],'synthetic metric files.')
        print('Recomputed five lock crossovers, 14400 jobs, 36 restarts and desktop UI timings.')
        print('Rechecked ordering, booking approval and the real lease after an interrupted worker.')
        print('Preserved CPU and device stops. Reviewed inference, quota, AXI and team decisions.')
        print('Does not run an external audit, second-PC restore, service or deployment.')


if __name__=='__main__':
    main()
