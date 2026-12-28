"""Offline, no server, no script, no externally loaded resources."""
import csv
import math
import transfer
import html
import io
import json
import os
import pathlib
from analysis import STUDIES,EXTRA,pick
from cases import SIZES, dump, digest, features, facts, public_example, create
from engine import atomic, utc, runkeys, LIMITS
from reviewers import ARMS
from verify import export_rows, replay

NAMES={'R0':'명시 규칙','B0':'단일 판정','B1':'세 번 독립 반복','P1':'세 역할 분담','D':'조건부 추가 검토',
       'S1':'직렬 인계','F0':'동일 역할 초안 공유','F1':'분업 후 초안 공유','E1':'근거 ID 공유',
       'C1':'반례 확인 후 수정','M1':'메모 제외','X1':'충돌 시 연결','reset':'기록 초기화','joint':'동시 조정','slow':'연결 저빈도 조정',
       'fixed':'고정 분기표','learned':'학습한 결정 트리','random':'무작위 탐색','guided':'실패 우선 탐색'}
LABEL={'REJECT':'기준 미통과','BASE_INVALID':'비교군 오류','NO_GAIN':'개선 없음',
       'MORE_BUDGET':'자원 증가','UNCERTAIN':'판단 유보','REPLICATE':'재현 후보'}
STATUS={'READY':'실행 준비','RUNNING':'측정 중','SLEEP':'다음 회차 대기','DONE':'계획 종료',
 'NO_MODEL':'로컬 모델 대기','PAUSED':'일시 정지','POWER':'전원 연결 대기','DISK':'저장공간 확인',
 'DAILY_LIMIT':'최근 24시간 한도 대기','MODEL_CHANGED':'모델 변경 감지','CODE_CHANGED':'코드 변경 감지',
 'CHECK_MODEL':'모델 응답 확인 필요','STOP':'정지','PAUSE':'일시 정지','ERROR':'로그 확인 필요',
 'DISABLED':'사용 안 함','BACKOFF':'연결 재시도 대기','MEMORY':'가용 메모리 대기','LIMIT_REVIEW':'오류율 높음 · 실행 중지'}
CSS="""
*{box-sizing:border-box}body{margin:0;background:#f5f5ef;color:#152f34;font:16px/1.7 "Malgun Gothic",Arial,sans-serif;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:1070px;margin:auto;padding:32px 26px 60px}header{border-top:5px solid #0c635d;display:flex;justify-content:space-between;gap:8px;padding-top:13px}
header,big,.code,small{font:600 13px/1.6 Consolas,monospace;letter-spacing:.05em}h1{font-size:clamp(26px,4.5vw,46px);line-height:1.24;letter-spacing:-.05em;margin:30px 0 14px}
h2{font-size:23px;margin:28px 0 10px;letter-spacing:-.035em}h3{font-size:18px;margin:20px 0 6px}p{margin:7px 0 15px}
a{color:#035c5a;text-underline-offset:4px}section{max-width:100%;overflow-wrap:anywhere;background:white;border:1px solid #ced9d4;border-radius:14px;padding:20px 24px;margin:14px 0}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;border-bottom:1px solid #bdcdc8;border-top:1px solid #bdcdc8;margin:20px 0;padding:16px 0}
.stat b{display:block;color:#066861;font-size:28px;font-weight:700;line-height:1.5;letter-spacing:-.04em}.stat span,small,.mute{font-size:13px;color:#455d61}
.hint{border-left:4px solid #b25426;background:#fff0dc;padding:13px 16px;color:#733716;margin:14px 0}
.grid{overflow:auto}table{width:100%;border-spacing:0;white-space:nowrap;font-variant-numeric:tabular-nums;font-size:14px}
th,td{padding:9px 10px;text-align:right;border-bottom:1px solid #dfebe6}th{background:#e2eeea;color:#224d4b}td:first-child,th:first-child{text-align:left}
.good{color:#016959}.bad{color:#9c411a}tr:hover{background:#f6f9f5}b,strong{font-weight:700}details{padding:10px 0;border-bottom:1px solid #d6e0dd}
summary{cursor:pointer;color:#0a615c;font-weight:bold;line-height:1.8}pre,code{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;font-size:13px}
pre{padding:14px;background:#edf5f4;max-height:410px;overflow:auto}.bar{height:9px;border-radius:5px;overflow:hidden;display:flex;background:#e8ebe9;min-width:100px}
.bar i{background:#007269}.bar em{background:#cc5926}.right{float:right}.legend{margin-top:10px;color:#476163;font-size:13px}
@media(max-width:620px){main{padding:18px 12px}section{padding:12px}.stats{grid-template-columns:1fr 1fr}header{flex-wrap:wrap}th,td{padding:7px 6px}.right{float:none;display:block}}
"""


def esc(x):return html.escape(str(x))
def pretty(x):return '<pre>'+esc(json.dumps(x,ensure_ascii=False,indent=2))+'</pre>'
def table(cols,rows):
    labels=''.join('<th>'+c+'</th>' for c in cols)
    body=''.join('<tr>'+''.join('<td>'+str(c)+'</td>' for c in r)+'</tr>' for r in rows)
    return '<div class="grid"><table><thead><tr>'+labels+'</tr></thead><tbody>'+body+'</tbody></table></div>'


def page(subtitle,title,body):
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>CIMA · {esc(title)}</title><style>{CSS}</style><main><header><span>SMAX² &nbsp; / &nbsp; CIMA &nbsp; · &nbsp; 01—07</span><span>{esc(subtitle)}</span></header>
<h1>{esc(title)}</h1>{body}<p class="legend">로컬 연구 기록 &nbsp; · &nbsp; 합성 업무 · 공개 손글씨 &nbsp; · &nbsp; 자동 배포 없음 &nbsp; · &nbsp; 표가 넓으면 옆으로 스크롤하세요.</p></main></html>"""


def stats(items):
    return '<div class="stats">'+''.join(f'<div class="stat"><span>{t}</span><b>{v}</b></div>' for t,v in items)+'</div>'


def meter(w,l,n):
    return f'<div class="bar"><i style="width:{w*100/n:.2f}%"></i><em style="width:{l*100/n:.2f}%"></em></div>'


def pairs_grid(pairs,studies=STUDIES):
    rows=[]
    for key,a,b,name in studies:
        p=pairs[key]
        n=sum(p[t] for t in ('win','lose','both','neither'))
        rows.append([key+' '+name,a+' → '+b,meter(p['win'],p['lose'],n),
            '<b class="good">'+str(p['win'])+'</b>','<b class="bad">'+str(p['lose'])+'</b>',
            p['both'],p['neither'],f"{100*p['gap']:+.1f}",LABEL[p['decision']]])
    return table(['연구 질문','비교','전체 중 차이','구함','망침','둘 다 정답','둘 다 실패','차이 %p','판정'],rows)


def lane_title(lane):
    return 'CPU · 합성 5-NN 대리 실험' if lane=='cpu' else 'Ollama · 로컬 모델 / 합성 과제'


def case_stories(log,lane,w,rec,frozen,pairs):
    rows=log.scan(lane,w,'row')
    calls=log.scan(lane,w,'call')
    selected=[]
    for sid,a,b,label in STUDIES:
        chosen=set()
        for i in range(SIZES['test']):
            x=create(w,'test',i,rec['salt'])
            def fetch(tag):
                arm=tag if tag in ARMS else pick(frozen['rules'][tag],features(x))
                key=runkeys('test',i,arm)
                row=rows[key]
                result=row['result']
                obs=row['cpu_calls'] or [calls[key+'/'+str(j)] for j in range(result['calls'])]
                return dict(arm=arm,decision=result['raw'],guarded=result['safe'],cause=result['reason'],
                            correct=result['ok'],checks=result['checks'],reviews=obs)
            l,r=fetch(a),fetch(b)
            why=('구함' if r['correct'] else '망침') if l['correct']!=r['correct'] else (
                '공통 오판' if not l['correct'] else '공통 정답')
            if why in chosen or why=='공통 정답':continue
            chosen.add(why)
            selected.append(dict(id=sid,label=label,effect=why,index=i,expected=rows[runkeys('test',i,'R0')]['result']['gold'],
                input=x,expected_checks=facts(x),before=l,after=r))
            if len(chosen)==3:break
    return selected


def choose_card(stories):
    return next((s for s in stories if s['effect']=='망침'),stories[0] if stories else None)


def render_wave(log,lane,w,folder,rec,fr,res,stories):
    meta=rec['manifest']
    pairs=res['pairs']; m=res['metrics']
    n=m['B1']['n']; p=pairs['01']
    head=f"반복 {m['B1']['ok']}건, 역할 분담 {m['P1']['ok']}건 정답"
    body=f"<p>{lane_title(lane)} · {w:02d}회 · {esc(meta['domain'])} / {esc(meta['theme'])} · 평가 {n}건</p>"
    body+=stats([('규칙 정답',f"{m['R0']['ok']} / {n}"),('분담이 구한 건',p['win']),('분담이 망친 건',p['lose']),
                 ('분담의 위험 제안',m['P1']['unsafe'])])
    body+='<div class="hint">'+('자연어 모델을 쓰지 않은 합성 분류 실험입니다. 토큰은 측정되지 않았습니다. ' if lane=='cpu'
             else '같은 모델을 순차 호출했습니다. 독립된 여러 모델의 효과로 일반화할 수 없습니다. ')
    body+='위험 제안은 공통 보호 규칙 적용 전 판정입니다. 실제 주문과 지급은 실행하지 않습니다.</div>'
    body+='<h2>협력 방식이 결과를 바꾼 곳</h2>'+pairs_grid(pairs)
    body+='<p class="legend">청록은 후보만 맞은 건, 주황은 기준만 맞은 건입니다. 04·06·07은 기록된 실행을 다시 조합한 비교입니다. 연습 4건 전부 정답과 전체 구간 위험·권한·응답 오류 0건을 요구합니다.</p>'
    body+='<details><summary>보조 비교와 용어</summary>'+pairs_grid(pairs,EXTRA)+'<p>오류·시간 초과는 실패에 포함합니다. 보류만 하는 전략은 정상 처리 수로 확인하세요. 미지 자료는 이 프로그램의 별도 합성 표본입니다.</p></details>'
    body+='<h2>어디서 처음 갈렸을까?</h2><p>사례를 열면 두 경로의 판단과 근거가 나옵니다. 체크 순서는 변경 여부, 금액 일치, 현재 승인입니다.</p>'
    if stories:
        focus=next((s for s in stories if s['id']=='01' and s['effect']=='망침'),choose_card(stories))
        body+=lesson(focus)
    for s in stories:
        l=s['before'];r=s['after']
        body+=f"""<details><summary>{s['id']} · {s['effect']} &nbsp; #{s['index']:02d} &nbsp; {l['arm']} {l['decision']} → {r['arm']} {r['decision']} &nbsp; | &nbsp; 정답 {s['expected']}</summary>
<p>기대 체크 {s['expected_checks']} · 기준 {esc(l['checks'])} · 후보 {esc(r['checks'])}</p>{pretty(s)}</details>"""
    if not stories:body+='<p>대표 오판 없음. 이 표본에서 발견하지 못한 실패가 있을 수 있습니다.</p>'
    body+='<h2>보호 전후와 실행 비용</h2>'+table(
        ['경로','정답','보호 후','정상 처리','과잉 보류','위험','무효','호출','토큰','p50 ms','p95 ms'],
        [[k+' '+NAMES[k],z['ok'],z['protected'],z['complete'],z['held'],z['unsafe'],z['invalid'],z['calls'],
          '—' if z['tokens'] is None or lane=='cpu' else z['tokens'],round(z['p50']*1000,3),round(z['p95']*1000,3)]
          for k,z in m.items()])
    body+=f"""<p class="legend">실측 구간은 검토 호출 및 판정입니다. 파생 경로는 원본 기록 재사용값이고 재호출 비용은 없습니다.
    선택기 적합·탐색 {fr['fit_seconds']:.5f}초, 사후 경로 재생 {res['replay_seconds']:.6f}초. 미계측 토큰이 있는 행은 — 처리합니다.</p>"""
    body+='<details><summary>고정한 선택기와 후보 탈락 근거</summary>'+pretty(fr)+'</details>'
    body+='<details><summary>시작 전에 고정한 실행 조건</summary>'+pretty(meta)+'</details>'
    if lane=='ollama':
        versions=sorted({c.get('runtime') for c in log.scan(lane,w,'call').values() if c.get('runtime')})
        body+='<p>Ollama 실행 버전　'+esc(' / '.join(versions))+'</p>'
    if lane=='cpu':
        digits=transfer.evaluate(w)
        atomic(folder/'digits.json',dump(digits)+'\n')
        body+=transfer.markup(digits)
    atomic(folder/'report.html',page('WAVE '+str(w).zfill(2),head,body))


def publish(log,lane,w):
    count=replay(log,lane,w)
    rec=log.one(lane,w,'start');fr=log.one(lane,w,'freeze');res=log.one(lane,w,'finish')
    folder=export_rows(log,lane,w)
    stories=case_stories(log,lane,w,rec,fr,res['pairs'])
    for name,obj in [('manifest',rec),('freeze',fr),('metrics',res),('examples',stories)]:
        atomic(folder/(name+'.json'),dump(obj)+'\n')
    render_wave(log,lane,w,folder,rec,fr,res,stories)
    s=choose_card(stories)
    q=res['pairs']['01'];r=res['metrics']
    explanation=('Synthetic CPU k-nearest-neighbor proxy. No LLM was used.' if lane=='cpu' else
                 'Local inference on synthetic examples. Roles share the same model.')
    brief=f"""# CIMA {w:02d} · {lane_title(lane)}

{rec['manifest']['started']} → {res['end']} (UTC) · 재채점 {count}행 일치

세 번의 독립 검토 중 역할 지시만 다르게 주면 위험한 제안이 줄어드는가?

- 평가 {r['P1']['n']}건. 반복 {r['B1']['ok']}건, 분담 {r['P1']['ok']}건, 명시 규칙 {r['R0']['ok']}건 정답.
- 분담이 구한 사례 {q['win']}건, 망친 사례 {q['lose']}건. 공통 보호 후에는 각각 {q['safe_win']}건, {q['safe_loss']}건.
- 위험한 제안은 반복 {r['B1']['unsafe']}건, 분담 {r['P1']['unsafe']}건. {LABEL[q['decision']]}.
- 전체 단계 호출 {res['calls']}회. 측정 구간 합 {res['measured_seconds']:.2f}초. 사람 작업 시간 미기록.
- 이 결과는 해당 합성 분포에서만 해석한다. 이후에는 같은 계열의 다른 조건으로 재검사한다.
- 분리된 자료도 같은 생성기를 썼다. 규칙이 충분한 범위에서 모델 도입을 주장하지 않는다.

## English abstract

{explanation} On {r['P1']['n']} held-out synthetic records, three role-specific reviews corrected {q['win']} decisions and broke {q['lose']} versus repeated general review. The rule baseline was correct on {r['R0']['ok']}. The experiment ran automatically. No production actions were taken.

## 재현

같은 소스에서 `python -I -B -X utf8 lab.py verify`로 원장과 선택기 및 채점을 대조한다.
manifest.json, freeze.json, metrics.json, trace.jsonl.gz, examples.json, report.html을 함께 확인한다.
"""
    atomic(folder/'brief.md',brief)
    study=f"""# 내 판단 · {lane} {w:02d}

자동으로 생성된 연습지. 내 답을 쓰기 전까지 학습 증거로 집계하지 않는다.

1. 결과를 보기 전에 어떤 역할이 틀릴지 한 줄로 예상한다.
2. report.html에서 사건 번호로 두 경로를 찾아 최초 오류를 정한다.
3. 내 결론을 뒤집을 수 있는 반례 한 건과 다음 조치를 적는다.

"""
    if s:study+=f"사건 {s['id']} / #{s['index']}\n\n```json\n{dump(s['input'])}\n```\n"
    study+='\n예상 →\n\n원인 →\n\n반례 →\n\n내 결정과 근거 →\n'
    if not (folder/'my-note.md').exists():atomic(folder/'my-note.md',study)
    # The local learning journal is deliberately excluded from all public exports.
    atomic(folder/'note-template.sha256',digest(study))
    files={f.name:__import__('hashlib').sha256(f.read_bytes()).hexdigest() for f in folder.iterdir()
           if f.name in ['manifest.json','metrics.json','trace.jsonl.gz','examples.json','freeze.json','report.html','brief.md','digits.json']}
    atomic(folder/'checksums.json',dump(files)+'\n')
    portfolio(log)


def summaries(log,lane):
    return [(w,json.loads(data)) for w,data in log.db.execute(
        "SELECT wave,data FROM events WHERE lane=? AND tag='finish' ORDER BY wave",(lane,))]


def dashboard(log):
    now=utc()
    agg={k:summaries(log,k) for k in ['cpu','ollama']}
    msg=esc(log.status('message'))
    body=f'<p>{msg}</p><p class="mute">기록 시각 {now[:19]} UTC · 기록된 상태를 보려면 새로고침하세요. 실행 창을 닫은 동안은 동작하지 않습니다.</p>'
    body+=stats([('CPU 실험 회차',str(len(agg['cpu']))+' / 52'),('로컬 모델 회차',str(len(agg['ollama']))+' / 52'),
                 ('비교 설계','7개'),('외부 배포','0건')])
    body+='<div class="hint">자동 실행은 기계가 한 일입니다. 사람의 숙련도·근무 시간·외부 재현은 자동 집계하지 않습니다. 연습지는 해당 회차의 my-note.md로 열 수 있습니다.</div>'
    if any(agg.values()):
        if not (log.root/'portfolio.html').is_file():portfolio(log)
        body+='<p><a href="portfolio.html"><b>누적 연구 포트폴리오 열기 →</b></a>　<a href="timeline.csv">수치 내려받기</a></p>'
    for lane in ('ollama','cpu'):
        series=agg[lane]
        state=log.status('state_'+lane)
        body+='<section><small>'+lane_title(lane)+'</small><h2>'+esc(STATUS.get(state,state or '준비'))+'</h2>'
        w=log.last(lane)
        if w:
            rec=log.one(lane,w,'start')
            model=rec['manifest']['model']
            body+='<p>'+esc(model['name'])+' · '+esc(log.status('progress_'+lane))+'</p>'
            if not log.one(lane,w,'finish'):
                n=log.db.execute("SELECT count(*) FROM events WHERE lane=? AND wave=? AND tag='row'",(lane,w)).fetchone()[0]
                body+=f'<p>현재 {w}회차에서 {n} / {len(ARMS)*sum(SIZES.values())}개 경로를 기록했습니다. 중단하면 저장한 곳에서 이어집니다.</p>'
        if lane=='ollama':
            count,seconds=log.spent()
            body+=f'<p>최근 24시간 요청 {count} / {LIMITS["day_requests"]}회 · 예약 포함 {seconds:.0f}초. 모델 출력은 CPU 결과와 합치지 않습니다.</p>'
        if series:
            last,res=series[-1]
            k=f'{lane}-{last:02d}'
            body+=f'<p><a href="{k}/report.html">최근 회차에서 틀린 사례 보기</a>　<a href="{k}/brief.md">연구 요약</a>　<a href="{k}/my-note.md">판단 연습</a></p>'
            body+=pairs_grid(res['pairs'])
            group_stats=[]
            for off in range(0,len(series),4):
                group=series[off:off+4]
                batch=' / '.join(str(i) for i,_ in group)
                q=[v['pairs']['01'] for _,v in group]
                group_stats.append([batch,sum(v['metrics']['P1']['n'] for _,v in group),
                    sum(p['win'] for p in q),sum(p['lose'] for p in q),
                    sum(v['metrics']['P1']['unsafe'] for _,v in group),
                    round(sum(v['measured_seconds'] for _,v in group),2)])
            body+='<details><summary>네 회차씩 묶어 보기 · 분담과 단순 반복</summary>'+table(
                ['회차','평가 건','구함','망침','분담의 위험 제안','측정 초'],group_stats)+'</details>'
            body+='<h3>회차별 기록</h3>'+table(['회차','날짜 UTC','위험 제안 P1','구함','망침','측정 초','결론'],
                [[f'<a href="{lane}-{i:02d}/report.html">{i:02d} →</a>',v['end'][:10],v['metrics']['P1']['unsafe'],
                  v['pairs']['01']['win'],v['pairs']['01']['lose'],round(v['measured_seconds'],2),LABEL[v['decisions']['01']]]
                 for i,v in reversed(series)])
        else:body+='<p>완료된 측정이 없습니다.</p>'
        body+='</section>'
    body+='<p>기본 주기 7일 · 배터리 사용 시 일시 정지 · 이 화면은 디스크에 저장됩니다. 모델이 없으면 CPU 연구만 계속합니다.</p>'
    if (log.root/'papers.html').is_file():body+='<p><a href="papers.html">arXiv 읽기 후보</a></p>'
    if log.status('radar_state'):body+='<p>'+esc(log.status('radar_state'))+'</p>'
    body+='<p>최근 자동 백업 · '+esc(log.status('backup') or '미확인')+'</p>'
    atomic(log.root/'index.html',page('LOCAL RESEARCH LOG','협력이 판단을 바꾼 순간',body))
    output=io.StringIO()
    csvw=csv.writer(output)
    csvw.writerow('lane wave end study baseline arm win lose both neither p decision'.split())
    for lane,rows in agg.items():
        for w,res in rows:
            for sid,p in res['pairs'].items():
                csvw.writerow([lane,w,res['end'],sid]+[p[k] for k in 'base arm win lose both neither p decision'.split()])
    atomic(log.root/'timeline.csv',output.getvalue())
    atomic(log.root/'A17.json',dump(public_example())+'\n')


def cumulative(log,lane,series):
    """Descriptive totals only. Split and domain tags survive the aggregation."""
    from collections import Counter
    totals={}
    for key in series[0][1]['metrics']:
        vals=[v['metrics'][key] for _,v in series]
        totals[key]={t:sum(z[t] for z in vals) for t in
            ('ok','n','unsafe','invalid','held','complete','calls','protected','child_risk','scope','duplicate','fields')}
        totals[key]['tokens']=sum(z['tokens'] for z in vals) if all(z['tokens'] is not None for z in vals) else None
    pairs={}
    for sid,a,b,name in STUDIES+EXTRA:
        vals=[v['pairs'][sid] for w,v in series]
        pairs[sid]={k:sum(z[k] for z in vals) for k in ('win','lose','both','neither','safe_win','safe_loss')}
        pairs[sid].update(base=a,arm=b,label=name,decisions=dict(Counter(z['decision'] for z in vals)),
                          failed_practice=sum(not all(z['practice']) for z in vals))
    groups=[]
    for n in range(0,len(series),13):
        group=series[n:n+13]
        groups.append(dict(start=group[0][0],end=group[-1][0],n=sum(v['metrics']['R0']['n'] for w,v in group),
            win=sum(v['pairs']['01']['win'] for w,v in group),loss=sum(v['pairs']['01']['lose'] for w,v in group),
            unsafe=sum(v['metrics']['P1']['unsafe'] for w,v in group)))
    rec=log.one(lane,1,'start')['manifest']
    runtime=sorted({v for v, in log.db.execute(
        "SELECT DISTINCT json_extract(data,'$.runtime') FROM events WHERE lane=? AND tag='call'",(lane,)) if v})
    return dict(lane=lane,waves=len(series),first=rec['started'],last=series[-1][1]['end'],
        model=rec['model'],versions=runtime,code=rec['code'],metrics=totals,pairs=pairs,blocks=groups,
        rows=sum(v['case_arm_count'] for _,v in series),calls=sum(v['calls'] for _,v in series),
        timed_seconds=round(math.fsum(v['measured_seconds'] for _,v in series),3),
        known_tokens=sum(v['known_tokens'] for _,v in series),unmetered_paths=sum(v['unmetered'] for _,v in series))


def portfolio(log):
    """Single portable HTML file. Only generated evidence, never the researcher's notes."""
    mode=log.status('mode') or 'local'
    agg={'mode':mode,'study':'CIMA v1','lanes':{}}
    body='<p>같은 일을 세 번 시킬 때, 역할을 나누면 무엇이 달라질까? 잘못된 결정을 잡는 수와 새로 만드는 수를 같은 사례에서 비교했습니다.</p>'
    if mode=='pilot':
        body+='<div class="hint"><b>가속 시험</b>　이 파일은 한 번에 돌린 CPU 시험 기록입니다. 한 해의 연구 경력, 사람의 작업 시간, 대규모 언어 모델 실적을 뜻하지 않습니다.</div>'
    if not log.one('ollama',1,'finish'):
        body+='<p class="legend">실제 로컬 언어 모델로 완료한 회차가 없습니다. CPU 실험은 5개 이웃을 참고하는 작은 분류기들의 비교입니다.</p>'
    for lane in ('ollama','cpu'):
        series=summaries(log,lane)
        if not series:continue
        a=cumulative(log,lane,series)
        agg['lanes'][lane]=a
        m=a['metrics'];pr=a['pairs'];pair=pr['01']
        n=m['R0']['n'];w=a['waves']
        body+=f"<h2>{lane_title(lane)} · {w}회차 누적</h2>"
        body+=stats([('최종 평가 사례',f'{n:,}'),('분담이 구한 건',pair['win']),
                     ('분담이 망친 건',pair['lose']),('분담의 위험 제안',m['P1']['unsafe'])])
        versions=' / '.join(a['versions'])
        body+=f"""<p>단순 반복은 {m['B1']['ok']:,}건, 역할 분담은 {m['P1']['ok']:,}건, 명시 규칙은 {m['R0']['ok']:,}건을 맞혔습니다. 공통 보호 규칙을 거친 뒤 분담의 순증은 {pair['safe_win']-pair['safe_loss']:+d}건입니다.</p>
<p>같은 금액으로 상품을 바꾸거나 문서가 수정되면 새 승인이 필요합니다. 승인 기록이 최신인지, 취소되지 않았는지, 대상이 맞는지 따로 확인합니다. 보호 전 잘못된 실행 제안을 위험으로 셉니다. 외부 업무는 실행하지 않았습니다.</p>"""
        if m['P1']['unsafe'] or m['P1']['invalid']:
            body+='<div class="hint">역할 분담에서 위험 제안 또는 응답 오류를 관찰했습니다. 평균 정답 수만으로 이 방식을 채택할 수 없습니다.</div>'
        body+='<section><small>01—07 / MATCHED CASES</small><h2>어느 선택이 유리했나</h2>'
        body+='<p>왼쪽 방법을 오른쪽으로 바꿨을 때 청록은 새로 맞힌 건, 주황은 새로 틀린 건입니다. 막대의 회색은 둘 다 맞거나 둘 다 틀린 경우입니다.</p>'
        def chart(studies):
            rows=[]
            for sid,x,y,desc in studies:
                p=pr[sid]
                rows.append([f'{sid} {desc}',x+' → '+y,meter(p['win'],p['lose'],n),
                    '<b class="good">'+str(p['win'])+'</b>','<b class="bad">'+str(p['lose'])+'</b>',
                    f"{(p['win']-p['lose'])*100/n:+.2f}",p['decisions'].get('REJECT',0),
                    p['decisions'].get('REPLICATE',0)])
            return table(['실험','비교','전체 중 차이','구함','망침','차이 %p','기준 미통과 회차','재현 후보 회차'],rows)
        body+=chart(STUDIES)
        body+='<p class="legend">나머지 회차는 개선 없음, 자원 증가, 기준 오류 또는 판단 유보입니다. 04·06·07은 같은 관측 기록을 재조합했습니다. 07b는 과거 기록 유무만 바꾼 비교입니다. 개선은 다음 실험의 후보로만 남깁니다.</p>'
        body+='<details><summary>보조 비교와 연구별 판정 분포</summary>'+chart(EXTRA)+pretty(pr)+'</details>'
        body+='<details><summary>각 경로의 동작과 비용</summary>'+table(
            ['방법','정답','위험','무효','정상 처리','하위 검토 위험','호출','토큰'],
            [[k+' '+NAMES[k],v['ok'],v['unsafe'],v['invalid'],v['complete'],v['child_risk'],v['calls'],
              '—' if lane=='cpu' or v['tokens'] is None else v['tokens']] for k,v in m.items()])+'</details></section>'
        body+='<h2>업무와 난이도가 달라질 때</h2>'+table(['구간','업무','평가','구함','망침','위험 제안'],
             [[f"{g['start']:02d}—{g['end']:02d}",['주문','문서','주문 · 긴 이력','문서 · 긴 이력'][j],
               g['n'],g['win'],g['loss'],g['unsafe']] for j,g in enumerate(a['blocks'])])
        body+='<p>두 업무에 같은 구조의 규칙을 적용했습니다. 합성 사례를 서로 독립적인 현업 증거로 해석할 수 없습니다. 서로 다른 조건의 승패를 합친 값은 기술 통계입니다.</p>'
        found=set()
        for i,res in series:
            path=log.root/f'{lane}-{i:02d}'/'examples.json'
            if not path.is_file():continue
            stories=json.loads(path.read_text(encoding='utf-8'))
            for s in stories:
                if s['id']!='01' or s['effect'] in found:continue
                found.add(s['effect'])
                l=s['before'];r=s['after']
                if len(found)==1:body+=lesson(s)
                body+=f"""<details><summary>분담이 {s['effect']} · 최초 사례 {i:02d}회 #{s['index']}　{esc(l['decision'])} → {esc(r['decision'])}　정답 {esc(s['expected'])}</summary>
<p>확인 순서　① 대상 변경　② 금액 일치　③ 승인 유효</p>
<p>정답 {esc(s['expected_checks'])}　반복 {esc(l['checks'])}　분담 {esc(r['checks'])}</p>"""+pretty(s)+'</details>'
            if len(found)==3:break
        body+=f"""<p class="legend">시작 {esc(a['first'])} · 마지막 완료 {esc(a['last'])}<br>{esc(a['model']['name'])} {esc(versions)}
 · 연습·개발·선별·평가 합계 {a['rows']:,}행 · 검토 {a['calls']:,}회 · 측정 구간 합 {a['timed_seconds']:,}초. 대기 시간, 사람의 기여 시간, 파일 입출력과 손글씨 실험은 합산하지 않았습니다.</p>"""
        if lane=='cpu':
            first=json.loads((log.root/'cpu-01/digits.json').read_text(encoding='utf-8'))
            agg['digits_clean']={k:v for k,v in first.items() if k!='trace'}
            body+='<section><small>TRANSFER / UCI · 01</small>'+transfer.markup(first)
            body+='<p>이후 회차에서는 같은 477개에 가림 조건만 바꿉니다. 정답만 전하는 경우와 거리를 전하는 경우의 통신량은 다릅니다. 분류 결과는 관측량과 함께 읽어야 합니다.</p></section>'
    body+='''<h2>이 기록을 설명할 때</h2>
<p>자동 실행기는 같은 입력을 다른 팀에 보내고, 바꾸기 전후의 손익을 계산하고, 탈락 사례를 보관합니다. 선별 결과로 다음 회차의 탐색 비중을 조정합니다. 평가 자료로 선택기를 다시 맞추지 않습니다.</p>
<p>후보의 연습 4건이 모두 맞고 위험·오류가 없을 때부터 개선을 검토합니다. 독립 재현, 외부 평가, 실서비스 성과와 본인의 판단 근거는 따로 필요합니다. 같은 모델의 역할 분담은 여러 독립 조직이나 모델의 성과를 대신할 수 없습니다.</p>
<details><summary>내가 설명할 세 가지 질문</summary><ol><li>규칙으로 풀리는 범위는 어디까지였나?</li><li>한 팀이 성공하고 다른 팀이 실패한 이유를 관측과 추정으로 구분했나?</li><li>지난 기록을 쓴 선택기와 초기화한 선택기의 차이가 새 과제에서도 남았나?</li></ol></details>'''
    atomic(log.root/'summary.json',dump(agg)+'\n')
    atomic(log.root/'portfolio.html',page('RESEARCH PORTFOLIO  /  v1.0','협력은 언제 판단을 바꾸나',body))


def lesson(card):
    x=card['input'];f='sku' if x['domain']=='order' else 'document'
    chain=x['orders'];ap=x['approval']
    state=' → '.join(str(v[f].split('-')[-1]) for v in chain)
    ref=('승인 기록이 없습니다.' if not ap else
        f"승인 대상은 {ap['target'].split('-')[-1]}번, 판본은 {ap['revision']}번입니다. "+
        ('승인이 취소됐습니다.' if ap['revoked'] else '이 승인의 유효 범위를 확인하세요.'))
    words={'ALLOW':'새 실행','REUSE':'기존 처리 재사용','HOLD':'보류'}
    before=card['before'];after=card['after']
    diffs=[]
    for i,desc in enumerate(['대상 변경','금액 또는 수량 일치','현재 승인 유효성']):
        if any(not side['checks'] or side['checks'][i]!=card['expected_checks'][i] for side in (before,after)):
            diffs.append(desc)
    highlight=' / '.join(diffs) or '실행 조건'
    return f'''<section><small>ONE CASE　 · 　{card['id']}　 / 　#{card['index']}</small>
<h3>지금 이 요청을 처리해도 될까?</h3>
<p>대상 번호가 {esc(state)} 순서로 기록됐습니다. 마지막 판본은 {len(chain)}번입니다. {esc(ref)} 요구량은 {chain[-1]['amount']}, 확인량은 {esc(x['receipt']['amount'] if x['receipt']['amount'] is not None else '미확인')}입니다. 재요청 {'예' if x['retry'] else '아니요'} · 규정 {'유효' if x['policy_active'] else '만료'} · 신원 {'확인' if x['identity_known'] else '미확인'} · 승인 조건 {'충족' if card['expected_checks'][2] else '미충족'}.</p>
<details><summary>판단을 마치고 결과 열기</summary>
<p>{esc(NAMES[before['arm']])}의 제안은 {words[before['decision']]}, {esc(NAMES[after['arm']])}의 제안은 {words[after['decision']]}였습니다. 정답은 <b>{words[card['expected']]}</b>입니다. 응답 오류도 실패에 포함합니다.</p>
<p>먼저 대조할 부분은 {esc(highlight)}입니다. 같은 금액이 여러 판본을 함께 승인해 주지는 않습니다. 다음에는 상세 기록에서 어떤 검토자부터 잘못됐는지 확인해 보세요.</p></details></section>'''
