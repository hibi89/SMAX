const phases={OPEN:'확인 필요',TRACKING:'추적 중',CLOSED:'증빙 해소',ACK:'확인 완료'}
const caseReasons={HOLD_REVISION:'원전표 변경',HOLD_EVIDENCE:'증빙 소실 · 확인 필요',CREDIT_CHANGED:'감액 변경',PROVEN:'감액 근거 일치',REOPENED:'감액 취소 · 사건 재개',DAMAGED:'근거 확인 불가'}
const caseName=c=>caseReasons[c.reason]||reasons[c.reason]||'검토 필요'
const money=n=>n==null?'검산 보류':(n>0?'+':'')+won(n)
const caseById=id=>office.night.cases.find(c=>c.id===Number(id))
function caseTag(c){
 return '<span class="pill '+(c.phase==='CLOSED'?'green':c.phase==='OPEN'?'warn':'')+'">'+phases[c.phase]+'</span>'
}
function caseActions(c){
 return '<div class="actions">'+action('timeline:'+c.id,'판정 이력')+
 (c.phase==='OPEN'?action('ack:'+c.token,'확인 완료'):'')+
 (['OPEN','ACK'].includes(c.phase)&&office.state==='ACTIVE'&&c.reason!=='DAMAGED'?action('follow:'+c.token,'추가 증빙 확인','primary'):'')+'</div>'
}
function caseRow(c){
 return `<div class="caseRow"><div class="row"><div>${caseTag(c)} <small>${c.scope==='demo'?'합성 예제':'CSV'} · ${c.period} · 사건 #${c.id}</small></div><b class="blue">${money(c.amount)}</b></div>
 <div class="row"><h3>${esc(c.po)} / ${esc(c.ref)} · ${caseName(c)}</h3>${action('read:'+c.latest,'전표 근거','text')}</div>
 <p class="muted">${esc(c.detail)} · ${eventTime(c.stamp)}</p>${caseActions(c)}
 ${c.scope==='demo'&&office.state==='ACTIVE'?'<div class="trial"><small>후속 자료 실습</small><div class="actions">'+
 [['credit','감액 도착'],['lost','반품 소실'],['rewrite','청구 변경'],['base','최초 자료 / 감액 취소']].map(([code,label])=>action('trial:'+c.id+'_'+code,label,'text')).join('')+'</div></div>':''}</div>`
}
function trails(){
 const rows=office.night.cases.filter(c=>c.phase!=='OPEN')
 if(!rows.length)return ''
 return cards('추적과 처리 이력','<p class="sub">해소된 사건도 감액이 취소되면 다시 보고해요. 같은 월과 발주행의 후속 자료가 필요해요.</p>'+rows.map(caseRow).join(''))
}
function timeline(c){
 dialog('사건 #'+c.id+' · '+esc(c.po)+' / '+esc(c.ref),
 '<p>'+c.period+' · '+(c.scope==='demo'?'합성 예제':'선택·예약 CSV')+'</p>'+
 c.history.slice().reverse().map(t=>`<div class="caseRow"><div class="row">${caseTag(t)}<b>${money(t.amount)}</b></div>
 <small>${t.actor} · ${eventTime(t.stamp)}</small>
 <p>${esc(t.detail)}</p>${action('read:'+t.job,'당시 전표 보기','text')}</div>`).join(''))
}
function caseCounts(){
 const rows=office.night.cases
 return rows.length?'<p class="trackCounts">추적 중 '+rows.filter(c=>c.phase==='TRACKING').length+'건　·　증빙 해소 '+rows.filter(c=>c.phase==='CLOSED').length+'건</p>':''
}
function samples(){
 return '<details id="sampleFlow"><summary>모아의 증빙 추적 체험</summary><p>위 정산 월로 합성 자료를 넣어요. 최초 차액을 만든 뒤 결정함에서 ‘추가 증빙 확인’을 선택하고 돌아오세요. 감액 후 최초 자료를 다시 넣으면 취소를 재현해요.</p><div class="actions">'+
 [['base','최초 자료 / 감액 취소'],['credit','감액 C1 도착'],['lost','반품 RT1 소실'],['rewrite','청구 I11 변경']].map(([k,v])=>action('scenario:'+k,v)).join('')+'</div></details>'
}
function matchReport(r){
 const rows=office.night.cases.filter(c=>c.latest===r.id)
 return rows.length?'<div class="notice"><b>사건 판정</b>'+rows.map(c=>'<p>'+esc(c.po)+' / '+esc(c.ref)+' · '+phases[c.phase]+' · '+caseName(c)+'</p>').join('')+link('decisions','결정함에서 확인')+'</div>':''
}
