"""Public sources only. No checkout or execution of source documents."""
import concurrent.futures as futures, datetime, json, re, subprocess, tempfile
from pathlib import Path

SOURCES = {
    'board': ('IL-LABS','board',r'README\.md|posts/\d{3,}-[\w-]+\.md'),
    'members': ('IL-LABS','main',r'README\.md'),
    'lab': ('test-lab','main',r'README\.md|plans/\d+[-\w]+\.md'),
    'results': ('test-lab','results/v1',r'reports/[\w-]+/REPORT\.md'),
    'trend': ('test-lab','trend/v1',r'trend-lab/(?:T\d+|STATUS|REPORT)\.md'),
    'peter': ('DECALCO-LOGICAL','main',r'(?:experiments/\d+|applications/[\w-]+|benchmarks/[\w-]+|prototypes/[\w-]+|library/[\w-]+)/README\.md|discoveries/DL-\d+\.md|experiments/README\.md|graveyard/README\.md')
}

def git(path,*args):
    return subprocess.check_output(['git','-C',str(path),*args],stderr=subprocess.DEVNULL,timeout=50).decode('utf8')

def board_checks(index, paths):
    links=re.findall(r'\]\((?:\./)?(posts/[^)]+\.md)\)',index)
    ids=re.findall(r'^##\s+\[?(\d{3,})\s*·',index,re.M)
    posts=[p for p in paths if p.startswith('posts/')]
    nums=[p.split('/')[1].split('-')[0] for p in posts]
    return {'broken':len(set(links)-set(posts)),'unlisted':len(set(posts)-set(links)),
            'duplicate':len(ids)-len(set(ids))+len(nums)-len(set(nums))}

def scan(key,folder=None):
    repo,ref,pattern=SOURCES[key]
    with tempfile.TemporaryDirectory() as tmp:
        if folder is None:
            folder=Path(tmp)/'source'
            git(tmp,'clone','-q','--depth=1','--filter=blob:none','--no-checkout','--single-branch',
                '--branch',ref,'https://github.com/hibi89/'+repo+'.git',str(folder))
        head=git(folder,'rev-parse','HEAD').strip()
        paths={}
        for line in git(folder,'ls-tree','-r',head).splitlines():
            info,path=line.split('\t',1)
            if info.startswith('100644 blob ') and re.fullmatch(pattern,path,re.ASCII):
                paths[path]=info.split()[-1]
        if not paths or len(paths)>200: raise ValueError('source bounds')
        out=dict(repo=repo,ref=ref,head=head,files=paths)
        if key=='board':
            out['checks']=board_checks(git(folder,'show',head+':README.md'),paths)
        return out

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def collect(old):
    def one(k):
        try:
            item=scan(k)
            prev=old.get('sources',{}).get(k,{})
            before=prev.get('files',{})
            item['at']=now()
            item['changes']={p:(prev.get('changes',{}).get(p,item['at']) if before.get(p)==h else item['at'])
                             for p,h in item['files'].items()}
            item['removed']=sorted((set(prev.get('removed',[]))|set(before))-set(item['files']))[:100]
            return k,item
        except Exception:
            return k,{'error':True,'last':old.get('sources',{}).get(k,{}).get('at') or old.get('sources',{}).get(k,{}).get('last')}
    with futures.ThreadPoolExecutor(3) as pool:
        sources=dict(pool.map(one,SOURCES))
    return dict(version=1,checked=now(),sources=sources)

if __name__=='__main__':
    previous=Path('previous.json')
    data=collect(json.loads(previous.read_bytes()) if previous.exists() else {})
    line=json.dumps(data,separators=(',',':'))
    if len(line)>55000: raise ValueError('index requires paging')
    Path('index.json').write_text(line,encoding='ascii')
    print('Verified',sum('error' not in v for v in data['sources'].values()),'of',len(SOURCES))
