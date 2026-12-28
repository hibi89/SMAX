"""Portable local evidence with an explicit allow-list. No external publish."""
import gzip
import json
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import tempfile
import sys
if __name__=='__main__':sys.path.insert(0,str(Path(__file__).resolve().parent))
from engine import HERE,Log,utc,runkeys,code_hash
from verify import replay, require
from cases import dump,create
from report import summaries

PUBLIC=('brief.md','report.html','metrics.json','manifest.json','freeze.json','examples.json',
        'trace.jsonl.gz','checksums.json')
SOURCES='analysis cases engine lab launch package_lab radar report reviewers transfer verify'.split()


def collect(log):
    if not log.one('cpu',1,'finish') and not log.one('ollama',1,'finish'):raise ValueError('No completed wave')
    target=log.root/('CIMA-evidence-'+utc()[:19].replace(':','')+'.zip')
    tmp=target.with_suffix('.part')
    with ZipFile(tmp,'x',compression=ZIP_DEFLATED,compresslevel=6) as z:
        for name in ['portfolio.html','summary.json','timeline.csv','A17.json']:
            z.write(log.root/name,'CIMA-evidence/'+name)
        for f in [x+'.py' for x in SOURCES]+['data/NOTICE.md','data/digits.b64','README.md','RESEARCH.md']:
            if (HERE/f).is_file():z.write(HERE/f,'CIMA-evidence/src/'+f)
        folders=[]
        for lane in ['cpu','ollama']:
            for w,_ in summaries(log,lane):
                k=f'{lane}-{w:02d}'
                folders.append(k)
                for file in PUBLIC+(('digits.json',) if lane=='cpu' else ()):
                    z.write(log.root/k/file,'CIMA-evidence/'+k+'/'+file)
        z.writestr('CIMA-evidence/READ-ME.txt',
            'Open portfolio.html first. Recheck after extracting in this folder:\r\n'
            'py -3.11 -I -B -X utf8 src/package_lab.py\r\n'
            'Local evaluation, not proof of employment, authorship or independent reproduction.\r\n'
            'Review before sharing. Includes generated cases, prompts, model names, host platform, timestamps and failure traces.\r\n')
    if target.exists():raise FileExistsError(target)
    tmp.replace(target)
    return target


def recheck(root,deep=True):
    """Rebuild a temporary journal from public evidence. No model or network."""
    import hashlib
    import transfer
    from reviewers import cpu_predict,plan,validate
    from lab import review_exports
    from report import cumulative
    total=0
    obj=json.loads((root/'summary.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as d:
        journal=Log(Path(d))
        try:
            for lane in ['cpu','ollama']:
                folders=sorted(root.glob(lane+'-[0-9][0-9]'))
                if not folders:continue
                for wave,p in enumerate(folders,1):
                    require(p.name==f'{lane}-{wave:02d}','gap')
                    read=lambda name:json.loads((p/(name+'.json')).read_text(encoding='utf-8'))
                    first=read('manifest')
                    manifest=first['manifest']
                    require(manifest['wave']==wave and manifest['model']['lane']==lane,'header')
                    journal.append(lane,wave,'start','-',first)
                    frozen=False
                    with gzip.open(p/'trace.jsonl.gz','rt',encoding='utf-8') as fh:
                        for line in fh:
                            rec=json.loads(line)
                            key=rec['key']
                            split,num,arm=key.split('/')
                            if split=='test' and not frozen:
                                journal.append(lane,wave,'freeze','-',read('freeze'));frozen=True
                            x=create(wave,split,int(num),first['salt'])
                            require(x==rec['case'],'source mismatch')
                            obs=rec['observations']
                            prior=[]
                            for j,v in enumerate(obs):
                                if lane=='ollama':
                                    k=key+'/'+str(j)
                                    journal.append(lane,wave,'reserve',k,{})
                                    journal.append(lane,wave,'call',k,v)
                                elif deep:
                                    expect=cpu_predict(plan(arm,x,prior),wave,v['draw'])
                                    require(expect==v['output'] and not v['error'],'CPU result changed')
                                    prior.append(expect)
                            journal.append(lane,wave,'row',key,dict(result=rec['result'],cpu_calls=obs if lane=='cpu' else []))
                    journal.append(lane,wave,'finish','-',read('metrics'))
                    total+=replay(journal,lane,wave)
                    print('OK',p.name,flush=True)
                require(cumulative(journal,lane,summaries(journal,lane))==obj['lanes'][lane],'aggregate')
            require(total>0,'empty')
            journal.root=root
            review_exports(journal)
        finally:journal.close()
    return total


if __name__=='__main__':
    print('Verified evidence rows:',recheck(HERE.parent))
