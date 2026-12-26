const $=s=>document.querySelector(s), nav=$('#nav'), app=$('#app'), modal=$('#modal')
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const icons={
 search:'M18 18l4 4 M19 11a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
 menu:'M3 6h18M3 12h18M3 18h18',building:'M4 21V4h11v17M15 9h5v12M2 21h20M8 8h3m-3 4h3m-3 4h3',
 file:'M5 3h10l4 4v14H5z M14 3v5h5M9 12h6M9 16h4',arrow:'M5 12h14m-6-6 6 6-6 6',
 plus:'M4 3h12v18H4zM8 8h4m-4 4h4m5 3h6m-3-3v6',lost:'M4 3h12v18H4zM8 8h4m-4 4h4m5 3h6',
 change:'M12 4H4v16h16v-8M10 14l1-4 8-8 3 3-8 8z',chev:'M9 6l6 6-6 6',reset:'M4 4v6h6M4 10a8 8 0 1 1 1 7'}
const icon=k=>'<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[k]+'"/></svg>'
for(const k of ['menu','search'])$('[data-action='+k+']').innerHTML=icon(k)
const menus={home:'내 회사',decisions:'결정함',work:'업무 현황',people:'내 AI 직원',market:'AXMART³',lab:'성장 연구소',reports:'경영 보고서'}
const tabs={workers:'AI 직원 마켓',proof:'업무 능력 검증소',parts:'직원 부품',updates:'업데이트'}
const labels=['최초 검토','감액 증빙 도착','반품 전표 소실','원청구 변경','청구 자료 미수신','수량 단위 불일치']
const messages={
 WAIT_CREDIT:['감액 확인 필요','반품 5개가 청구서에 남아 있어요.','거래처에 감액 전표가 발행됐는지 확인하세요.'],
 RECONCILED:['해소','감액 전표로 차액이 해소됐어요.','원청구 I11에 연결된 감액 전표 C1을 확인했어요.'],
 HOLD_EVIDENCE:['증빙 소실 · 보류','반품 전표 RT1이 사라졌어요.','감액 없이 순입고만 늘었어요. 누락된 전표를 확인하세요.'],
 HOLD_REVISION:['원청구 변경 · 보류','원청구 수량이 95개로 바뀌었어요.','수정 근거가 없어 최초 청구서와 대조해야 해요.'],
 WAITING_SOURCE:['수신 대기','청구 자료가 도착하지 않았어요.','입고만 검산했어요. 청구액과 차액은 알 수 없어요.'],
 HOLD_UNIT:['단위 확인 · 보류','입고 단위가 발주와 달라요.','BOX를 EA로 임의 환산하지 않았어요.']}
const num=n=>n.toLocaleString('ko-KR'),won=n=>n==null?'계산 보류':num(n)+'원'
const item=data.catalog.items.find(x=>x.item_id==='il.matchdesk.reconcile')
const preview=data.catalog.previews.find(x=>x.item_id===item?.item_id)
const available=item?.state==='candidate'&&item.release==='hold'&&preview?.mode==='simulation_only'&&preview.role_id==='moa'
let current=0,draft=false,query='',route,tab
const line=()=>data.cases[current].lines[0]
const act=(key,label,cls='')=>'<button class="'+cls+'" data-action="'+key+'">'+label+'</button>'
const link=(name,label,cls='btn')=>'<a class="'+cls+'" href="#/'+name+'">'+label+'</a>'
const badge=a=>'<span class="pill '+(a.status==='RECONCILED'?'green':'warn')+'">'+messages[a.status][0]+'</span>'
function illustration(a,market=false){
 const qty=a.net, gap=qty==null?null:a.ordered-qty
 const box=(x,y,tint)=>`<g transform="translate(${x},${y})"><path fill="${tint[0]}" d="M0 0l25-13L50 0 25 13Z"/><path fill="${tint[1]}" d="M0 0l25 13v28L0 28Z"/><path fill="${tint[2]}" d="M25 13 50 0v28L25 41Z"/><path fill="#ffffff85" d="M10-5l5-3 25 13v11l-5 3V8Z"/><path stroke="#fff9" stroke-width="2" d="M5 23l8 4"/></g>`
 const blue=['#80beff','#367bf6','#1849bf'],amber=['#ffdb87','#ff9943','#db641b']
 let boxes=''
 for(let j=0;j<4;j++)for(let k=0;k<5;k++){
  let last=j===3&&k===4
  if(last&&gap!==0)continue
  boxes+=box(189+(k-j)*27,80+(j+k)*14,qty==null?['#dbe1ef','#b4c3da','#8195b7']:blue)
 }
 const accent=a.status==='RECONCILED'?'#087860':'#a14b0d'
 const label=market?'모아  /  정산 대조':gap==null?'단위 불일치':gap===0?'전표 누락':a.status==='RECONCILED'?'감액 '+gap+'개':'반품 '+gap+'개'
 return `<svg viewBox="0 0 510 310" role="img" aria-label="${label} · 합성 사례"><defs>
 <linearGradient id="body" x2=".6" y2="1"><stop stop-color="white"/><stop offset="1" stop-color="#bad6ff"/></linearGradient>
 <filter id="shadow" x="-50%" y="-50%" width="200%" height="200%"><feDropShadow dx="0" dy="10" stdDeviation="9" flood-color="#154798" flood-opacity=".18"/></filter></defs>
 <g style="display:${market?'none':'block'}"><g filter="url(#shadow)"><path fill="#99b6e9" d="M73 136v16l168 88 196-102v-16Z"/><path fill="#ccdefa" d="M73 136l168 88v16L73 152Z"/><path fill="#fff" stroke="#b9d2fa" d="M73 136 269 34l168 88-196 102Z"/></g>
 <g transform="translate(54 -15)">${boxes}</g>
 ${gap>0?'<path fill="#fff5dc" stroke="#ef932d" stroke-dasharray="4 3" d="M270 191l25-13 25 13-25 13Z"/><path d="M302 193Q342 209 388 196" fill="none" stroke="#ec8531" stroke-width="2" stroke-dasharray="5 4"/>'+box(376,176,amber):''}
 </g>
 ${market?'<g transform="translate(245 155)"><ellipse rx="198" ry="89" fill="none" stroke="#bcb1f9" stroke-width="2" stroke-dasharray="5 7" transform="rotate(-16)"/><circle r="120" fill="#e3ddff"/><circle r="103" fill="#f7f6ff"/><g transform="translate(-187 0) rotate(-12)" filter="url(#shadow)"><rect width="94" height="116" rx="12" fill="white"/><path stroke="#becdfd" stroke-width="7" d="M15 52h62M15 70h46M15 88h54"/><path stroke="#6741cf" stroke-width="10" d="M15 25h30"/></g><g transform="translate(128 -84) rotate(11)" filter="url(#shadow)"><rect width="74" height="74" rx="19" fill="#7353dd"/><path d="M17 37l13 13 26-29" fill="none" stroke="#fff" stroke-width="8" stroke-linecap="round"/></g></g>':''}
 <g transform="${market?'translate(166 38) scale(1.6)':'translate(44 73)'}" filter="url(#shadow)"><path stroke="#406ad6" stroke-width="5" d="M49 24V5"/><circle cx="49" cy="4" r="6" fill="#3773ff"/>
 <rect x="-6" y="39" width="112" height="34" rx="13" fill="#1d56de"/><rect width="100" height="76" rx="29" y="18" fill="url(#body)" stroke="#acccfa"/>
 <rect x="9" y="31" width="78" height="46" rx="20" fill="#132752"/>
 <path stroke="#5cf3f9" stroke-width="7" stroke-linecap="round" d="M35 49v10m26-10v10"/>
 <path fill="url(#body)" d="M23 91Q2 129 48 136Q94 129 73 91Z"/><circle cx="48" cy="112" r="8" fill="#3269ed"/></g>
 <g transform="${market?'translate(174 239)':'translate(330 225)'}"><rect width="143" height="39" rx="12" fill="#fff" stroke="#cbdcf8"/><text x="71" y="26" font-size="17" font-weight="bold" text-anchor="middle" fill="${market?'#6343bd':accent}">${label}</text></g>
 ${market?'':'<text x="187" y="274" text-anchor="middle" font-size="15" fill="#4d658e">상자 1개 = 수량 5개</text>'}</svg>`
}
function panel(a,src,name,val){
 const entries=a.proof.filter(r=>r.source===src)
 const formula=entries.map((r,j)=>(r.returns||r.credits?' − ':j?' + ':'')+num(r.qty)+(r.unit==='EA'?'개':' '+esc(r.unit))).join('')
 return `<div class="paper"><div class="row"><span>${name}</span><b>${won(val)}</b></div><div class="row"><small>${val==null?formula||'미수신':'('+formula+') × '+won(a.price)}</small><div>${entries.map(r=>act('proof:'+a.proof.indexOf(r),esc(r.id))).join('')}</div></div></div>`
}
function home(){
 const a=line(),[,title,hint]=messages[a.status]
 return `<div class="row"><h1>모아의 정산 검토</h1><select id="pick" aria-label="정산 상황 선택">${labels.map((v,i)=>'<option value="'+i+'" '+(i===current?'selected':'')+'>'+v+'</option>').join('')}</select></div>
 <div id="report" aria-live="polite"><div class="hero"><div class="summary">
 <div class="inline">${badge(a)}<small>${esc(a.order)} · ${esc(a.line)}</small></div>
 <h2>${title}</h2><div class="amount">${a.difference==null?'계산 보류':(a.difference>0?'+':'')+num(a.difference)+'<span>원</span>'}</div>
 <p>${hint}</p><div class="actions">${act('proof',icon('file')+'전표 근거 보기','primary')}${act('scope','모아의 업무 범위')}</div></div>
 <div class="art">${illustration(a)}</div></div></div>
 <div class="grid"><div class="card"><div class="row"><h2>정산 내역</h2><small>공급가 기준</small></div><p class="muted">발주 ${a.ordered}개 · 단가 ${won(a.price)} · ${esc(a.sku)}</p>
 ${panel(a,'receipts','순입고'+(a.net==null?'':' '+a.net+'개'),a.due)}
 ${panel(a,'invoices','청구 공급가',a.bill)}
 <div class="row paper"><b>차액</b><b class="blue">${a.difference>0?'+':''}${won(a.difference)}</b></div></div>
 <div class="card"><div class="row"><h2>같은 0원, 다른 결론</h2>${act('case:0',icon('reset')+'처음으로','text')}</div>
 <div class="sub">최초 원장에서 전표 한 장만 바꿔 보세요.</div>
 <div class="choices">${labels.slice(1,4).map((v,k)=>`<button data-action="case:${k+1}" aria-pressed="${current===k+1}"><span class="icon i${k+1}">${icon(['plus','lost','change'][k])}</span><span>${v}<small>${['C1 추가 · 5개 감액','RT1 누락 · 반품 5개','I11 수정 · 100개 → 95개'][k]}</small></span>${icon('chev')}</button>`).join('')}</div></div></div>`
}
const scope='<p>모아는 발주·입고·반품·청구·감액 자료를 대조하고 검토본과 미결 목록을 로컬에 저장해요.</p><p><b>대표만 결정할 일</b><br>예외 처리와 지급 승인</p><p><b>허용하지 않는 일</b><br>원본 수정, 외부 전송, 지급 실행</p>'
const options=()=>data.cases.map((b,i)=>`<button class="option" data-action="case:${i}"><span><b>${labels[i]}</b><small>${esc(b.id)} · ${won(b.lines[0].difference)}</small></span>${badge(b.lines[0])}</button>`).join('')
function market(){
 const navigation=Object.entries(tabs).map(([id,t])=>link('market/'+id,t,id===tab?'selected':'tab')).join('')
 const info={
 proof:['검증 기록','모아 · 정산 대조','목표 L4 · 검증 등급 미부여','6개 합성 상황은 체험용입니다. 실제 업무 성공률, 오탐률, 개입률, 복구율과 운영 비용은 미측정이에요. 검증된 버전과 배포 승인이 없어 실사용은 잠겨 있어요.'],
 parts:['부품을 조합하기 전에','등록된 부품 0개','합성 카탈로그','호환 버전과 의존성을 확인할 수 있는 부품이 아직 없어요.'],
 updates:['업데이트 내역','설치된 버전 없음','적용 가능 0건','실습용 후보는 설치되거나 자동 업데이트되지 않아요.']
 }
 let body
 if(data.local&&tab==='workers')return '<h1>AXMART³</h1><div class="tabs">'+navigation+'</div>'+localMarket()
 if(tab==='workers'){
 body=`<input class="filter" type="search" aria-label="업무 검색" placeholder="직원 이름이나 필요한 업무로 찾기" value="${esc(query)}">
 <div id="result">${available?`<div class="hero market"><div class="summary"><span class="pill">무료 · 합성 실습</span><h2>모아 · 정산 대조</h2><p>발주부터 감액까지 다섯 자료를 비교해<br>청구 차이와 근거 전표를 찾아요.</p><div class="actions">${act('demo','시험해 보기','primary')}${draft?link('people','내 초안 보기'):act('draft','내 회사에 추가')}</div></div><div class="art">${illustration(data.cases[0].lines[0],true)}</div></div>
 <div class="grid"><div class="card"><h2>맡길 수 있는 일</h2>${scope}</div><div class="card"><h2>실사용 전 확인</h2><p>검증된 버전과 실행 승인이 없는 후보예요. 추가해도 실제 자료를 읽거나 업무를 시작하지 않아요.</p>${link('market/proof','검증 기록 확인 '+icon('arrow'))}</div></div>`:'등록된 후보가 없어요.'}</div><p id="empty" hidden>일치하는 업무가 없어요. ‘정산’으로 검색해 보세요.</p>`
 }else{
 const [name,title,flag,text]=info[tab]
 body=`<div class="card"><span class="pill">${flag}</span><div class="sub">${name}</div><h2>${title}</h2><p>${text}</p>${link('market/workers','직원 마켓 보기')}</div>`
 }
 return '<h1>AXMART³</h1><div class="tabs">'+navigation+'</div>'+body
}
function pages(){
 if(data.local && !["lab","market"].includes(route))return officePage()
 const a=line(),open=a.status!=='RECONCILED'
 const card=(title,body)=>'<div class="card"><h2>'+title+'</h2>'+body+'</div>'
 switch(route){
 case 'home':return home()
 case 'market':return market()
 case 'people':return '<h1>내 AI 직원</h1>'+card('모아 · 정산 검토',scope+'<p class="pill">'+(draft?'정산 대조 초안 1개 · 비활성 · 이 탭에서만 유지':'기본 실습 직원 · 운영 위임 없음')+'</p><div class="actions">'+link('market/workers','AXMART³ 열기')+act('demo','실습하기','primary')+(draft?act('discard','초안 취소'):'')+'</div>')
 case 'lab':if(data.local&&location.hash==='#/lab/preview')return home();return '<h1>성장 연구소</h1>'+card('정산 실습실','<p>상황을 선택해 최초 검토와 비교하세요. 각 상황은 독립된 합성 예시예요.</p>'+options())
 case 'decisions':return '<h1>결정함</h1>'+card('확인할 일 '+Number(open)+'건','<p>'+labels[current]+' · '+messages[a.status][1]+'</p><p>'+messages[a.status][2]+'</p><div class="actions">'+act('proof','전표 확인')+link('home','정산 검토로 이동','btn primary')+'</div>')
 case 'work':return '<h1>업무 현황</h1>'+card('모아의 회차 기록','<p>최초 검토에서 갈라진 다섯 가지 상황입니다. 현재 선택은 '+labels[current]+'입니다.</p>'+options())
 case 'reports':return '<h1>경영 보고서</h1>'+card('정산 검토본 · '+labels[current],'<p>선택한 합성 회차 한 건만 포함해요. 사업장 전체 집계가 아닙니다.</p>'+panel(a,'receipts','순입고',a.due)+panel(a,'invoices','청구',a.bill)+'<p>차액 '+won(a.difference)+' · '+messages[a.status][0]+'</p>'+act('download','이 회차 저장 (JSON)','primary'))
 }
}
function filter(){
 const empty=!('모아 정산 대조 청구 반품 입고 발주 감액 matchdesk'.includes(query.toLowerCase().trim()))
 $('#empty').hidden=!empty
 $('#result').hidden=empty
}
function menu(value){nav.classList.toggle('open',value);$('#menu').setAttribute('aria-expanded',String(value))}
function draw(){
 const [path,sub]=location.hash.slice(2).split('/')
 route=Object.hasOwn(menus,path)?path:'home'
 tab=Object.hasOwn(tabs,sub)?sub:'workers'
 document.title='SMAX² · '+menus[route]
 menu(false)
 nav.innerHTML=Object.entries(menus).map(([k,v])=>link(k==='market'?'market/workers':k,v,(route===k?'selected ':'')+(k==='market'?'marketLink':'navLink'))).join('')
 if(data.local){drawOffice();return}
 $('#context').innerHTML=icon('building')+'내 회사 <span class="pill">합성 실습</span>'
 $('#period').textContent=data.period+' 기준 · 로컬 검토본 · 지급 0건'
 app.innerHTML=pages()+'<div class="foot">합성 자료로 만든 검토본입니다. 실제 원장 연결 · 송금 · 외부 전송 없음</div>'
 if($('#pick'))$('#pick').onchange=e=>choose(Number(e.target.value))
 if($('.filter')){filter();$('.filter').oninput=e=>{query=e.target.value;filter()}}
 window.scrollTo(0,0)
}
function choose(i){
 if(data.local){current=i;draw();return}
 current=i
 if(route==='home')draw()
 else location.hash='/home'
}
function dialog(title,content){
 $('#heading').textContent=title
 $('#detail').innerHTML=content
 if(!modal.open)modal.showModal()
}
function search(){
 dialog('메뉴와 업무 찾기','<input id="find" type="search" placeholder="예: 모아, 정산, 마켓" aria-label="검색어"><div id="hits"></div>')
 const input=$('#find')
 input.oninput=()=>{
 const keys=['모아 정산','결정함','전표 회차','모아 직원','마켓 채용','실습','저장']
 $('#hits').innerHTML=Object.entries(menus).map(([k,v],i)=>(v+' '+keys[i]).toLowerCase().includes(input.value.trim().toLowerCase())?link(k,v+' '+icon('arrow'),'option'):'').join('')||'검색 결과가 없어요.'
 }
 input.oninput();input.focus()
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-action]')
 if(!e.target.closest('nav,#menu'))menu(false)
 if(e.target.closest('a')){modal.close();menu(false)}
 if(!b)return
 const [action,arg]=b.dataset.action.split(':')
 const a=line()
 switch(action){
 case 'case':if(data.local){current=Number(arg);location.hash='/lab/preview';draw()}else choose(Number(arg));break
 case 'menu':menu(!nav.classList.contains('open'));break
 case 'close':modal.close();break
 case 'company':if(data.local){officeInfo();break}dialog('합성 사업장 · DEMO','<p>대표 관점의 오프라인 체험입니다. 실사용 계정과 연결되지 않아요.</p>');break
 case 'search':search();break
 case 'scope':dialog('모아의 업무 범위',scope+link('market/workers','AXMART³에서 보기','btn primary'));break
 case 'proof':dialog('전표 근거 · '+esc(a.order),'<p>발주 '+a.ordered+'개 × '+won(a.price)+(a.remaining==null?'':' · 잔량 '+a.remaining+'개')+'</p>'+
 a.proof.map((r,j)=>'<div class="detail '+(j===Number(arg)?'mark':'')+'"><code>'+esc(r.id)+'</code><span>'+(r.returns?'반품 ← '+esc(r.returns):r.credits?'감액 ← '+esc(r.credits):r.source==='receipts'?'입고':'청구')+'</span><b>'+r.qty+' '+esc(r.unit)+' × '+won(r.unit_price)+'</b></div>').join('')+
 '<p>'+(a.difference==null?messages[a.status][2]:won(a.bill)+' − '+won(a.due)+' = '+won(a.difference))+'</p>'+badge(a));break
 case 'demo':location.hash='/lab/practice';break
 case 'draft':if(data.local){location.hash='/market/workers';document.getElementById('localMoa')?.scrollIntoView();break}if(available)dialog('모아에게 정산 대조 맡기기',scope+'<p>비활성 초안만 만듭니다. 새로고침하면 사라져요.</p>'+act('confirm','초안 추가','primary'));break
 case 'confirm':if(!data.local&&available){draft=true;modal.close();location.hash='/people'}break
 case 'discard':draft=false;draw();break
 case 'download':{
 const file=document.createElement('a')
 file.href=URL.createObjectURL(new Blob([JSON.stringify({synthetic:true,workspace:'DEMO',period:data.period,...data.cases[current]},null,2)],{type:'application/json'}))
 file.download='SMAX-'+data.cases[current].id+'.json'
 file.click();setTimeout(()=>URL.revokeObjectURL(file.href),1000);break
 }
 }
})
document.addEventListener('keydown',e=>{
 if(e.key==='Escape')menu(false)
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();search()}
})
window.addEventListener('hashchange',()=>{modal.close();draw()})
if(!data.local)draw()
