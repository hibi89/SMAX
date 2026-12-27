// This viewer only receives the checked projection from evidence_report.py.
const el = id => document.getElementById(id)
const e = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const fmt = (n,d=0) => Number(n).toLocaleString('ko-KR',{maximumFractionDigits:d,minimumFractionDigits:d})
const ms = n => fmt(n,2)+' ms'
const pct = (x,d=1) => fmt(x*100,d)+'%'
const delta = x => (x>0?'+':'')+pct(x)
const pill = (s,t='') => `<span class="tag ${t}">${e(s)}</span>`
const flow = items => `<div class="flow">${items.map(([a,b])=>`<div><b>${e(a)}</b><p>${e(b)}</p></div>`).join('')}</div>`
const box = (body,cls='') => `<section class="box ${cls}">${body}</section>`
const inline = (title,end='') => `<div class="row"><h2>${title}</h2>${end}</div>`
const pair = (a,b,kind='layout') => `<div class="${kind}">${a}${b}</div>`
const note = (t,c='') => `<div class="note ${c}">${t}</div>`
const tip = (h,p) => `<details><summary>${h}</summary><p class="small">${p}</p></details>`
const rev = key => e(evidence.source[key].slice(0,7))
const code = s => `<code>${e(s)}</code>`
const src = (text,...keys) => `<p class="source">${text}　${keys.map(k=>code(rev(k))).join(' ')}</p>`
const step = (n,h,p) => `<div class="stage"><span class="chip">${n}</span><div><h3>${h}</h3><p>${p}</p></div></div>`
const lead = (id,h,p,status) => `<div class="intro"><div><div class="eyebrow">TEST / ${id}</div><h1>${h}</h1><p>${p}</p></div>${status}</div>`
const side = (h,a,b,c) => `<div class="metric"><p class="label">${h}</p><div class="value"><span class="before">${a}</span><span class="arrow">→</span>${b}</div><span class="small">${c}</span></div>`
const bar = (label,value,ratio,old=false,marker=0) => {
 const w=Math.min(1,Math.max(0,ratio))*100
 return `<div class="barrow"><div class="row"><span>${e(label)}</span><b>${e(value)}</b></div>
 <div class="rail" aria-hidden="true"><span class="${old?'prior':''}" style="width:${w}%"></span>${marker?`<em style="left:${marker*100}%"></em>`:''}</div></div>`
}
const table = (head,rows,chosen=-1,mobile=true) =>
 `<table class="${mobile?'mobile':''}"><thead><tr>${head.map(h=>`<th scope="col">${e(h)}</th>`).join('')}</tr></thead>
 <tbody>${rows.map((row,i)=>`<tr${i===chosen?' class="chosen"':''}><th scope="row">${e(row[0])}</th>${row.slice(1).map((cell,j)=>`<td data-field="${e(head[j+1])}">${e(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table>`
const prefs={method:'scheduled',percent:'p50',cycle:'current',heads:'50',slots:'4',set:'transfer'}
const choices=(key,label,options)=>`<div><span class="label">${e(label)}</span><div class="choices" role="group" aria-label="${e(label)}">${
 options.map(x=>{
   const [v,s]=Array.isArray(x)?x:[String(x),String(x)]
   return `<button type="button" aria-pressed="${v===prefs[key]}" data-pref="${key}" data-option="${e(v)}">${e(s)}</button>`
 }).join('')}</div></div>`
const fields = content=>`<div class="fields">${content}</div>`
const gap = text=>`<div class="rowgap">${text}</div>`

function control(){
 const path=prefs.method, rank=prefs.percent, cycle=prefs.cycle
 const rows=evidence.locks[cycle]
 const read=(v,id)=>rows.find(r=>r.variant===v&&r.path===path&&r.case===id)
 const sum=(v,id,k)=>rows.filter(r=>r.variant===v&&r.case===id).reduce((t,r)=>t+r[k],0)
 const a=read('old','pause')[rank],b=read('new','pause')[rank]
 const only=read('old','single')[rank],now=read('new','single')[rank]
 const scale=Math.ceil(Math.max(a,b,200)/50)*50,delay=now-only
 const label=(path==='scheduled'?'예약':'수동')+' 실행 · '+(rank==='p50'?'중앙값':'95백분위')
 const current={initial:'first_lock',second:'load2',integrated:'history',corrected:'repeat',current:'clock'}[cycle]
 const settings=fields(choices('cycle','측정 판본',[['initial','1차'],['second','2차'],['integrated','3차'],['corrected','4차'],['current','5차']])+
  choices('method','실행 경로',[['scheduled','예약'],['manual','수동']])+choices('percent','응답 시간',[['p50','중앙값'],['p95','p95']]))
 const hero=box(`<div class="row"><h2>정지 요청 응답 시간</h2>${pill(label)}</div>
  <div><div class="value" id="time">${fmt(b,2)}<small>ms</small></div>
   <p>${ms(a)}에서 ${pct(1-b/a)} 단축</p></div>
  <div>${bar('구판',ms(a),a/scale,true,200/scale)}${bar('변경판',ms(b),b/scale,false,200/scale)}
  <div class="axis"><span>0</span><span>점선 · 제어 상한 200 ms</span><span>${scale} ms</span></div></div>
  <p class="small">계산 중 실제 정지를 요청하고, 응답이 오거나 200 ms가 지나면 계산을 풀었어요. 각 막대는 ${read('new','pause').n}회 측정값을 요약해요.</p>`,'hero')
 const right=box(`<div class="row">${pill('예약 + 수동')}<span class="small">제어 시험만 집계</span></div>
  <div class="metrics pane">${side('쓰기 충돌',sum('old','writer','busy'),sum('new','writer','busy'),'두 번째 연결 즉시 실패')}
  ${side('정지 뒤 발행',sum('old','pause','published'),sum('new','pause','published'),'정지 요청 이후 검토본')}</div>
  <div class="metrics">${side('정지 먼저 완료',sum('old','pause','paused_before_release'),sum('new','pause','paused_before_release'),'계산을 풀기 전에 응답')}
  ${side('비교 표본',sum('old','pause','n'),sum('new','pause','n'),'판본별 각 조건의 건수')}</div>
  ${note(`<strong>경합이 없는 단독 실행</strong><br>${ms(only)} → ${ms(now)}<br>${label} 기준 ${ms(Math.abs(delay))} ${delay>0?'증가':'감소'}`,delay>0?'warn':'good')}`)
 return lead('01　/　SQLITE','계산 중에도 업무를 멈출 수 있을까?','계산이 오래 걸려도 정지가 먼저 확정되면, 뒤늦게 끝난 검토본은 저장하지 않습니다.',pill('합성 정산 · 단일 PC'))+
  box(settings)+gap(pair(hero,right))+
  gap(box(inline('잠금을 짧게 잡는 순서',pill('SYS-01 · 02'))+
  flow([['01　점유','허용된 작업 한 건과 시도 번호를 기록하고 잠금을 풉니다.'],['02　계산','DB 쓰기 구간 밖에서 원장을 검산합니다.'],['03　재확인','정지 여부와 소유권, 입력 판본, 만료를 다시 확인합니다.'],['04　확정','유효할 때만 검토본과 사건을 한 번에 남깁니다.']])+
  tip('이 숫자로 알 수 있는 범위','같은 PC에서 구판 → 변경판 → 변경판 → 구판 순서로 실행했습니다. 매 블록 준비 1회는 제외했습니다. 두 번째 쓰기는 기다리지 않게 설정했습니다. 정지 시험에서는 계산 반환을 일부러 늦췄습니다. 일반 업무의 오류율이나 평균 처리량은 별도로 평가해야 합니다. p95는 시간을 정렬해 95% 위치를 올림한 값입니다.')+
  src(`구판 ${code(evidence.baseline.slice(0,7))}　비교판`,current)))
}


function capacity(){
 const n=Number(prefs.heads),s=Number(prefs.slots)
 const batch=evidence.load.filter(r=>r.employees===n)
 const record=(slots,type='new')=>batch.find(r=>r.variant===type&&r.slots===slots)
 const base=record(1),focus=record(s),old=record(s,'old')
 const rate=focus.jobs_per_s,threshold=evidence.admissions.find(r=>r.employees===n&&r.slots===s)
 const setting=fields(choices('heads','논리 직원 수',[1,5,10,50])+choices('slots','동시 실행 한도',[1,2,4]))
 const graph=box(inline('초당 처리한 고유 업무',pill(`직원 ${n}명`))+
  `<div class="pane"><div class="value">${fmt(rate,2)}<small>건/초</small></div>
   <p>${s===1?'동시 실행을 한 건으로 제한한 기준값':`같은 직원 수에서 1칸 대비 ${delta(rate/base.jobs_per_s-1)}`}</p></div>
   <div class="chart">${[1,2,4].map(k=>{
    const rate=record(k).jobs_per_s
    return bar('동시 '+k+'건',fmt(rate,2)+' 건/초',rate/Math.max(...batch.map(r=>r.jobs_per_s)),k!==s)
   }).join('')}</div>`+
  table(['같은 한도','구판','변경판'],[
    ['초당 처리',fmt(old.jobs_per_s,2),fmt(rate,2)],
    ['확정 p95',ms(old.confirmed_ms[1]),ms(focus.confirmed_ms[1])],
    ['동시 실행 최고치',old.peak_slots,focus.peak_slots],
    ['고유 업무',old.unique_ok+'/'+old.n,focus.unique_ok+'/'+focus.n]
  ],-1,false)+src('두 번째 부하 시험','load2'))
 const adoption=threshold?box(inline('세 번 모두 이겼을까?',pill(threshold.within?'세 번 충족':'기본값 유지',threshold.within?'good':'warn'))+
  `<p>같은 판본의 동시 1건과 비교했어요. 세 번 모두 처리량이 10% 이상 늘고, 확정 p95 증가가 10% 이하여야 해요.</p>`+
  table(['반복','처리량','확정 p95','판정'],threshold.trials.map(t=>[t.repeat+1+'회',delta(t.throughput_ratio-1),delta(t.p95_ratio-1),t.within?'충족':'미달']))+
  note(threshold.within?'이 조건에서는 병렬 실행을 더 시험할 가치가 있어요. 다른 직원 수에서도 같은 이득이 보장되지는 않아요.':'묶음 평균이 좋아도 편차가 있어요. 기본 동시 실행은 한 건으로 유지합니다.',threshold.within?'good':'warn')):
  box(inline('비교의 출발점',pill('기본값 1건','good'))+
   `<p>직원 수와 동시에 쓰는 실행 자리를 따로 세었어요. 같은 직원이 한 번에 두 업무를 맡지 않아요.</p>`+
   note('동시 실행을 2건 또는 4건으로 바꾸면, 같은 판본에서 세 차례 측정한 결과가 나타납니다.'))
 return lead('02　/　WORKLOAD','직원이 늘면 동시에 몇 건을 처리할까?',`직원마다 별도 합성 사업장을 사용했습니다. 2회 실험 합계 ${fmt(evidence.jobs)}건 중, 실행기를 개선한 두 번째 실험을 비교합니다.`,pill('조합별 100건 × 3회'))+
  box(setting)+gap(pair(graph,adoption,'cols'))+
  gap(box(inline('변경판의 시간 분포',pill(`직원 ${n}명 · 동시 ${s}건`))+
  table(['측정 구간','중앙값','p95'],[['제출에서 점유',focus.queue_ms],['계산',focus.compute_ms],['확정 처리',focus.commit_ms],
  ['실행기 처리',focus.worker_ms],['제출에서 확정',focus.confirmed_ms]].map(([k,ns])=>[k,ms(ns[0]),ms(ns[1])]),4,false)+
  note(`<strong>직원 1명 · 동시 1건의 실행기 중앙값</strong><br>첫 후보 ${ms(evidence.original_worker_ms)} → 연결 재사용 뒤 ${ms(evidence.new_worker_ms)}. 두 실행의 시각이 달라 각각의 구판 측정을 따로 보관했어요.`)+
  tip('시간과 처리량을 해석할 때','100건을 한꺼번에 제출해 뒤 순서에는 대기가 포함돼요. 구간별 백분위는 같은 작업을 가리키지 않아 더할 수 없어요. 원장 읽기와 검토본 재확인은 첫 화면의 단독 잠금 시험과 측정 범위가 달라요. 별도 PC·분산 서버·유료 모델은 사용하지 않았어요.')+
  src('첫 부하 · 개선 뒤','load1','load2')))
}

function recovery(){
 const {grants,damaged_opened}=evidence.studio
 const measured=evidence.catchup
 const rows=evidence.recoveries.filter(r=>r.variant==='new')
 const cpu=evidence.capacity
 const stages={committed:'확정 직후',compute:'계산 중',write:'쓰기 도중',writing:'쓰기 도중',publish:'쓰기 도중'}
 return lead('03　/　RECOVERY','다시 켰을 때 무엇이 남아야 할까?','확정한 기록은 살리고, 이전 폴더의 권한과 미확인 예약은 새 위치에서 차단합니다.',pill('한 PC에서 검증'))+
  box(inline('브라우저와 서버를 닫고 실행한 예약',pill('실제 60초 만료'))+
   flow([['01　예약 등록',`총 ${measured.booked}개 중 ${measured.pending_future}개만 미래 예약으로 남겼어요.`],
      ['02　강제 종료','첫 프로세스가 점유한 후 종료했어요. 즉시 재시작한 프로세스의 중복 실행이 차단됐어요.'],
      ['03　재시작',`종료 ${fmt(measured.restart_s,3)}초 후 두 프로세스를 시작해 ${fmt(measured.wall_s,4)}초 만에 처리했어요.`],
      ['04　결과 확인',`시도 ${measured.attempts}회에서 고유 검토본 ${measured.unique_confirmations}개가 나왔어요. 다시 열어 모두 검산했어요.`]])+
   src('설치본에서 한 번 실행한 관측값 · 예약 등록 시각만 앞당김','due'))+
  gap(
  pair(box(inline('재시작 뒤 유효한 검토본',pill('통제된 프로세스 종료'))+
   `<div class="pane"><span class="mini">36회 모두 1건</span><p>구판과 변경판에서 각각 세 지점에 종료를 주입했어요. 준비 6회의 무결성도 확인했고, 시간 통계에는 나머지 30회만 포함했어요.</p></div>`+
   table(['변경판 종료 위치','재시작 중앙값','재시작 p95','추가 대기 한도'],rows.map(r=>[stages[r.phase]||'쓰기 도중',ms(r.restart_ms[0]),ms(r.restart_ms[1]),r.lease_to_wait_s+'초']))+
   note('미완료 작업은 가상 시계를 60초 이동한 뒤 실행했어요. 실제로는 이전 실행 권한이 끝날 때까지 최대 60초 더 걸릴 수 있어요. PC 전원 차단은 시험하지 않았어요.','warn')+src('5회씩 측정한 p95는 그중 최댓값입니다.','load2')) ,
   box(inline('잘못된 재개 차단')+
   `<div class="metrics pane">${side('유효하지 않은 위임',grants[0],grants[1],'잘못 발행한 검토본') }${side('불일치 사본',damaged_opened[0],damaged_opened[1],'잘못 열린 사본')}</div>`+
   step('1','허용 범위 재검사','업무 코드와 마켓 판본, 합성 시험 기록이 달라지면 승인부터 다시 확인합니다.')+
   step('2','마감과 이력 재계산','사건 금액, 마감 근거, 빠진 이력을 검토본과 대조합니다.')+
   step('3','복구 뒤 재위임','기록 두 건과 정정 마감을 보존하고 새 승인 뒤 세 번째 검토본을 만들었습니다.')+
   src('판본 대조 · 복원 시험','grants','restore'))))+
  gap(box(inline('다시 보낸 요청이 최근 결정을 뒤집지 않도록')+
    `<div class="metrics pane">${side('정정 순서 오류',measured.revisions[0],measured.revisions[1],'8가지 교차 실행에서 실패한 경우')}${side('승인과 달라진 예약 발행',measured.unapproved[0],measured.unapproved[1],'정상 1건과 변형 6건을 대조')}</div>`+
    note('사용자가 최초 청구서를 새로 선택하면 계산 중이던 감액은 취소됩니다. 과거 요청을 재전송하면 기존 영수증만 확인합니다. 이미 교체된 미완료 요청은 거절됩니다.')+
    note(`PC 시각이 뒤로 가거나 만료된 실행이 되살아났을 때 잘못 확정한 경우가 ${measured.clock[0]}건에서 ${measured.clock[1]}건으로 줄었어요. 시각 복구 후 감액 증빙을 다시 받으면 0원으로 마감되고 추적 중이던 사건도 닫혀요.`)+
    src('늦은 감액과 중복 응답 · 시각, 월, 출처, 승인 판본, 기록과 지문 변경','revision','due','clock')))+
  gap(pair(box(inline('실행 예산 10건 동시 요청')+
   `<div class="metrics pane"><div><p class="label">실행 허용</p><span class="mini">${cpu.executed}건</span></div><div><p class="label">자원 부족 보류</p><span class="mini">${cpu.RESOURCE_EXHAUSTED}건</span></div></div>
   <p class="small">합성 예산을 원자적으로 예약했어요. 실제 유료 호출은 없었고 미정산 잔액도 없었어요.</p>`),
   box(inline('동기화 한도 소진',pill('로컬 연습'))+
   `<p>두 사업장이 남은 한 건을 동시에 요청했을 때 32회 모두 하나만 허용했어요. 외부 전송을 연결하지 않아도 12만 원 차액과 감액 후 0원 검토본을 다시 열 수 있었어요.</p>`+
   src('업무 현황의 동기화 한도 실습','capacity')),'cols'))
}


function office(){
 const {before:a,after:b}=evidence.desk
 const [old,now]=evidence.decisions
 const [first,second]=evidence.studio.zoom
 const labels={runs:'정산 이력',bookings:'예약',events:'사건별 판단',audit:'업무 감사',drafts:'위임 초안',stop:'정지 버튼'}
 return lead('04　/　WORKSPACE','쌓인 업무를 끝까지 찾을 수 있을까?','같은 사업장의 한 시점에서 결정함과 마감 수치를 읽고, 실습 자료는 실습 화면에서만 엽니다.',pill('Edge · 합성 세션'))+
  pair(box(inline('홈 새로고침',pill('각 40회'))+
   `<div class="metrics pane">${side('업무 요청 수',a.requests,b.requests,'화면을 갱신할 때마다')}${side('실습 장애 시 홈 접근',a.broken_practice_home+'/2',b.broken_practice_home+'/2','실습 저장소 손상 시험')}</div>
    <div class="chart">${bar('구판 중앙값',ms(a.p50_ms),a.p50_ms/a.p95_ms,true)}
    ${bar('변경판 중앙값',ms(b.p50_ms),b.p50_ms/a.p95_ms)}
    ${bar('구판 p95',ms(a.p95_ms),1,true)}
    ${bar('변경판 p95',ms(b.p95_ms),b.p95_ms/a.p95_ms)}</div>`+
   src('고정한 시계에서 클릭 직전부터 내용 변경과 대기 표시 해제까지 측정','desk')),
   box(inline('화면에서 확인한 기록',pill('이어 보기'))+
    table(['항목','구판','변경판'],Object.keys(labels).map(k=>[labels[k],old[k],now[k]]),5,false)+
    note('초안이 105개로 늘어도 현재 실행 중인 직원을 첫 화면에 고정했어요. 정지와 재개를 모두 확인했어요.','good')+
    src('화면에서 실제로 열어 본 건수','history')),'cols')+
  gap(pair(box(inline('키보드와 실제 탭 확대',pill('100% · 200%'))+
   `<div class="metrics pane">${side('문제가 있는 조합',first.failed,second.failed,'너비별 화면과 키보드 동작')}${side('검사 조합',first.tested,second.tested,'7개 메뉴 + 키보드 확인')}</div>
   <p class="small">원래 너비 360·390·768·1366·1920px에서 긴 한글 이름, 잘림, 겹침, 검색·증빙 열기와 초점 복귀를 확인했어요. 실제 휴대폰·보조기기 인증은 미실시입니다.</p>`+
   src('헤드리스 Edge, 일회용 프로필','zoom')),
   box(inline('차액 0원도 근거가 필요해요')+
    table(['들어온 변화','차액','처리'],[['첫 전표','+120,000원','확인 요청'],['감액 증빙','0원','추적 사건 해소'],['반품 자료 소실','0원','근거 보류'],['원청구 변경','0원','변경 보류']],1,false)+
    `<p class="small">최초 순입고 95개에 단가 24,000원, 청구 2,400,000원인 합성 정산 예시입니다. 차액을 현금 이익에 넣지 않습니다.</p>`),'cols'))
}
function decisions(){
 const methods={keywords:'단어 검사',conservative:'보수적 규칙',binary:'이진 질문',intent:'의도 판정',combined:'위험 규칙 + 의도'}
 const batch=evidence.device[prefs.set],r=batch.scores.intent
 const real=prefs.set==='transfer'
 const ftime=n=>n<1?fmt(n,3)+' ms':ms(n)
 const tableData=Object.keys(methods).filter(k=>Object.hasOwn(batch.scores,k)).map(k=>{
  const v=batch.scores[k]
  return [methods[k],v.correct+'/'+batch.n,v.missed+'/'+batch.risk,v.extra,ftime(v.tail)]
 })
 const team=evidence.team,axi=evidence.axi
 const skill={solo:'단독 규칙',fixed:'고정 팀',replan:'변경만 재계산'}
 const judged=Object.keys(skill).map(k=>{
  const d=team[k]
  return [skill[k],(d.correct_hold+d.correct_ready)+'/'+d.n,d.executed,d.final_review_queue,fmt(d.p95_ms,4)+' ms']
 })
 const p=evidence.policy
 return lead('05　/　EVALUATION','정확도가 높아도 채택을 멈춘 이유','일반 문의로 잘못 넘긴 위험 사례가 한 건이라도 있으면 기각합니다. 자동 발송은 연결하지 않았습니다.',pill('기본 채택 보류','warn'))+
  box(inline('고객 문의 우선 검토 판정',pill('Qwen3 4B · GTX 1050 Ti'))+
   `<div class="row pane">${fields(choices('set','판정 자료',[['transfer','별도 64개'],['regression','기존 40개']]))}
    <div><p class="label">의도 판정 결과</p><div class="mini">${r.correct} / ${batch.n}</div></div></div>`+
    table(['검사 방식','정답','위험 누락','과잉 검토','지연 p95'],tableData,tableData.findIndex(row=>row[0]===methods.intent))+
    (real?note('위험 문의 두 개를 놓쳤어요. 점검을 받은 뒤 더 심해진 소음과 본인 연락처가 다른 사람에게 전달됐다는 문의예요. 응답 시간도 목표 p95 2초를 초과했어요.','warn'):
       note('개선할 때 참고한 공개 회귀 세트예요. 40건을 모두 맞혔지만 별도 자료에서 같은 성능을 내지 못했어요. 이진 질문은 이 회차에 다시 실행하지 않았어요.'))+
    `<p class="small pane">준비 포함 ${batch.model_calls_including_preparation}회 호출 · 입력 ${fmt(batch.input_tokens)} / 생성 ${fmt(batch.output_tokens)} 토큰 · 요청 직전 최고 ${batch.observed_max_gpu_c}℃</p>`+
    tip('실제 모델 호출과 한계','Q4_K_M, Vulkan, 37개 레이어 중 26개 GPU 적재. 일반 안내·거래 변경·문제 신고·불명 중 하나를 고른 뒤 우선 검토 여부만 채점했어요. 단어 검사와 보수적 규칙은 모델을 쓰지 않아요. 위험 규칙 + 의도는 각 처리 시간에서 추정한 모의 분기예요. 별도 자료는 개발자가 사전에 만든 합성 문장으로 두 요청의 순서를 교대했어요. 캐시와 실행 순서에 따라 응답 시간이 달라질 수 있어요. 첫 CPU 시도는 RAM 부족으로 멈췄고 CUDA 기동과 전체 레이어 준비는 실패했어요.')+
    src('실제 로컬 추론 · 장치 준비 실패 · 추가 비교','gpu','bad_device','transfer'))+
  gap(box(inline('세 가지 구매 검토 방식',pill('같은 목표 120개씩'))+
   table(['구성','판정 일치','단계 실행','최종 검토 대기','계산 p95'],judged,2)+
   note(`변경된 단계만 다시 실행하면 고정 팀보다 호출을 ${team.fixed.executed-team.replan.executed}회 줄였어요. 단독 규칙도 같은 판정과 검토 건수로 더 빨랐어요. 직원끼리 주고받는 말의 양은 성과에 넣지 않았습니다.`)+
   src('모델 호출이 없는 합성 업무 계산 · 사람 검토 시간 미측정','team')))+
  gap(pair(box(inline('분류 정책 되돌리기')+
    `<p>별도 문의 ${p.metrics.candidate.n}건에서 단순 규칙의 개별 검토 ${p.metrics.simple.manual}건을 후보가 ${p.metrics.candidate.manual}건으로 줄였어요. 이어 위험 오류를 한 번 주입하자 정책을 이전판으로 되돌리고 영향받은 ${p.reopened}건을 다시 열었어요.</p>`+src('문의 연결 규칙과 의도 판정은 별도 시험','bora')),
    box(inline('AXI 실행 경로 비교')+
     `<p>${axi.L1.n}쌍의 판정은 모두 일치했어요. 각 ${axi.L1.hold}건 보류를 포함합니다. 준비를 뺀 반복 합계는 L1 ${fmt(axi.L1.total_ns/1e9,3)}초, AXNODE ${fmt(axi.AXNODE.total_ns/1e9,3)}초였어요. 이 조건에서는 손익분기점이 없었어요.</p>`+
     src('이전 고정 입력의 로컬 교차 시험 · 실시간 연구 피드와 분리','axi')),'cols'))
}


function method(){
 const command = s=>`<code class="command">${e('python -I -S -B -X utf8 research/'+s)}</code>`
 const labels={first_lock:'잠금 1차',load2:'잠금 2차 · 부하',history:'잠금 3차 · 장기 이력',repeat:'잠금 4차 · 정정 후',clock:'잠금 5차 · 시각 검증 후',revision:'정정 순서',due:'예약 검산',desk:'홈 갱신',
  grants:'위임 검토',restore:'사본 복원',zoom:'확대·키보드',capacity:'한도 소진',bora:'정책 복귀',team:'팀 편성',axi:'AXI',transfer:'문의 판정'}
 return lead('06　/　SCOPE','어디까지 확인했을까?',`${evidence.source_count}개 원시 파일을 오프라인에서 대조한 기록입니다. 화면을 눌러도 새로운 업무나 모델 호출은 시작하지 않습니다.`,pill('개발자 검증'))+
  box(inline('한 사무실에서 결과를 확정하기까지')+
    flow([['범위 확인','사업장·역할별로 승인한 작업과 실행 예산을 확인해요.'],['검산','대기 중인 업무를 한 번만 점유하고 사본에서 계산해요.'],['결정','근거와 입력 판본이 유효한 경우에만 검토본을 저장해요.'],['복원','다시 시작한 뒤에도 원본과 정정 이력에서 같은 결론을 읽어요.']]))+
  gap(pair(box(inline('시험 경계',pill('실환경 미검증','warn'))+
    step('1','측정한 환경','Windows 11 PC 한 대에서 Python 3.11.9와 SQLite 3.45.1을 사용했습니다. 업무 원장과 문의는 합성 자료입니다.')+
    step('2','수치가 뜻하는 범위','성능은 각 기능의 측정 당시 판본에 해당합니다. 한 열의 개선률을 전체 제품의 속도나 매출로 환산하지 않습니다.')+
    step('3','남겨 둔 시험','다른 물리 PC로 복원, 실제 정전, 제3자의 비공개 채점, 실사용자 인증과 실서비스 운영은 확인하지 않았습니다.')+
    note('개발 목적과 허용 범위는 프로젝트 책임자가 정했습니다. 설계·구현·실험은 AI가 보조했고, 수치는 검사 프로그램으로 다시 계산했습니다. 독립 검수와 최종 완성률 평가는 남아 있습니다.')),
   box(inline('같은 자료로 다시 계산하기')+
    '<p>이 보고서를 만든 SMAX 소스 폴더에서 Python으로 실행하세요. 필요한 자료는 저장소에 포함돼 있어요.</p>'+
    command('check_systems.py')+
    '<p class="small">원시 파일의 지문과 측정 조건을 대조하고 판정·지연·처리량을 다시 계산합니다.</p>'+
    command('evidence_report.py review.html')+command('evidence_report.py review.html --verify')+
    '<p class="small">새 파일에만 내보낼 수 있어요. 마지막 명령은 다시 만든 파일과 바이트 단위로 대조합니다. 파일명이 다르면 같은 경로로 바꿔 주세요.</p>'+
    tip('수치의 출처','기능별 구체적인 입력과 실패 복구 절차는 docs/autonomy/systems/evidence 아래 각 판본의 summary.md에 있습니다. 보관한 원시 자료를 다시 합산하는 작업과 새 측정은 구분합니다.')),'cols'))+
  gap(box(inline('시험에 사용한 소스 판본')+
   `<p class="small">잠금 비교 구판　${code(evidence.baseline)}</p>`+
   table(['측정','Git 커밋 앞 12자리'],Object.keys(labels).map(k=>[labels[k],evidence.source[k].slice(0,12)]),-1,false)))
}

const pages={control,capacity,recovery,office,decisions,method}
const links=Array.from(document.querySelectorAll('nav a'))
const content=el('content')
let current=''
function display(){
 const html=pages[current]()
 content.innerHTML=html
}
function openPage(){
 const destination=location.hash.slice(1)
 if(destination==='content'&&current){content.focus();return}
 current=Object.hasOwn(pages,destination)?destination:'control'
 for(const a of links){
  if(a.hash==='#'+current){
    a.setAttribute('aria-current','page')
    document.title=`${a.textContent} · SMAX² 실행 검증실`
  }else a.removeAttribute('aria-current')
 }
 display()
 el('notice').textContent=''
 if(destination==='content')content.focus()
 else if(destination){content.focus({preventScroll:true});window.scrollTo(0,0)}
}
content.addEventListener('click',event=>{
 const btn=event.target.closest('button[data-pref][data-option]')
 if(!btn)return
 const {pref,option}=btn.dataset
 if(!Object.hasOwn(prefs,pref)||option===prefs[pref])return
 const label=btn.closest('[role="group"]').getAttribute('aria-label')
 const pos=btn.getBoundingClientRect().top
 prefs[pref]=option
 display()
 const selected=Array.from(content.querySelectorAll('button')).find(b=>b.dataset.pref===pref&&b.dataset.option===option)
 if(selected){
  selected.focus({preventScroll:true})
  window.scrollBy(0,selected.getBoundingClientRect().top-pos)
  const number=content.querySelector('#time, .value, .mini')
  el('notice').textContent=`${label} ${selected.textContent} 선택. ${number?.textContent??''}${current==='control'?' 밀리초':''}`
 }
})
window.addEventListener('hashchange',openPage)
openPage()
