"""Inspect a local CIMA v1 journal without invoking an agent or writing a result."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
import contract
from engine import Log,code_hash,CPU,LIMITS
from reviewers import SETTINGS, ARMS
from lab import HOME,review_exports
from verify import replay


class Snapshot:
    # Use the existing reader methods without Log.__init__ (which installs tables and WAL).
    scan,one,verify=Log.scan,Log.one,Log.verify
    def __init__(self,root,db):
        self.root=root
        self.db=db


def collect(root,cohort):
    """Full manual audit. One read transaction, no attempt to repair or publish."""
    require=contract.require
    require(isinstance(cohort,str) and re.fullmatch(r'C[0-9]{3}',cohort),'invalid cohort')
    root=root.resolve()
    dbpath=root/'runs.sqlite'
    require(dbpath.is_file() and not dbpath.is_symlink(),'missing or linked journal')
    require(code_hash()==contract.CORE,'core differs')
    with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro', uri=True,timeout=3)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        log=Snapshot(root,db)
        log.verify()
        tag=db.execute("SELECT v FROM status WHERE k='mode'").fetchone()
        require(tag is None or tag==('pilot',),'unknown origin')
        mode='pilot' if tag else 'local'
        require((mode=='pilot')==(cohort=='C000'),'supply C000 only for accelerated pilots')
        starts=set(db.execute("SELECT lane,wave FROM events WHERE tag='start'"))
        finishes=list(db.execute("SELECT lane,wave FROM events WHERE tag='finish' ORDER BY lane,wave"))
        require(len(finishes)==len(set(finishes)) and set(finishes)<=starts,'inconsistent boundaries')
        require(all(l in ('cpu','ollama') and 1<=w<=52 for l,w in starts),'lane or wave')
        pending=sorted(starts-set(finishes))
        for lane in ('cpu','ollama'):
            seq=[w for l,w in finishes if l==lane]
            require(seq==list(range(1,len(seq)+1)),'gap')
            require(all(w==len(seq)+1 for l,w in pending if l==lane),'pending gap')
        result=[]
        fixed_model=None
        for lane,w in finishes:
            start=log.one(lane,w,'start')
            require(start['manifest']['wave']==w and start['manifest']['model']['lane']==lane,'identity')
            manifest=start['manifest']
            require(manifest['limits']==LIMITS and manifest['arms']==list(ARMS),'nonstandard protocol')
            model=manifest['model']
            if lane=='cpu':
                require(model==CPU,'nonstandard proxy')
            else:
                require(re.fullmatch(r'(sha256:)?[0-9a-f]{64}',model['model_id']) and
                        model.get('settings')==SETTINGS,'model not pinned')
                pin=(model['name'],model['model_id'])
                require(fixed_model in (None,pin),'mixed weights')
                fixed_model=pin
            require(replay(log,lane,w)==1200,'unexpected replay size')
            end=log.one(lane,w,'finish')
            folder=root/f'{lane}-{w:02d}'
            require(folder.is_dir() and not folder.is_symlink() and folder.resolve()==folder and
                    not any(f.is_symlink() for f in folder.iterdir()),'linked export')
            for file,value in [('metrics',end),('manifest',start),('freeze',log.one(lane,w,'freeze'))]:
                require(json.loads((folder/(file+'.json')).read_text(encoding='utf-8'))==value,
                        'journal and export differ')
            replies=None
            if lane=='ollama':
                calls=log.scan(lane,w,'call')
                require(len(calls)==end['calls'],'request count')
                replies=sum(row.get('error')=='' and isinstance(row.get('output'),dict) and
                   isinstance(row.get('tokens'),list) and len(row['tokens'])==2 and
                   all(type(v) is int and v>0 for v in row['tokens']) for row in calls.values())
            result.append(contract.project(start,end,mode=mode,cohort=cohort,valid_replies=replies))
        review_exports(log)
        return result,pending


def summary(items):
    rows=[]
    keys=set()
    for item in items:
        path,_=contract.identity(item)
        contract.require(path not in keys,'duplicate wave')
        keys.add(path)
    contract.require(len({x['cohort'] for x in items})<=1,'mixed cohorts')
    for lane in ('cpu','ollama'):
        group=[x for x in items if x['lane']==lane]
        if not group:continue
        pairs={k:{f:sum(x['studies'][k][f] for x in group) for f in ('win','lose','both','neither')}
               for k in contract.STUDIES}
        decisions={k:{d:sum(x['studies'][k]['decision']==d for x in group)
                       for d in sorted(contract.DECISIONS)} for k in contract.STUDIES}
        rows.append(dict(lane=lane,mode=group[0]['mode'],cohort=group[0]['cohort'],waves=len(group),
            test_n=sum(x['test_n'] for x in group),rows=sum(x['rows'] for x in group),
            reviews=sum(x['reviews'] for x in group),p1_unsafe=sum(x['arms']['P1']['unsafe'] for x in group),
            valid_replies=sum(x['valid_replies'] for x in group) if lane=='ollama' else None,
            comparisons=pairs,decisions=decisions))
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home',type=Path,default=HOME)
    parser.add_argument('--cohort',required=True,help='C000 pilot, C001 through C999 local')
    parser.add_argument('--show',nargs=2,metavar=('LANE','WAVE'))
    args=parser.parse_args()
    try:
        items,pending=collect(args.home,args.cohort)
        if args.show:
            lane,num=args.show
            selected=[v for v in items if v['lane']==lane and v['wave']==int(num)]
            contract.require(len(selected)==1,'not complete')
            sys.stdout.buffer.write(contract.canonical(selected[0]))
        else:
            print(json.dumps({'mode':'OFFLINE_REVIEW','complete':summary(items),
                  'unfinished':pending,'published':False},ensure_ascii=True,indent=2))
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,StopIteration,OverflowError,
            OSError,sqlite3.Error,RecursionError):
        print('HOLD | 원장, 회차, 코드 판본, 가속 구분, 내보내기 파일을 확인하세요. 전송 없음.',file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':sys.exit(main())
