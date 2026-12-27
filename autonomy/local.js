const names={NONE:'채용 전',DRAFT:'위임 초안',TESTED:'시험 통과',PENDING_APPROVAL:'승인 대기',ACTIVE:'업무 가능',PAUSED:'일시 정지'}
const verbs={follow:'추가 증빙 확인',schedule:'예약 등록',cancel:'예약 취소',ack:'결정함 확인',retry:'자료 재확인',stopdaily:'반복 종료',hire:'모아 채용',test:'합성 시험 통과',request:'권한 검토 요청',approve:'수동 위임 승인',pause:'업무 정지',resume:'업무 재개',reset:'버전 변경 · 재시험 필요'}
const reasons={WAIT_CREDIT:'감액 확인 필요',CHECK_SHORT:'청구 부족 확인',RECONCILED:'금액 일치',HOLD_QUANTITY:'발주 초과',EMPTY:'순수량 없음'}
const sessionKey='smax-local-'+location.port
if(location.hash.startsWith('#key=')){
 sessionStorage.setItem(sessionKey,location.hash.slice(5))
 history.replaceState(null,'','/#/home')
}
let office,working=false,lastReport
const cards=(title,body)=>'<div class="card"><h2>'+title+'</h2>'+body+'</div>'
const eventTime=stamp=>new Date(stamp).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',hour12:false})
const action=(key,label,cls='')=>'<button class="'+cls+'" data-local="'+key+'">'+label+'</button>'
async function api(action,fields={}){
 const res=await fetch('/local',{method:'POST',headers:{'Content-Type':'application/json','X-Smax':sessionStorage.getItem(sessionKey)||''},
 body:JSON.stringify({action,rev:office?.rev,version:office?.version,...fields})})
 if(!res.ok)throw Error((await res.json().catch(()=>({}))).error||'실행기 연결을 확인하고 SMAX.cmd로 다시 열어 주세요.')
 return res.json()
}
function officeInfo(){
 dialog('내 회사 · 이 PC', '<p>한 Windows 계정에서 사용하는 개인용 정산 도구예요. 동일 계정 사용자는 검토본을 볼 수 있어요.</p><p>저장 위치<br><code>%LOCALAPPDATA%&#92;IL-LABS&#92;SMAX-Square&#92;company.sqlite3</code></p><p>원본 파일은 수정하지 않아요. 검토본에는 선택한 전표의 수량, 단가, 품목과 식별자가 남아요.</p><p>창을 닫아도 직원과 검토본이 남아요. 실행 창을 종료했다면 SMAX.cmd를 다시 실행하세요.</p>')
}
function localMarket(){
 return `<input class="filter" type="search" placeholder="직원 이름이나 필요한 업무로 찾기" aria-label="업무 검색" value="${esc(query)}">
 <div id="result"><div class="hero market" id="localMoa"><div class="summary"><span class="pill">무료 · 내장 도구 1.0</span>
 <h2>모아 · 정산 대조</h2><p>직접 고른 CSV 한 장에서 반품과 감액을 확인하고<br>발주행별 차이를 검토본으로 남겨요.</p>
 <div class="actions">${office.state==='NONE'?action('hire','내 회사에 추가','primary'):link('people','모아에게 가기','btn primary')}${act('demo','실습하기')}</div></div><div class="art">${illustration(data.cases[0].lines[0],true)}</div></div>
 <div class="grid">${cards('모아가 맡는 일',scope)}${cards('이 PC에서만 실행','<p>내장 정산 계산기를 사용해요. 사용자가 선택한 한 회차만 처리하고 자동으로 폴더를 읽지 않아요.</p><p>마켓의 외부 배포 후보는 실습 전용으로 유지됩니다.</p>'+link('market/proof','검증 기록 보기'))}</div></div><p id="empty" hidden>‘정산’으로 검색해 보세요.</p>`
}
function jobList(){
 if(!office.jobs.length)return '<p>아직 맡긴 정산이 없어요.</p>'
 return office.jobs.map(j=>j.damaged?'<p>저장본 손상 · 열람 차단</p>':`<button class="option" data-local="read:${j.id}"><span><b>${j.period} · ${modeName[j.mode]}</b><small>${eventTime(j.stamp)} · ${j.count}개 발주행</small></span><span class="pill ${j.open?'warn':'green'}">파일 차이 ${j.open}건</span>${icon('chev')}</button>`).join('')
}
function assignment(){
 const month=new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'}).slice(0,7)
 return `<div class="card"><div class="row"><h2>정산 한 건 맡기기</h2>${action('template','예제 CSV 받기','text')}</div>
 <p>한 달의 발주 · 입고 · 반품 · 청구 · 감액 자료를 한 파일로 준비해 주세요.</p>
 <label>정산 월　<input id="month" type="month" value="${month}" required></label>
 <label class="drop">내 PC에서 CSV 선택<input type="file" id="ledger" accept=".csv"></label>
 <div class="actions">${action('file','선택한 파일 검토','primary')}${action('sample','합성 예제로 맡기기')}</div>
 ${samples()}<details><summary>입력 양식과 저장 범위</summary><p>UTF-8 CSV · 최대 500행, 250 KB · 원화 공급가 · EA · 양의 정수. 발주 전표는 발주번호와 동일하게, 반품은 원입고를, 감액은 원청구를 참조하세요. 모든 발주행에 입고와 청구가 필요해요.</p><p>원본을 수정하거나 외부로 보내지 않아요. 전표 정보가 이 PC의 검토본에 남아요. 같은 월의 같은 파일은 기존 결과를 열어요. 같은 정산 월·발주번호·행을 후속 자료로 연결해요. 같은 발주행의 전표를 빠짐없이 넣어 주세요.</p></details></div>`
}
function officePage(){
 const state=office.state, active=state==='ACTIVE'
 const employees=state==='NONE'?0:1
 const history=office.events.map(e=>'<div class="paper">'+verbs[e.action]+'<br><small>'+eventTime(e.stamp)+'</small></div>').join('')
 const ledger=cards('저장한 검토본',jobList())
 if(route==='reports')return '<h1>경영 보고서</h1>'+ledger
 if(route==='work')return '<h1>업무 현황</h1>'+morning()+agenda()+'<div class="grid split">'+ledger+cards('위임 기록',history||'<p>아직 위임한 업무가 없어요.</p>')+'</div>'
 if(route==='decisions')return '<h1>결정함</h1>'+morning()+decisions()+(state==='PENDING_APPROVAL'?cards('위임 승인 1건',scope+action('scope','권한 검토','primary')):'')
 const flow={
 NONE:['첫 직원을 데려오세요.','모아가 정산 차이와 근거 전표를 찾아요.',link('market/workers','AXMART³에서 모아 보기','btn primary')],
 DRAFT:['모아가 합류했어요.','먼저 합성 자료로 12만 원 차이와 감액 후 0원을 검산해요.',action('test','합성 시험 실행','primary')],
 TESTED:['두 가지 검산을 통과했어요.','반품 미반영 +120,000원 · 감액 반영 0원',action('request','위임 요청 만들기','primary')],
 PENDING_APPROVAL:['맡길 범위를 확인해 주세요.','선택한 CSV만 읽고 검토본을 이 PC에 저장합니다.',action('scope','권한 검토','primary')],
 ACTIVE:['모아에게 정산을 맡기세요.','직접 선택한 파일만 검토해요. 지급과 발송은 하지 않아요.',action('assign','업무 맡기기','primary')+action('pause','일시 정지')],
 PAUSED:['모아의 업무가 멈춰 있어요.','기존 검토본을 볼 수 있어요. 새 정산은 재개 후에 가능해요.',action('resume','업무 재개','primary')]
 }[state]
 return `<h1>${menus[route]}</h1>${active||office.night.tasks.length||office.night.daily?morning():""}<div class="hero"><div class="summary"><span class="pill">${employees?'모아 · ':''}${names[state]}</span><h2>${flow[0]}</h2><p>${flow[1]}</p><div class="actions">${flow[2]}</div></div><div class="art">${illustration(data.cases[0].lines[0],true)}</div></div>
 <div class="grid">${active?assignment():cards('업무 범위',scope+act('demo','정산 실습실'))}${ledger}</div>${route==='people'&&history?cards('최근 위임 기록',history):''}`
}
function drawOffice(){
 if(!office)return
 const practice=route==='lab'
 $('#context').innerHTML=icon('building')+'내 회사 <span class="pill">'+(practice?'합성 실습':'내 PC · '+names[office.state])+'</span>'
 $('#period').textContent=practice?'실습 전용 · 저장 안 함':'검토본 '+office.jobs.length+'건 · 지급 0건'
 app.innerHTML=pages()+'<div class="foot">SMAX² 로컬판 · 선택한 업무만 실행 · 외부 전송 없음</div>'
 if(office.ordersEnabled&&['home','decisions'].includes(route)){
  app.insertAdjacentHTML('afterbegin','<section class="card" id="order-inbox" style="margin-bottom:18px;overflow-wrap:anywhere"><div class="order-results">주문 검산 연결 중…</div><details><summary style="cursor:pointer;margin-top:10px">자동 수신 위치와 중지 방법</summary><p>고객 AI가 완성된 .ready.json 파일을 넣으면 검산합니다. 이 창을 연 실행 콘솔을 닫으면 자동 수신이 멈춥니다.</p><code>%LOCALAPPDATA%/IL-LABS/SMAX-Square/orders-v1/inbox</code><p>이 PC에 결과를 보관합니다. 개인 전용 Windows 계정에서 사용하세요.</p></details></section>')
  loadOrders()
 }
 if($('#pick'))$('#pick').onchange=e=>choose(Number(e.target.value))
 if($('.filter')){filter();$('.filter').oninput=e=>{query=e.target.value;filter()}}
 window.scrollTo(0,0)
}
function showReport(r){
 lastReport=r
 dialog('정산 검토본 · '+r.period,`<p>${modeName[r.mode]} · ${eventTime(r.created)}<br>개별 파일 검산 · 지급 실행 없음</p>${matchReport(r)}`+
 r.lines.map(l=>`<div class="paper"><span class="pill">${reasons[l.status]||'확인 필요'}</span><h3>${esc(l.order)} / ${esc(l.line)} · ${esc(l.sku)}</h3>
 <b class="blue">${l.difference>0?'+':''}${won(l.difference)}</b><p>발주 ${l.ordered}개 · 순입고 ${l.net}개 × ${won(l.price)}<br>청구 ${won(l.bill)} − 입고 ${won(l.due)}</p>
 <details><summary>근거 전표 ${l.proof.length}개</summary>${l.proof.map(d=>'<div class="detail">'+esc(d.id)+' · '+(d.returns?'반품 ← '+esc(d.returns):d.credits?'감액 ← '+esc(d.credits):d.source==='receipts'?'입고':'청구')+' · '+d.qty+'개</div>').join('')}</details></div>`).join('')+action('export','검토본 저장 (JSON)','primary'))
}
function download(name,text){
 const el=document.createElement('a')
 el.href=URL.createObjectURL(new Blob([text],{type:'application/octet-stream'}))
 el.download=name;el.click();setTimeout(()=>URL.revokeObjectURL(el.href),2000)
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-local]')
 if(!el||working)return
 const [cmd,id]=el.dataset.local.split(':')
 if(cmd==='timeline')return timeline(caseById(id))
 if(cmd==='plan')return plan()
 if(cmd==='scope')return dialog('모아 · 수동 위임 승인',scope+'<p>전표와 금액은 이 Windows 계정에 암호화 없이 저장돼요. 공유 PC에서는 예제만 사용하세요.</p><p>선택한 원화 CSV 한 건씩 검토합니다. 이 PC에 전표와 결과를 저장하며 정지하거나 버전이 바뀔 때까지 위임이 유지돼요. 예약은 별도 승인이 필요합니다.</p>'+action('approve','이 범위로 승인','primary'))
 if(cmd==='assign'){ $('#ledger').scrollIntoView({block:'center'});$('#ledger').focus();return }
 if(cmd==='template')return download('SMAX-sample.csv','\ufeff'+data.sample)
 if(cmd==='export')return download('SMAX-'+lastReport.period+'.json',JSON.stringify(lastReport,null,2))
 working=true
 el.disabled=true
 try{
  if(cmd==='read')return showReport(await api('read',{id}))
  let args={},actionName=cmd
  if(cmd==='follow')args={id:Number(id)}
  if(cmd==='trial'){
   const [cid,scenario]=id.split('_')
   actionName='run'
   args={mode:'sample',scenario,period:caseById(cid).period}
  }
  if(cmd==='scenario'){
   actionName='run'
   args={mode:'sample',scenario:id,period:$('#month').value}
  }
  if(cmd==='schedule')args=await scheduleFields()
  if(['cancel','ack','retry'].includes(cmd))args={id:Number(id)}
  if(cmd==='file'||cmd==='sample'){
   const f=$('#ledger').files[0]
   if(cmd==='file'&&(!f||f.size>250000||!f.name.toLowerCase().endsWith('.csv')))throw Error('250 KB 이하의 CSV 파일 한 개를 선택하세요.')
   actionName='run'
   args={mode:cmd,period:$('#month').value}
   if(cmd==='file')args.text=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())
  }
  office=await api(actionName,args)
  modal.close()
  if(cmd==='schedule')location.hash='/work'
  if(cmd==='hire')location.hash='/people'
  draw()
  if(office.selected&&cmd!=='trial')showReport(await api('read',{id:office.selected}))
 }catch(err){
  dialog('처리하지 못했어요','<p>'+esc(err.message)+'</p>'+action('state','최신 상태 불러오기'))
 }finally{working=false;el.disabled=false}
})
api('state').then(v=>{office=v;draw()}).catch(()=>dialog('연결 확인','<p>SMAX.cmd를 다시 실행해 주세요.</p>'))

// Do not replace file pickers, approval dialogs, or focused controls during refresh.
let polling=false
async function refreshNight(){
 if(polling||working||!office||modal.open||document.hidden||!$('.dawn'))return
 const prior=office
 polling=true
 try{
  const next=await api('state')
  if(working||office!==prior||modal.open||!$('.dawn'))return
  const changed=(x)=>JSON.stringify([x.rev,x.night.items,x.night.cases,x.night.tasks,x.night.daily,x.jobs])
  const updated=changed(prior)!==changed(next)
  const focused=document.activeElement
  if(updated&&(!$('#ledger')||!$('#ledger').files.length)&&!focused.matches('select,input,button,a')){
   const y=scrollY
   office=next
   draw()
   scrollTo(0,y)
  }else if(!$('.dawn').contains(focused)){
   if(!updated)office=next
   $('.dawn').outerHTML=updated?'<div class="dawn">업무 상태가 바뀌었어요. '+action('state','최신 상태 보기','text')+'</div>':morning()
  }
 }catch{
  if($('.dawn')&&!modal.open)$('.dawn').innerHTML='화면 연결이 끊겼어요. SMAX.cmd를 다시 열어 예약 상태를 확인하세요.'
 }finally{polling=false}
}
setInterval(refreshNight,15000)
document.addEventListener('visibilitychange',refreshNight)
window.addEventListener('focus',refreshNight)

// Local order verification. This view cannot grant permissions or change orders.
let orderBusy=false
const orderMoney=n=>n.toLocaleString('ko-KR')+'원'
const orderReason={DUPLICATE_LINE:'품목 행 번호 중복',DUPLICATE_DEPOSIT:'입금 기준 중복',MISSING_ORDER:'주문서 누락',MISSING_DEPOSIT:'입금 기준 누락',TOTAL_MISMATCH:'금액 불일치',EMPTY_OR_ROW_LIMIT:'빈 자료 또는 행 수 초과',REVISION_GAP:'앞 판본 미도착',STALE_REVISION:'이전 판본 재도착',KEY_REUSED:'요청 키 충돌',REVISION_CHANGED:'같은 판본 내용 변경',TOOL:'허용되지 않은 요청',JSON_OR_SIZE:'파일 형식 또는 크기 확인',UNREADABLE:'파일을 읽을 수 없음'}
const explainOrder=k=>esc(orderReason[k]||k)
function orderEvidence(r){
 const list=r.issues.map(x=>'<li>'+esc(x.order)+(x.line?' / '+esc(x.line):'')+' · '+explainOrder(x.code)+(x.delta_krw!=null?' · 차액 '+orderMoney(x.delta_krw):'')+'</li>').join('')
 dialog('검산 근거 · '+r.batch,'<p>주문 '+r.order_count+'건 · 품목 '+r.line_count+'행 · '+r.revision+'판</p><p>주문 합계 '+orderMoney(r.orders_krw)+' / 입금 기준 '+orderMoney(r.deposits_krw)+'</p><p>차액 '+orderMoney(r.delta_krw)+' (주문 − 입금)</p>'+(list?'<ul>'+list+'</ul><p>보류 사유 '+r.issue_count+'건 중 최대 10건입니다. 원본을 확인한 뒤 새 판본과 새 요청 키로 재검산하세요.</p>':'<p>주문별 금액이 모두 맞습니다. 지급하거나 주문을 변경하지 않았습니다.</p>')+'<p>자료 기준 '+eventTime(r.as_of)+'<br>검산 시각 '+eventTime(r.checked)+'</p><code style="overflow-wrap:anywhere">실행 번호 '+esc(r.run_id)+'</code>')
}
async function loadOrders(){
 const box=document.getElementById('order-inbox')
 if(!box||orderBusy||document.hidden||modal.open)return
 orderBusy=true
 try{
  const s=await api('orders.status')
  if(!box.isConnected)return
  const healthy=s.watch.ok&&Date.now()-Date.parse(s.watch.last)<35000
  const title=!healthy?'자동 수신 확인 필요':s.status==='WAITING'?'첫 주문 자료를 기다리는 중':s.status==='REVIEW'?'확인할 자료가 있어요':'주문별 금액이 일치합니다'
  const content='<div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:space-between;align-items:center"><h2 style="margin:0">주문 검산</h2><b style="color:'+(healthy&&s.status!=='REVIEW'?'#145d55':'#985400')+'">'+title+'</b></div>'+
  '<p>일치 '+s.match+'건　·　보류 '+s.hold+'건　·　수신 문제 '+s.errors+'건</p>'+
  s.problems.map(([f,k])=>'<p style="overflow-wrap:anywhere">'+esc(f)+' · '+explainOrder(k)+'</p>').join('')+
  s.items.slice(0,5).map((r,i)=>'<button data-order="'+i+'" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;text-align:left;background:#f0f5fb;color:#183654;width:100%;padding:12px;margin:6px 0;border:0;border-radius:10px;white-space:normal;overflow-wrap:anywhere"><b>'+esc(r.source)+' / '+esc(r.batch)+' · '+r.revision+'판</b><span>'+(r.status==='HOLD'?'보류 '+r.issue_count+'건 · 차액 '+orderMoney(r.delta_krw):'일치 · '+orderMoney(r.orders_krw))+'　근거 보기 →</span></button>').join('')+
  '<button type="button" data-pending-all>미해결 전체 보기 · '+s.pending_count+'건</button><br>'+
  '<small>최신 판본 기준 · 보류 우선 최대 5개 표시 · 지급 0건<br>최근 일치 '+(s.last_match?eventTime(s.last_match):'없음')+' · 자동 확인 '+(healthy?'10초 간격':'상태 확인 필요')+'</small>'
  const view=box.querySelector('.order-results')
  if(view.signature!==content){
   const focused=view.contains(document.activeElement)?document.activeElement.dataset.order:null
   view.signature=content
   view.innerHTML=content
   view.querySelector('[data-pending-all]').onclick=()=>openOrderPage([null])
   for(const b of view.querySelectorAll('[data-order]'))b.onclick=()=>orderEvidence(s.items[Number(b.dataset.order)])
   if(focused!=null)view.querySelectorAll('[data-order]')[Number(focused)]?.focus({preventScroll:true})
  }
 }catch{
  if(box.isConnected){
   const view=box.querySelector('.order-results')
   view.signature=null
   view.textContent='주문 검산 연결을 확인할 수 없습니다. SMAX.cmd를 다시 실행하세요.'
  }
 }
 finally{orderBusy=false}
}
setInterval(loadOrders,5000)
document.addEventListener('visibilitychange',loadOrders)
async function openOrderPage(stack){
 const cursor=stack[stack.length-1]
 dialog('주문 검산 · 미해결 전체','<p id="order-wait">기록 확인 중…</p>')
 const wait=document.getElementById('order-wait')
 try{
  const s=await api('orders.pending',{cursor})
  if(!modal.open||!wait.isConnected)return
  if(cursor===null)stack[0]=s.first_cursor
  const pos=s.count?(s.offset+1)+'–'+(s.offset+s.count)+' / '+s.total+'건':'미해결 항목 없음'
  const rows=s.items.map(x=>{
   if(!x.receipt)return '<p style="overflow-wrap:anywhere">수신 문제 · '+esc(x.file)+'<br>'+explainOrder(x.reason)+'</p>'
   const r=x.receipt
   const why=r.issues.map(y=>'<li>'+esc(y.order)+(y.line?' / '+esc(y.line):'')+' · '+explainOrder(y.code)+(y.delta_krw!=null?' · '+orderMoney(y.delta_krw):'')+'</li>').join('')
   return '<details style="padding:10px 0;overflow-wrap:anywhere"><summary style="cursor:pointer">'+esc(r.source)+' / '+esc(r.batch)+' · '+r.revision+'판 · 차액 '+orderMoney(r.delta_krw)+'</summary><ul>'+why+'</ul><small>실행 번호 '+esc(r.run_id)+'</small></details>'
  }).join('')
  dialog('주문 검산 · 미해결 전체','<p id="order-position">'+pos+'</p><small>처음 연 시점 기준입니다. 최신 결과는 창을 닫고 다시 확인하세요.</small>'+rows+
   '<div class="row">'+(stack.length>1?'<button id="order-prev">이전</button>':'')+(s.has_more?'<button id="order-next">다음</button>':'')+'</div>')
  const prev=document.getElementById('order-prev'),next=document.getElementById('order-next')
  if(prev)prev.onclick=()=>openOrderPage(stack.slice(0,-1))
  if(next)next.onclick=()=>openOrderPage([...stack,s.next_cursor])
  modal.scrollTop=0
 }catch{if(wait.isConnected)wait.textContent='목록을 열지 못했습니다. 창을 닫고 다시 확인하세요.'}
}
