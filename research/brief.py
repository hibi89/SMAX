"""Local-only SMAX briefing. Read-only council, no vote or approval capability."""
import argparse,base64,datetime,hashlib,json,os,re,sqlite3,urllib.request,webbrowser
from contextlib import closing
from pathlib import Path

HOME=Path.home()
DB=HOME/'Documents/Codex/IL-LABS-Council/state/council.sqlite'
STORE=Path(os.environ.get('LOCALAPPDATA',HOME))/ 'SMAX-Research'
URL='https://api.github.com/repos/hibi89/SMAX/contents/index.json?ref=research-feed'
TEAM=['대표','에디슨','피터 빅셀','셜록','한스 짐머','피카소','스필버그','가우디']
STEPS={'초안':'제안자 근거 준비','검토 보류':'미해결 근거 보완','투표':'각 방에서 독립 검토 · 마감 여부는 심의실 확인',
       '대표 심사':'대표 시범 승인 검토','시범 승인':'독립 시험과 복구 확인','시범 통과':'대표 정식 승인 검토',
       '재심 필요':'변경 근거 확인','복구 필요':'적용 중단 및 복구 확인'}
def council(path=DB):
    # Mirror the local ledger's integrity check without instantiating its writer.
    last='0'*64
    state=None
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        for i,row in enumerate(db.execute('SELECT seq,at,actor,action,subject,data,digest FROM ledger ORDER BY seq'),1):
            text=json.dumps(row[:-1],ensure_ascii=False,sort_keys=True,separators=(',',':'))
            if row[0]!=i or hashlib.sha256((last+text).encode()).hexdigest()!=row[-1]:
                raise ValueError('원장 확인 필요')
            last=row[-1]
            state=row[-2]
    return summarize(json.loads(state)['cases'])

def summarize(cases):
    lines=[]
    for key,case in cases.items():
        phase=case['phase']
        if phase not in STEPS:continue
        name=key if re.fullmatch(r'[A-Za-z0-9-]{1,48}',key) else '안건'
        lines.append((phase not in ('복구 필요','대표 심사','시범 통과'),f"{name} · {int(case['rev'])}판 · {phase} — {STEPS[phase]}"))
    return [x for _,x in sorted(lines)] or ['원장에 진행 중인 안건 없음']

def route(k,path):
    if k=='members':return '대표','명단 변경과 제척 기준 확인'
    if k=='peter':return '피터 빅셀','비교 조건·재현 자료와 미검증 범위 확인'
    if k=='board' and 'joint' in path:return '셜록','공동명의 자동 상정 제외 · 반례와 독립 근거 확인'
    if k=='results':return '셜록','기존 권고의 철회·변경과 대조군 확인'
    if 'speech' in path:return '한스 짐머','음성 오류 사례와 청취 근거 확인'
    return '에디슨','단순 대안과 실험 범위 및 후속 판정 확인'

def tasks(feed,seen,member):
    out={};revisions={}
    for k,s in feed['sources'].items():
        if s.get('error'):continue
        for path,h in s['files'].items():
            who,action=route(k,path)
            if member not in ('전체','대표',who):continue
            key=k+'/'+path
            if seen.get(key)!=h:
                out[key]=who+' 담당 제안 · '+action
                revisions[key]=h
    return out,revisions

def fetch():
    req=urllib.request.Request(URL,headers={'User-Agent':'SMAX-public-brief'})
    with urllib.request.urlopen(req,timeout=12) as res:
        data=json.loads(base64.b64decode(json.load(res)['content']))
    if data['version']!=1 or len(data['sources'])!=6:raise ValueError()
    return data

def run():
    p=argparse.ArgumentParser()
    p.add_argument('--member',choices=['전체']+TEAM,default='전체')
    p.add_argument('--read',nargs=2,metavar=('DOCUMENT','BLOB'))
    p.add_argument('--open',action='store_true')
    args=p.parse_args()
    STORE.mkdir(exist_ok=True,parents=True)
    f=STORE/(args.member+'.json')
    seen=json.loads(f.read_bytes()) if f.exists() else {}
    try:feed=fetch()
    except Exception:feed={}
    try:lines=council()
    except Exception:lines=['심의 원장 미확인 · 연결 또는 이력 확인 필요']
    print(*lines,sep='\n')
    if not feed:
        print('공개 수집 상태 미확인')
        feed={'version':0,'sources':{}}
    todo,revs=tasks(feed,seen,args.member)
    if args.read:
        key,blob=args.read
        if revs.get(key)!=blob:raise SystemExit('미확인 목록과 판본이 다릅니다.')
        seen[key]=blob
        tmp=f.with_suffix('.tmp')
        tmp.write_text(json.dumps(seen),'utf8');tmp.replace(f)
        todo,revs=tasks(feed,seen,args.member)
    for k,r in todo.items():print(k,revs[k],r)
    when=datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    print('검토할 문서',len(todo),'개 · 담당 제안이며 자동 배정하지 않습니다.')
    if feed['version']!=1:lines.append('공개 수집 미확인 · 확인할 문서 수 미상')
    else:lines.append(args.member+' · 확인할 문서 '+str(len(todo))+'개 · 아래에서 문서를 선택해 담당 제안을 확인하세요.')
    data=dict(feed=feed,lines=lines,when=when,tasks=todo,member=args.member)
    html=(Path(__file__).resolve().parents[1]/'cloud/lab.html').read_text('utf8')
    js=json.dumps(data,ensure_ascii=True).replace('<',r'\u003c')
    html=html.replace('const localData=null','const localData='+js).replace('<meta charset="utf-8">',"""<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline';base-uri 'none';form-action 'none'">""")
    target=STORE/'brief.html'
    target.write_text(html,'utf8')
    if args.open:webbrowser.open(target.as_uri())
    return 0
if __name__=='__main__':raise SystemExit(run())
