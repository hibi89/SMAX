'use strict';
// SMAX² local studio. All evidence, decisions and grants come from /local.
const $ = id => document.getElementById(id)
const esc = v => String(v ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const won = v => v==null?'미확인':(v>0?'+':'')+v.toLocaleString('ko-KR')+'원'
const kst = (v,detail=false) => !v?'기록 없음':new Intl.DateTimeFormat('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',...(detail?{second:'2-digit'}:{}),hourCycle:'h23',timeZone:'Asia/Seoul'}).format(new Date(v))
const period = time => new Date(Date.parse(time)+32400000).toISOString().slice(0,7)
const sessionKey = 'square.studio.'+location.port
if (location.hash.startsWith('#key=')){
 sessionStorage.setItem(sessionKey,location.hash.slice(5))
 history.replaceState(null,'','/#/home')
}
const navItems=[['home','내 회사'],['decisions','결정함'],['work','업무 현황'],['people','내 AI 직원'],['market/workers','AXMART³'],['lab/practice','성장 연구소'],['reports','경영 보고서']]
const glyphs={search:'M20 20l-5-5M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0',menu:'M3 5h18M3 12h18M3 19h18',next:'M5 12h14M13 6l6 6-6 6',check:'M4 12l5 5 11-11',pause:'M9 5v14M15 5v14',file:'M6 3h8l5 5v13H6ZM13 3v6h6M9 13h7M9 17h5',pulse:'M2 12h5l3-8 4 16 3-8h5',reload:'M19 8a8 8 0 1 0 1 7M19 3v6h-6',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2'}
const icon = key => `<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${glyphs[key]}"/></svg>`
const go = (to,label,kind='')=>`<a class="btn ${kind}" href="#/${to}">${label}${icon('next')}</a>`
const button = (key,label,kind='',off=false)=>`<button type="button" class="${kind}" data-do="${esc(key)}"${off?' disabled':''}>${label}</button>`
const heading = (title,desc,action='')=>`<div class="row heading"><div><h1 tabindex="-1">${title}</h1><p>${desc}</p></div><div class="actions">${action}</div></div>`
const panel = (title,body,action='',kind='')=>`<section class="box ${kind}"><div class="row"><h2>${title}</h2>${action}</div>${body}</section>`
const stack = (items,empty)=>items.length?items.join(''):`<div class="blank">${icon('check')}${empty}</div>`
const stat = (caption,value,info,kind='')=>`<article class="stat ${kind}"><span>${caption}</span><strong>${value}</strong><small>${info}</small></article>`
const tag = (text,kind='')=>`<span class="pill ${kind}">${esc(text)}</span>`
const names={ACTIVE:'업무 가능',NONE:'위임 전',DRAFT:'초안',TESTED:'시험 통과',PENDING_APPROVAL:'승인 대기',PAUSED:'일시 정지',BLOCKED:'권한 차단',RETIRED:'철회',CREDIT_CHANGED:'감액 변경',DAMAGED:'검토본 손상',WAIT_CREDIT:'감액 증빙 필요',HOLD_EVIDENCE:'반품 근거 소실',HOLD_REVISION:'원전표 변경',REOPENED:'다시 열린 사건',PROVEN:'감액 확인',OPEN:'확인 필요',TRACKING:'증빙 추적 중',CLOSED:'해소',ACK:'읽음 · 미해결',PUBLISHED:'검토본 확정',REUSED:'동일 자료',EMPTY:'유효한 0건',RUNNING:'계산 중',FAILED:'실행 실패',CANCELLED:'취소',WAITING_SOURCE:'미수신',MISSING:'미도착 마감',INVALID:'입력 오류',CHANGED:'자료 변경',READY:'준비',NEVER:'신호 대기',RECENT:'최근 신호 확인',STALE:'신호 지연',CLOCK_CHANGED:'시각 확인 필요'}
const nameOf = key => names[key]||String(key)
const linkRow = (key,main,side,end='')=>`<button type="button" class="linebtn" data-do="${esc(key)}"><span><b>${esc(main)}</b><small>${esc(side)}</small></span><strong>${end}</strong>${icon('next')}</button>`
let office, grants=[], seq=0, focusBefore=null, proof=null, pageKey='', chosen='', extras={}, teamResult=null
const ext = {pages:{},actions:[],separate:{}}
const active=()=>grants.find(g=>['ACTIVE','PAUSED'].includes(g.state))
const say=(text,kind='')=>{const t=$('notice');t.hidden=!text;t.textContent=text;t.className=kind}
async function fetchAPI(body){
 const current=sessionStorage.getItem(sessionKey)
 const response=await fetch('/local',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json','X-Smax':current||''},body:JSON.stringify(body)})
 const data=await response.json().catch(()=>({}))
 if(current!==sessionStorage.getItem(sessionKey))throw Error('사업장이 변경됐어요.')
 if(!response.ok){
  const problem=Error((data.error||'연결 권한을 다시 확인하세요.')+(data.reason_code?' · '+data.reason_code:'')+(data.change?.phase?' · '+nameOf(data.change.phase):''))
  problem.code=data.reason_code
  throw problem
 }
 return data
}
const read=(action,fields={})=>fetchAPI({action,scope_ref:office.scope_ref,...fields})
const mutate=(action,fields={},expected=office.rev)=>fetchAPI({action,request_id:crypto.randomUUID(),scope_ref:office.scope_ref,version:office.version,expected_revision:expected,rev:office.rev,...fields})
function present(title,content){
 const d=$('modal')
 if(!d.open)focusBefore=document.activeElement
 $('heading').textContent=title
 $('detail').innerHTML=content
 if(!d.open)d.showModal()
 d.scrollTop=0
 d.querySelector('[data-action=close]').focus()
}
function dismiss(){
 if($('modal').open)$('modal').close()
 $('detail').replaceChildren()
 proof=null
}
function downloadReport(doc,base='review-'+String(doc.id).slice(0,10)){
 const url=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:'application/json'}))
 const a=document.createElement('a')
 a.href=url
 a.download='SMAX-'+base+'.json'
 a.click()
 setTimeout(()=>URL.revokeObjectURL(url),900)
}

function ledgerArt(){
 return `<svg viewBox="0 0 360 230" fill="none" aria-hidden="true" class="ledgerArt">
 <defs>
 <linearGradient id="paper" x2="0.9" y2="0.7"><stop stop-color="#fff"/><stop offset="1" stop-color="#cadfff"/></linearGradient>
 <linearGradient id="sheet"><stop stop-color="#79afff"/><stop offset="1" stop-color="#3c67dc"/></linearGradient>
 <linearGradient id="mint" y2="1"><stop stop-color="#8effdc"/><stop offset="1" stop-color="#08bc9e"/></linearGradient>
 <g id="slab"><path d="M30 135l139-75 158 67v12c0 4-4 7-8 9l-129 70q-9 5-20 0L39 159q-9-5-9-12z" fill="url(#sheet)"/>
 <path d="M35 129l127-70q8-4 16-1l142 62q14 6 0 14l-130 70q-10 5-20 1L36 144q-15-7-1-15" fill="#94baff" stroke="#deebff"/></g></defs>
 <ellipse cx="184" cy="175" rx="146" ry="42" fill="#041a7c" opacity=".19"/>
 <use href="#slab"/><use href="#slab" y="-20"/>
 <g transform="translate(0 -40)"><use href="#slab"/>
 <path d="M35 129l127-70q8-4 16-1l142 62q14 6 0 14l-130 70q-10 5-20 1L36 144q-15-7-1-15" fill="url(#paper)"/>
 <g stroke-linecap="round" stroke-width="6"><path d="M97 127l76-41" stroke="#3065e9"/><path d="M118 136l56-30m-37 40 84-45m-62 54 58-31m-38 41 83-46" stroke="#94b8fc"/></g>
 <g fill="#1d54cb"><circle cx="91" cy="115" r="5"/><circle cx="115" cy="102" r="5"/><circle cx="139" cy="89" r="5"/></g></g>
 <g transform="rotate(-9 264 78)"><circle cx="271" cy="80" r="44" fill="#037e82"/><circle cx="263" cy="76" r="44" fill="url(#mint)" stroke="#baffe8" stroke-width="2"/>
 <path d="M242 77l13 14 28-31" stroke="#073e69" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/></g>
 <path d="M52 33v24m-12-12h24m235 130v21m-10-11h21" stroke="#88ceff" stroke-width="3" stroke-linecap="round"/>
 </svg>`
}
function caseRows(items){
 return stack(items.map(it=>linkRow('case:'+it.id,`${it.period} · ${it.po} · ${it.ref}행`,`${nameOf(it.reason)} · ${it.revision}판`,esc(won(it.amount)))),'확인할 정산 사건이 없어요.')
}
const reasons={VERIFIED:'검증 완료',CLAIMED:'담당 실행기 배정',SAME_LEDGER:'같은 근거 재사용',
 PAUSED:'일시 정지',REVOKED:'위임 철회',RESUMED:'다시 시작',EXPIRED:'담당 시간 만료',
 CLOCK_REVERSED:'시계 확인 필요',NOT_AUTHORIZED:'위임 확인 필요',INPUT_PINNED:'입력 판본 확정',
 BOOKING_CHANGED:'예약 변경',SUPERSEDED:'새로 선택한 원장으로 교체',CANCELLED:'예약 취소',DEADLINE:'기한 도달'}
const reasonName=key=>reasons[key]||blockReason(key)||'상세 기록 확인'
function runRows(rows=office.recent){
 return stack(rows.map(r=>linkRow('trace:'+r.id,`정산 #${r.id} · ${r.period}`,`시도 ${r.generation}회 · ${reasonName(r.reason_code)}`,tag(nameOf(r.state),r.state==='PUBLISHED'?'green':'warn'))),'아직 실행 기록이 없어요.')
}
function taskRows(rows){
 return stack(rows.map(r=>`<div class="row datum"><span>${kst(r.due)} KST · ${r.attempts}회 확인</span>${button('cancel:'+r.id,'예약 취소')}</div>`),'예약된 회차가 없어요.')
}
function grantList(rows,inbox){
 return rows.filter(g=>!inbox||g.state==='PENDING_APPROVAL').map(grantCard).join('')
}
const older=(action,show,label)=>show?button(action,label,'text'):''
const moreGrants=()=>older('olderGrants',extras.grant_cursor,'이전 위임 더 보기')
async function continueList(verb){
 const [endpoint,cursor,box]={
  olderRuns:['run.list',office.runs_cursor,'runRows'],
  olderTasks:['booking.list',office.tasks_cursor,'taskRows'],
  olderGrants:['grant.list',extras.grant_cursor,'grantRows'],
 }[verb]
 const node=$(box)
 if(!node||!cursor)return
 let data
 try{data=await read(endpoint,{cursor})}
 catch(error){
  if(error.code==='LIST_CHANGED'&&node.isConnected){
   await refresh('목록이 바뀌어 최신 순서로 갱신했어요. 변경된 내역을 다시 확인하세요.')
   return
  }
  throw error
 }
 if(!node.isConnected)return
 const first=node.children.length
 if(verb==='olderRuns'){
  office.recent.push(...data.items)
  office.runs_cursor=data.cursor
  node.insertAdjacentHTML('beforeend',runRows(data.items))
 }else if(verb==='olderTasks'){
  office.tasks.push(...data.items)
  office.tasks_cursor=data.cursor
  node.insertAdjacentHTML('beforeend',taskRows(data.items))
 }else{
  grants.push(...data.items)
  extras.grant_cursor=data.cursor
  node.insertAdjacentHTML('beforeend',grantList(data.items,pageKey==='decisions'))
 }
 const control=$('app').querySelector('[data-do="'+verb+'"]')
 if(!data.cursor)control?.remove()
 const added=node.children.length-first
 const next=node.children[first]
 if(next){
  next.tabIndex=-1
  next.focus()
 }else if(!data.cursor)$('app').querySelector('h1')?.focus()
 say(added?`기록 ${added}건을 더 불러왔어요.${data.cursor?'':' 마지막 기록입니다.'}`:'이 구간에 추가 승인 요청이 없어요.')
}
function countStrip(){
 const n=office.counts
 return `<div class="tiles">${stat('누적 검토본',n.outputs+'건','중복을 제외한 저장본')}${stat('확인할 사건',n.pending+'건','내 판단이 필요한 정산','orange')}${stat('추적 중',n.tracking+'건','읽음과 증빙 확인 위임')}${stat('해소한 사건',n.closed+'건',`전체 사건 ${n.total}건`,'teal')}</div>`
}
function intro(){
 const n=office.counts
 const g=active()
 const paused=g?.state==='PAUSED'
 const bill=office.items[0]
 const timeIssue=office.health==='CLOCK_CHANGED'
 const prompt=timeIssue?'PC 시각을 확인해 주세요.':paused?'정산 업무를 멈췄어요.':n.pending?`확인할 정산이 <em>${n.pending}건</em> 있어요.`:n.policy_pending?'위임 승인을 기다리고 있어요.':g?'지금은 확인할 정산이 없어요.':'첫 정산을 맡겨 보세요.'
 const explanation=timeIssue?'최근 기록보다 시간이 이릅니다. 날짜와 시각을 확인하고 다시 불러오세요. 기존 기록은 그대로 열어볼 수 있어요.':paused?'기존 기록은 유지됩니다. 재개할 때 위임 조건을 다시 확인해요.':bill?`${bill.po}에서 ${nameOf(bill.reason)} · ${won(bill.amount)}. 원전표와 검토 근거를 확인하세요.`:g?'등록한 위임 범위 안에서 예제 원장을 검산합니다.':'반품 5개로 생긴 정산 차이를 직접 확인하고 감액 증빙까지 추적해 보세요.'
 const next=timeIssue?button('refresh','다시 확인','light'):paused?button('resume:'+g.id,'업무 재개','light'):n.pending?go('decisions','근거 확인하기','light'):g?button('sample:base','합성 정산 실행','light'):go('people','직원 설정하기','light')
 return `<section class="cover"><div><div class="eyebrow">${icon('pulse')} 오늘의 브리핑 <i></i> ${esc(office.companies[office.workspace])}</div><h1 tabindex="-1">${prompt}</h1><p>${esc(explanation)}</p>
 <div class="actions">${next}${go(g?'work':'lab/practice',g?'업무 현황':'먼저 실습하기','ghost')}</div></div>${ledgerArt()}</section>`
}
function diagnostics(){
 const status=office.state==='PAUSED'?'일시 정지':nameOf(office.health)
 const source=office.source_health
 return panel('실행기 상태',`<dl class="facts">
 <dt>마지막 검산 성공</dt><dd>${kst(office.last_success,true)}</dd>
 <dt>실행기 마지막 신호</dt><dd>${kst(office.heartbeat,true)}</dd>
 <dt>처리 중 / 예약 대기</dt><dd>${office.counts.in_progress}건 / ${office.counts.queued}건</dd>
 <dt>미수신 / 유효한 빈 원장</dt><dd>${(source.MISSING||0)+(source.WAITING_SOURCE||0)}건 / ${source.EMPTY||0}건</dd>
 <dt>기한 초과 / 장애</dt><dd>${office.counts.overdue}건 / ${office.counts.incidents}건</dd>
 </dl>${office.health==='CLOCK_CHANGED'?'<p class="alert">PC 시각이 최근 기록보다 이릅니다. 시간을 확인한 뒤 새로고침하세요.</p>':''}${(office.incidents||[]).map(x=>`<p class="alert">${esc(blockReason(x.code))} · ${kst(x.opened_at)}</p>`).join('')}
 <div class="row info"><small>마지막 조회 ${kst(office.as_of_utc,true)} KST</small>${button('refresh',icon('reload')+' 새로고침','text')}</div>`,tag(status,office.health==='RECENT'?'green':'warn'))
}
function home(){
 const g=active()
 return intro()+countStrip()+`<div class="cols"><div>${panel('정산 결정함',caseRows(office.items.slice(0,4)),go('decisions','전체 보기','text'))}
 ${changes()}${panel('최근 업무',runRows(),go('work','기록 보기','text'))}</div><div>
 ${g?grantCard(g):panel('시작하는 방법',`<p>내장 직원이나 직접 만든 정산 담당자에게 합성 자료를 맡길 수 있어요.</p><div class="actions">${go('people','직접 만들기')}${go('market/workers','직원 둘러보기')}</div>`)}
 ${diagnostics()}</div></div>`
}
function grantButtons(g){
 const id=g.id
 const acts={DRAFT:['simulate','합성 시험'],TESTED:['request','승인 요청'],PENDING_APPROVAL:['review','승인 범위 확인'],ACTIVE:['pause','일시 정지'],PAUSED:['resume','재개']}
 const act=acts[g.state]
 return act?`<div class="actions">${button(act[0]+':'+id,act[1],g.state==='ACTIVE'?'':'primary')}${button('revokeView:'+id,'철회','text')}</div>`:''
}
const blockReason=code=>({
 BOOKING_CHANGED:'예약 승인과 원본이 달라 실행을 보류했어요',
 POLICY_CHANGED:'업무 처리 기준이 바뀌었어요',SIMULATION_CHANGED:'시험 증빙이 일치하지 않아요',
 APPROVAL_CHANGED:'승인 이력을 확인할 수 없어요',EXPIRED:'위임 기간이 지났어요',
 SOURCE_REVOKED:'공급자의 사용 조건을 확인할 수 없어요',REVOKED:'위임을 철회했어요',
 REAUTHORIZE_AFTER_RESTORE:'다른 위치에서 복원한 기록이에요'
})[code]||code
function grantCard(g){
 const labels={built_in:'기본 제공',custom:'직접 제작',candidate:'009 후보 · 실습만',market:'연구용 시험 명세'}
 return panel(`<span class="avatar">모</span> ${esc(g.spec.title)}`,`<p class="lead">${esc(labels[g.source])} · 정산 검토</p><p>${esc(g.spec.goal)}</p>
 <div class="scopeLine">합성 전표 읽기 · 내부 검토본 작성<br>지급, 발송, 원본 수정은 차단</div>
 <div class="row info"><small>위임 ${g.id} · ${g.revision}판${g.expires_at?' · 만료 '+kst(g.expires_at):''}</small>${tag('이용료 0원')}</div>
 ${g.reason?`<p class="alert">${esc(blockReason(g.reason))}. 다시 맡기려면 새 초안으로 시험하고 승인하세요.</p>`:''}
 ${grantButtons(g)}`,tag(nameOf(g.state),g.state==='ACTIVE'?'green':'warn'))
}
function people(){
 const g=active()
 const start=grants.some(entry=>entry.source==='built_in'&&!['BLOCKED','RETIRED'].includes(entry.state))?'':panel('정산 담당자',`<p>발주량과 순입고, 청구 차액을 행별로 비교하고 증빙 변경을 확인해요.</p>${button('draft','경리 모아 추가','primary')}`)
 return heading('내 AI 직원','허용 자료와 결과물을 정한 뒤 시험을 거쳐 승인합니다.',go('market/workers','AXMART³ 열기'))+
 `<div class="cols"><div>${start}<div id="grantRows">${grantList(grants,false)}</div>${moreGrants()}</div>
 <div>${g?runPanel():''}
 ${panel('직원 제작소',`<form id="create" class="inputs"><label>표시 이름<input name="title" maxlength="48" required value="우리 정산 담당자"></label>
 <label>맡길 업무<input name="goal" required maxlength="90" value="정산 차이 검토"></label>
 <p>현재 맡길 수 있는 업무는 정산 차이 검토입니다. 다른 업무는 지원 범위를 벗어나요.</p>
 <label class="agree"><input type="checkbox" name="confirmation" required>합성 원장과 내부 검토본만 사용하며, 차액이 있으면 소유자에게 알립니다.</label>
 <button class="primary">위임 초안 만들기</button></form>`)}
 ${panel('승인 이력',`<p>판본과 담당자별 처리 기록을 확인할 수 있어요.</p>${button('history','기록 열기')}`)}</div></div>`
}
function runPanel(){
 const paused=active()?.state!=='ACTIVE'||office.health==='CLOCK_CHANGED'
 return panel('정산 맡기기',`<p>한 달의 누적 합성 자료를 한 번씩 선택해 이전 근거와 비교하세요.</p>
 <div class="actions">${[['base','첫 원장'],['credit','감액 도착'],['lost','반품 누락'],['rewrite','원청구 변경']].map(([k,label])=>button('sample:'+k,label,k==='base'?'primary':'',paused)).join('')}</div>
 <p class="hint">지급과 외부 전송은 실행하지 않습니다.</p>`,tag('모아'))
}
function decisionsView(){
 const improvements=extras.bora?.items.filter(r=>r.state==='EVALUATED')||[]
 return heading('결정함','정산 예외와 새 위임 승인을 구분합니다.')+countStrip()+`<div id="grantRows">${grantList(grants,true)}</div>${moreGrants()}`+
 (improvements.length?panel('정책 승인 대기',boraQueue(improvements)):'' )+
 panel('증빙 확인',`<div id="decisionRows">${caseRows(office.items)}</div><div id="more">${office.pending_cursor?button('more','다음 사건 더 보기'):''}</div>`,tag(`대기 ${office.counts.pending}건`))+
 panel('추적·해소 기록',`<p>발주번호 또는 정산 월로 지난 사건의 처리 이력을 찾으세요.</p>${button('search','전체 사건 검색')}`)
}
function capacityPanel(){
 const d=extras.capacity
 if(!d || d.mode!=='LOCAL_REHEARSAL')return ''
 const labels={ALLOW:'여유 있음',CHECK_BUDGET:'사용량 점검',DEFER_OPTIONAL:'부가 조회 미룸',
  CALL_LIMIT:'횟수 소진 · 로컬 유지',BYTE_LIMIT:'용량 부족 · 로컬 유지'}
 const rows=d.scenarios.map(r=>`<div class="datum"><small>${r.used}회 사용 · ${r.bytes_left} B 남음${r.optional?' · 부가 조회':''}</small><b>${esc(labels[r.result])}</b></div>`).join('')
 return `<details id="capacity" class="box"><summary>동기화 한도 실습</summary>
 <p>현재 사건 건수와 검토본 수만 담으면 ${d.status_bytes} B예요. 한도를 가상의 하루 ${d.example_limit}회, ${d.example_volume} B로 놓고 다음 한 번을 계산했어요.</p>
 ${rows}<p class="hint">실습 중 외부 전송 ${d.outbound}건 · 전송 대기 ${d.waiting}건<br>한도가 끝나도 이 PC의 검산과 결정은 계속할 수 있어요.</p></details>`
}
function work(){
 const g=active()
 return heading('업무 현황','검산과 검토본 저장, 중단과 복구를 한 회차씩 확인하세요.',g?grantButtons(g):go('people','위임 설정'))+
 industryTabs()+
 `<div class="cols"><div>
 ${panel('실행 시간선',`<div id="runRows">${runRows()}</div>${older('olderRuns',office.runs_cursor,'이전 회차 더 보기')}`)}
 ${panel('예약 목록',`<div id="taskRows">${taskRows(office.tasks)}</div>${older('olderTasks',office.tasks_cursor,'다음 예약 더 보기')}`,button('schedule','예약 등록','',g?.state!=='ACTIVE'||office.health==='CLOCK_CHANGED'))}
 ${capacityPanel()}</div>
 <div>${g?runPanel():''}${diagnostics()}${panel('합성 실행기',`<p>시각이 지난 합성 예약을 한 건 확인해요. 브라우저를 닫은 뒤에는 설치본의 START.md에서 일괄 확인 방법을 볼 수 있어요.</p>${button('tick','지금 확인','',g?.state!=='ACTIVE'||office.health==='CLOCK_CHANGED')}`)}</div></div>`
}
function showReport(doc){
 proof=doc
 present('정산 검토본',`<p>${esc(doc.period)} · ${kst(doc.created,true)} · 지급 ${doc.payments}건</p>`+doc.lines.map(l=>`<section class="breakdown"><b>${esc(l.order)} · ${esc(l.line)}행</b><h2>${won(l.difference)}</h2><p>순입고 ${l.net}개 × ${l.price.toLocaleString()}원 = ${l.due.toLocaleString()}원<br>청구 ${l.bill.toLocaleString()}원 − 순입고 금액 ${l.due.toLocaleString()}원</p>${evidence(l)}</section>`).join('')+button('export','검증된 JSON 저장','primary'))
}
function evidence(line){
 return `<div class="evidence">${line.proof.map(r=>`<div><b>${esc(r.id)}</b><span>${r.returns?'반품':r.credits?'감액':r.source==='invoices'?'청구':'입고'} ${r.qty}개</span><small>${r.returns||r.credits?'원전표 '+esc(r.returns||r.credits):''}</small></div>`).join('')}</div>`
}
const caseStep=e=>`<li><b>${esc(e.actor)} · ${esc(nameOf(e.phase))}</b><p>${esc(e.detail)}</p><small>${kst(e.stamp,true)} · ${e.revision}판</small></li>`
const auditStep=r=>`<li><b>${esc(r.actor)} · ${esc(r.verb)} #${esc(r.target)}</b><small>${kst(r.at_utc,true)} · ${esc(r.reason)} · ${r.revision}판</small></li>`
function runStep(e){
 const time=[['대기',e.queue_ms],['계산',e.compute_ms],['확정 준비',e.commit_ms]]
  .filter(([,v])=>v!=null).map(([label,v])=>label+' '+v.toFixed(2)+'ms')
 return `<li><b>${esc(nameOf(e.result))} · ${esc(reasonName(e.reason_code))}</b>
 <small>${esc(e.reason_code)} · ${e.attempt}번째 시도</small>
 <div>${kst(e.at_utc,true)} KST</div>${time.length?`<small>${time.join(' · ')}</small>`:''}</li>`
}
function eventRows(kind,item){
 const render={trace:runStep,case:caseStep,audit:auditStep}[kind]
 const lines=item.events||item.items
 const action='olderEvents:'+kind+':'+(item.id||0)
 return `<ol class="steps" id="steps" data-before="${item.before||''}">${lines.map(render).join('')}</ol>${older(action,item.before,'이전 기록 더 보기')}`
}
async function continueEvents(kind,id){
 const el=$('steps')
 if(!el?.dataset.before)return
 const fields={before:Number(el.dataset.before)}
 if(kind!=='audit')fields.id=id
 const data=await read({trace:'run.detail',case:'case',audit:'history'}[kind],fields)
 if(!el.isConnected||!$('modal').open)return
 const first=el.children.length
 el.insertAdjacentHTML('beforeend',(data.events||data.items).map({trace:runStep,case:caseStep,audit:auditStep}[kind]).join(''))
 el.dataset.before=data.before||''
 if(!data.before)el.nextElementSibling?.remove()
 const next=el.children[first]
 if(next){next.tabIndex=-1;next.focus()}
}
async function openCase(id){
 const f=$('lookup')
 const search=f?searches.get(f):null
 const item=await read('case',{id})
 if(f&&(!f.isConnected||searches.get(f)!==search))return
 const prior=search?.versions.get(id)
 const update=prior&&prior!==item.revision?'<p class="alert">검색 뒤 기록이 바뀌었어요. 최신 근거부터 다시 확인하세요.</p>':''
 const buttons=(item.decision_allowed&&office.state==='ACTIVE'&&office.health!=='CLOCK_CHANGED')?`<div class="actions">${button('follow:'+id+':'+item.revision,'추가 증빙 확인 맡기기','primary')}${item.phase==='OPEN'?button('ack:'+id+':'+item.revision,'읽음 처리'):''}</div>`:''
 const info=item.damaged?'<p class="alert">검토본이 손상되어 판단과 저장을 중지했어요.</p>':
 `<div class="breakdown"><b>${esc(nameOf(item.reason))}</b><h2>${won(item.amount)}</h2><p>최초 순입고 ${item.base.net}개 → 현재 ${item.latest_line.net}개<br>청구 ${item.latest_line.bill.toLocaleString()}원 − 입고 공급가 ${item.latest_line.due.toLocaleString()}원</p>
 ${evidence(item.latest_line)}${button('read:'+item.latest,'검토본 열기','text')}</div>`
 present(`사건 ${id} · ${item.po} ${item.ref}행`,update+`<p class="hint">${esc(item.period)} 정산 · ${item.revision}판</p>`+info+buttons+`<h3>판단 기록 · 최신순</h3>${eventRows('case',item)}`)
}
function openTrace(r){
 present(`정산 #${r.id} · ${nameOf(r.state)}`,`<p>업무일 ${esc(r.business_day)} · 입력 ${r.input_revision}판</p>
 ${eventRows('trace',r)}
 ${r.job_id?button('read:'+r.job_id,'저장본 확인','primary'):''}
 ${r.prior_run?button('trace:'+r.prior_run,'이전 회차'):''}<p class="hint">추적 번호 ${esc(r.trace_id)}</p>`)
}

function searchBox(){
 present('업무 검색',`<form id="lookup" class="inputs"><label>발주번호 · 정산 월 · 사건 사유<input id="find" type="search" name="query" placeholder="P100" maxlength="64" required></label><button class="primary">검색하기</button></form>
 <p id="resultCount" role="status" class="hint"></p><div id="hits"></div><div id="nextHits"></div>`)
 $('find').addEventListener('input',()=>{
  const f=$('lookup')
  searches.delete(f)
  f.removeAttribute('aria-busy')
  $('hits').replaceChildren()
  $('nextHits').replaceChildren()
  $('resultCount').textContent=''
 })
 $('find').focus()
}
const searches=new WeakMap()

async function lookup(f,more=false){
 if(!f||!f.isConnected)return
 const query=f.elements.query.value.trim()
 if(!query){$('resultCount').textContent='검색할 내용을 입력하세요.';return}
 const previous=searches.get(f)
 if(more&&(!previous?.cursor||previous.query!==query))return
 const cursor=more?previous.cursor:null
 const call={query,cursor:null,count:more?previous.count:0,versions:more?previous.versions:new Map()}
 const current=()=>f.isConnected&&searches.get(f)===call
 searches.set(f,call)
 f.setAttribute('aria-busy','true')
 $('resultCount').textContent='기록을 읽고 있어요.'
 if(!more){$('hits').replaceChildren();$('nextHits').replaceChildren()}
 try{
  const result=await read('search',{query,...(cursor?{cursor}:{})})
  if(!current())return
  for(const row of result.items)call.versions.set(row.id,row.revision)
  const batch=result.items.map(r=>linkRow('case:'+r.id,`${r.period} · ${r.po} · ${r.ref}행`,
   `${nameOf(r.reason)} · ${r.revision}판 · ${won(r.amount)}`,tag(nameOf(r.phase))))
  const hits=$('hits')
  const index=hits.children.length
  if(more)hits.insertAdjacentHTML('beforeend',batch.join(''))
  else hits.innerHTML=stack(batch,'일치하는 사건이 없어요.')
  call.count+=batch.length
  call.cursor=result.cursor
  $('nextHits').innerHTML=older('olderSearch',call.cursor,'다음 검색 결과 보기')
  $('resultCount').textContent=call.cursor?`${call.count}건 표시 · 다음 결과가 있어요.`:`검색 결과 ${call.count}건`
  if(more)hits.children[index]?.focus()
 }catch(error){
  if(!current())return
  if(more)call.cursor=cursor
  $('resultCount').textContent=error.message
 }finally{
  if(current())f.removeAttribute('aria-busy')
 }
}
function nav(){
 pageKey=location.hash.startsWith('#/')?location.hash.slice(2):'home'
 const primary=pageKey.split('/')[0]
 $('nav').innerHTML=navItems.map(([path,label])=>`<a href="#/${path}"${path.split('/')[0]===primary?' class="selected" aria-current="page"':''}>${label}</a>`).join('')
 $('nav').classList.remove('open')
 $('menu').setAttribute('aria-expanded','false')
}
function render(){
 const oldFocus=$('app').contains(document.activeElement)?document.activeElement.dataset.do:null
 nav()
 $('context').innerHTML=`${tag('합성 실험실')}<span>${esc(office.companies[office.workspace])}</span>${tag(nameOf(office.state),office.state==='ACTIVE'?'green':'')}`
 $('period').textContent=`${kst(office.as_of_utc)} KST · ${nameOf(office.health)}`
 const pages={home,decisions:decisionsView,people,work,...ext.pages}
 const show=pages[pageKey]||pages[pageKey.split('/')[0]]||home
 $('app').innerHTML=show()
 if(oldFocus&&!$('modal').open){
  $('app').querySelector('[data-do="'+CSS.escape(oldFocus)+'"]')?.focus({preventScroll:true})
 }
 $('app').setAttribute('aria-busy','false')
 const title=$('app').querySelector('h1')
 document.title='SMAX² · '+(title?.innerText||'내 회사')
}
function companyView(route){
 if(route==='work')return 'work'
 if(route==='reports')return 'reports'
 if(route.split('/')[0]==='market')return 'market'
 if(route==='work/industry')return 'industry'
 if(route==='lab/improve')return 'improve'
 return 'desk'
}
async function refresh(text=''){
 const current=++seq, address=location.hash
 const route=address.startsWith('#/')?address.slice(2):'home'
 const valid=()=>current===seq && address===location.hash
 $('app').setAttribute('aria-busy','true')
 try{
  const next=await fetchAPI({action:'overview',view:companyView(route),...(office?{scope_ref:office.scope_ref}:{})})
  if(!valid())return
  const {panels,...summary}=next
  const {grants:people,...parts}=panels
  for(const row of [parts.brief,parts.week].filter(Boolean)){
   if(row.snapshot_id!==summary.snapshot_id || row.as_of_utc!==summary.as_of_utc)throw Error('집계 기준을 다시 확인해 주세요.')
  }
  // Training and team experiments own separate databases. Never open them on the home screen.
  const load=Object.hasOwn(ext.separate,route)?ext.separate[route]:null
  if(load)await load(parts,(action,fields={})=>fetchAPI({action,scope_ref:summary.scope_ref,...fields}))
  if(!valid())return
  office=summary
  grants=people
  extras=parts
  if(route==='lab/teams')teamResult=parts.teamResult
  render()
  say(text)
 }catch(error){
  if(!valid())return
  nav()
  $('app').innerHTML=heading('화면을 열지 못했어요','이미 요청한 업무는 기록에서 먼저 확인하세요.')+
   '<div class="actions">'+button('refresh','다시 불러오기','primary')+go('home','내 회사로 돌아가기')+'</div>'
  $('app').setAttribute('aria-busy','false')
  say(error.message,'error')
  throw error
 }
 return true
}
async function dispatch(key){
 const [verb,param,extra]=key.split(':')
 const id=Number(param), g=grants.find(item=>item.id===id)
 if(verb==='refresh'){await refresh('최신 기준으로 갱신했어요.'); return}
 if(!office){say('화면을 먼저 새로고침해 주세요.','error');return}
 if(verb==='company'){
  present('사업장 전환',`<p>사업장을 전환하면 보고 있던 근거와 검색 내용이 닫힙니다.</p>`+Object.entries(office.companies).map(([v,label])=>button('switch:'+v,esc(label),v===office.workspace?'primary':'',v===office.workspace)).join(' '));return
 }
 if(verb==='switch'){
  const auth=await read('select',{choice:param})
  sessionStorage.setItem(sessionKey,auth.key)
  seq++
  dismiss()
  office=null;grants=[];extras={};chosen='';teamResult=null;lesson=1
  $('app').replaceChildren();$('context').replaceChildren();$('period').textContent=''
  history.replaceState(null,'','/#/home')
  await refresh('사업장을 전환했어요.');return
 }
 if(verb==='search'){searchBox();return}
 if(verb==='olderSearch'){await lookup($('lookup'),true);return}
 if(['olderRuns','olderTasks','olderGrants'].includes(verb)){await continueList(verb);return}
 if(verb==='olderEvents'){await continueEvents(param,Number(extra));return}
 if(verb==='case'){await openCase(id);return}
 if(verb==='trace'){openTrace(await read('run.detail',{id}));return}
 if(verb==='more'){
  const res=await read('pending',{cursor:office.pending_cursor})
  office.items.push(...res.items)
  office.pending_cursor=res.pending_cursor
  $('decisionRows').innerHTML=caseRows(office.items)
  $('more').innerHTML=res.pending_cursor?button('more','다음 사건 더 보기'):''
  return
 }
 if(verb==='read'){showReport(await read('read',{id:param}));return}
 if(verb==='export'){
  const verified=await read('export',{id:proof.id})
  downloadReport(verified);return
 }
 if(verb==='history'){
  const data=await read('history')
  present('업무 이력',data.items.length?eventRows('audit',data):'<p>기록이 없어요.</p>');return
 }
 if(verb==='sample'){
  const saved=await mutate('run',{mode:'sample',scenario:param,period:period(office.as_of_utc)})
  await refresh()
  showReport(await read('read',{id:saved.job}));return
 }
 if(verb==='schedule'){
  const when=new Date(Date.now()+32400000+120000).toISOString().slice(0,16)
  present('합성 원장 한 번 예약',`<form id="booking" class="inputs"><label>실행 시각 · 한국 시간<input type="datetime-local" name="due" value="${when}" required></label><label class="agree"><input required type="checkbox" name="consent">승인한 합성 원장 한 건과 내부 검토본만 사용합니다.</label><p>시각이 지나면 지금 확인을 누르거나 설치본에서 일괄 확인하세요. 상주 작업은 설치되지 않아요.</p><button class="primary">등록</button></form>`);return
 }
 if(verb==='review'){
  present('위임 범위 확인',`<h3>${esc(g.spec.title)}</h3><p>${esc(g.spec.goal)}</p><p>합성 자료 읽기와 내부 검산만 허용됩니다. 30일 뒤 자동 만료되며 새 예약은 별도 신청해야 해요.</p><div class="scopeLine">권한 ${esc(g.allowed.join(' · '))}<br>자료 ${esc(g.resources.join(' · '))}<br>시험 ${esc(g.simulation_ref.slice(0,12))} · ${g.revision}판</div>${button('approve:'+id,'이 범위만 승인','primary')}`);return
 }
 if(verb==='revokeView'){
  present('위임을 철회할까요?',`<p>${esc(g.spec.title)}의 새 실행과 진행 중인 결과 저장을 중단합니다. 기존 이력은 유지됩니다.</p>${button('revoke:'+id,'위임 철회','primary')}`);return
 }
 if(verb==='draft')await mutate('draft',{},0)
 else if(verb==='tick'){
  const res=await mutate('poll_due')
  await refresh(res.dispatched?'예약 실행 기록을 확인하세요.':'지금 처리할 예약이 없어요.');return
 }else if(verb==='cancel')await mutate('cancel',{id})
 else if(['follow','ack'].includes(verb))await mutate(verb,{id,reason:verb==='ack'?'REVIEWED':'EVIDENCE_CHECK'},Number(extra))
 else if(['simulate','request','approve','pause','resume','revoke'].includes(verb)){
  const signed=verb==='approve'?{simulation_ref:g.simulation_ref,scope_digest:g.scope_digest}:{}
  await mutate(verb,{id,...signed},g.revision)
 }else{
  for(const run of ext.actions)if(await run(verb,param,extra))return
  return
 }
 dismiss()
 await refresh(verb==='simulate'?'합성 원장 두 건을 검산했어요.':'변경 사항을 저장했어요.')
}
function failed(error){
 $('app').setAttribute('aria-busy','false')
 if($('modal').open)present('다시 확인해 주세요',`<p>${esc(error.message)}</p>${button('refreshClose','새로고침')}`)
 say(error.message,'error')
}
function handle(fn){
 Promise.resolve().then(fn).catch(failed)
}
function mount(){
 const tools=document.querySelector('.tools')
 tools.querySelector('[data-action=search]').innerHTML=icon('search')
 tools.querySelector('[data-action=company]').textContent='전환'
 $('menu').innerHTML=icon('menu')
 const collapseMenu=()=>{
  $('nav').classList.remove('open')
  $('menu').setAttribute('aria-expanded','false')
 }
 $('nav').addEventListener('focusout',event=>{
  if(event.relatedTarget && event.relatedTarget!==$('menu') && !$('nav').contains(event.relatedTarget))collapseMenu()
 })
 $('nav').addEventListener('click',event=>{
  const link=event.target.closest('a')
  if(link && link.hash===location.hash){
   collapseMenu()
   $('app').querySelector('h1')?.focus()
  }
 })
 $('modal').setAttribute('aria-labelledby','heading')
 $('modal').addEventListener('close',()=>{
  if($('modal').open)return
  const fallback=focusBefore?.dataset?.do&&document.querySelector('[data-do="'+CSS.escape(focusBefore.dataset.do)+'"]')
  const target=focusBefore?.isConnected?focusBefore:fallback
  if(target&&target!==document.body)target.focus({preventScroll:true})
  else document.querySelector('h1')?.focus({preventScroll:true})
  focusBefore=null
  if(!$('modal').open){$('detail').replaceChildren();proof=null}
 })
 $('app').insertAdjacentHTML('beforebegin','<div id="notice" role="status" hidden></div>')
 $('app').textContent='합성 사업장 기록을 여는 중입니다.'
 document.addEventListener('click',e=>{
  const el=e.target.closest('button[data-do],button[data-action]')
  if(!el||el.disabled||el.getAttribute('aria-busy')==='true')return
  const key=el.dataset.do||el.dataset.action
  if(key==='close'){dismiss();return}
  if(key==='menu'){
   const expanded=$('nav').classList.toggle('open')
   $('menu').setAttribute('aria-expanded',String(expanded))
   if(expanded)($('nav').querySelector('[aria-current]')||$('nav').querySelector('a'))?.focus()
   return
  }
  if(key==='refreshClose'){dismiss();handle(refresh);return}
  handle(async()=>{
   el.setAttribute('aria-busy','true')
   try{await dispatch(key)}finally{el.removeAttribute('aria-busy')}
  })
 })
 document.addEventListener('submit',e=>{
  e.preventDefault()
  const f=e.target, form=new FormData(f)
  handle(async()=>{
   if(f.id==='lookup'){await lookup(f);return}
   if(f.id==='create')await mutate('draft',{source:'custom',title:form.get('title'),goal:form.get('goal'),confirmation:form.has('confirmation')},0)
   else if(f.id==='booking')await mutate('schedule',{due:form.get('due'),consent:form.has('consent')})
   else return
   dismiss();await refresh('저장했어요.')
  })
 })
 document.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&office){e.preventDefault();searchBox()}
  if(e.key==='Escape'&&$('nav').classList.contains('open')){
   collapseMenu();$('menu').focus()
  }
 })
 window.addEventListener('hashchange',()=>handle(async()=>{
  dismiss()
  await refresh()
  $('app').querySelector('h1')?.focus()
 }))
 handle(refresh)
}

window.addEventListener('DOMContentLoaded',mount)
