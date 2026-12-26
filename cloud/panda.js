const stockLabels={REQUEST:'발주안 검토',BUDGET:'예산 부족',EXCESS:'과잉 주의',OK:'적정 재고',HOLD:'근거 확인',approveDraft:'내부 승인',rejectDraft:'반려',stockAck:'확인 완료',VOID:'기존 결정 무효'}
function pendingStock(){return (office.stock||[]).filter(c=>c.current&&!c.decision&&c.row.status!=='OK')}
function pandaCard(){
 const on=office.panda,active=office.state==='ACTIVE'
 const controls=on?link('work','재고 살펴보기','btn')+(active?action('pandaOff','협업 중지'):''):active?action('pandaHire','협업 범위 확인','primary'):link('people','모아 위임 먼저 하기','btn')
 const cube=(x,y,fill)=>`<g transform="translate(${x} ${y})"><path d="M0 14L26 0 52 14 26 28Z" fill="${fill}"/><path d="M0 14L26 28V57L0 43Z" fill="#67c8b4"/><path d="M26 28L52 14V43L26 57Z" fill="#268c87"/><path d="M10 9L36 23V32L42 29V19L16 5Z" fill="#fff8df"/><path d="M5 29L16 35V42L5 36Z" fill="#f4fff8"/></g>`
 return `<section class="panda"><div><small>AXMART³　 /　 INVENTORY</small><h2>판다 · 재고 관리</h2><p>${on?(active?'모아와 함께 입고·반출을 대조하고 발주안을 준비해요.':'모아가 정지되어 협업도 쉬고 있어요.'):'반품 5개, 창고에서도 5개가 나갔을까요?'} </p><div class="actions">${controls}</div></div>
 <svg aria-hidden="true" viewBox="0 0 210 150"><path fill="#c6e9de" d="M5 104L101 55 204 104 108 150Z"/>${cube(80,35,'#ffcb5c')}${cube(51,51,'#c2f5dd')}${cube(109,51,'#c2f5dd')}${cube(80,67,'#c2f5dd')}${cube(80,8,'#ffcd60')}<circle cx="158" cy="44" r="23" fill="#124f51"/><path d="M148 44l7 7 13-15" fill="none" stroke="white" stroke-width="4" stroke-linecap="round"/></svg></section>`
}
function inventoryRow(r){
 const b=r.stock
 const metrics=b&&r.available!=null?`<div class="pmetrics">${[['사용 가능',r.available],['신규 수요',b.demand],r.excess?['상한 초과',r.excess]:['부족',r.need]].map(([k,v])=>'<div><small>'+k+'</small><b>'+num(v)+'개</b></div>').join('')}</div>
 <p>실사 ${b.actual} − 예약 ${b.held} + 확정 입고 ${b.incoming} = ${r.available}개 · 상한 ${b.limit}개</p>
 ${r.need?'<p>전량 '+won(r.full)+' · 품목 예산 '+won(b.budget)+'<br><b>발주안 '+r.qty+'개 × '+won(r.price)+' = '+won(r.cost)+'</b> · 남는 부족분 '+(r.need-r.qty)+'개</p>':''}`:''
 return `<div class="stockline"><div class="row"><h3>${esc(r.sku)}</h3><span class="pill ${r.status==='OK'?'green':'warn'}">${stockLabels[r.status]}</span></div>
 ${r.historical?'<p>이전 시점 자료 · 현재 결정에 반영되지 않음</p>':''}
 ${r.issues.map(v=>'<p class="phold">'+esc(v)+'</p>').join('')}${metrics}
 <details><summary>모아 × 판다 · 수량 근거</summary>
 ${b?'<p>기초 '+b.start+' + 입고 '+r.inward+' − 반출 '+r.outward+' − 판매 출고 '+b.sold+' = '+r.count+'개 · 실사 '+b.actual+'개</p>':''}
 ${r.proof.map(v=>'<p>'+esc(v.ref)+' · '+v.kind+' '+v.expected+'개 ↔ '+esc(v.docs.join(', ')||'전표 없음')+' · '+v.actual+'개</p>').join('')}</details></div>`
}
function inventoryBoard(inbox=false){
 const rows=inbox?pendingStock():office.stock||[]
 if(!rows.length)return ''
 return cards('재고와 발주 검토 · '+rows.length+'건','<p>승인은 내부 검토 기록입니다. 주문과 결제는 실행하지 않아요.</p>'+rows.map(c=>{
  const can=office.panda&&c.current&&office.state==='ACTIVE'&&!c.decision
  const key=':'+c.token
  return '<div class="paper"><small>'+(c.scope==='demo'?'합성 예제':'원장 CSV')+' · '+c.period+' · '+eventTime(c.stamp)+'</small>'+inventoryRow(c.row)+
   (c.current?'':'<p>협업 중지 이력 · 재검토 필요</p>')+
   (c.decision?'<b>'+stockLabels[c.decision]+' · 실제 발주 0건</b>':'')+
   '<div class="actions">'+(can&&c.row.status==='REQUEST'?action('approveDraft'+key,c.row.qty+'개 초안 승인','primary')+action('rejectDraft'+key,'반려'):can&&['EXCESS','BUDGET'].includes(c.row.status)?action('stockAck'+key,'확인 완료'):'')+action('read:'+c.job,'정산 근거','text')+'</div>'+
   '<details><summary>판정 이력</summary>'+c.history.map(h=>'<p>'+eventTime(h.stamp)+' · '+stockLabels[h.status]+' '+(h.qty?h.qty+'개 · '+won(h.cost):'')+action('read:'+h.job,'근거','text')+'</p>').join('')+'</details></div>'
 }).join(''))
}
function stockExamples(){
 if(!office.panda)return ''
 return '<div class="pandaExample"><b>판다 × 모아 · 함께 시험하기</b><p>창고 자료를 붙인 원장 한 장으로 두 직원이 함께 일해요. 아래 연습은 합성 기록으로 남아요.</p><div class="actions">'+
 [['gap','반출 불일치'],['budget','5개 부족'],['ready','입고 1개 추가'],['excess','재고 과잉']].map(([k,v])=>action('scenario:'+k,v)).join('')+action('stockFile','통합 CSV 예제 받기','text')+'</div></div>'
}
function pandaHire(){
 dialog('판다 · 재고 협업 위임','<p>모아와 함께 선택·예약·자동 수신 원장의 창고 기록과 품목별 재고를 확인합니다. 모아에게 보내던 원장에 창고 자료가 없으면 근거 확인으로 남겨요.</p><p>실사에서 예약분을 빼고 확정 입고를 더해 수요와 비교합니다. 품목별 예산 안에서 발주안을 계산하고 원장과 교차 검산합니다. 실제 발주·결제 권한은 없습니다.</p>'+action('pandaOn','합성 시험 후 협업 승인','primary'))
}
