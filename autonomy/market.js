
const candidate='il.matchdesk.reconcile'
const marketTabs=[['market/workers','AI 직원'],['market/proof','검증소'],['market/parts','부품'],['market/updates','업데이트']]
function renderMarket(){
 const m=extras.market
 const labels={READY:'명세 검사 완료',BUILT_IN:'내장 목록',OFFLINE:'연결 끊김',QUARANTINED:'신규 명세 격리'}
 const top=heading('AXMART³','현재 사업장에 필요한 업무를 비교하고 위임 범위를 정해요.',tag('내장 마켓 이용료 0원','green'))+
 sectionTabs(marketTabs)+`<div class="row marketInfo"><div>${tag(labels[m.health],m.health==='READY'?'green':'')} ${esc(m.reason||'')} <small>마지막 유효 목록 ${kst(m.checked_at,true)}</small></div>
 ${go('people','내 AI 직원','text')}</div>`
 if(pageKey==='market/proof'){
  return top+panel('시험과 권한 근거',m.items.map(item=>linkRow('inspect:'+item.ref,item.ref,`버전 ${item.version||'미측정'} · 등급 ${item.level||'미부여'}`,tag('근거 확인'))).join(''))+
  panel('검증 범위','<p>예시는 제품의 동작을 살피는 합성 시험입니다. 실제 업무의 성공률과 오류율, 처리 비용은 측정 전입니다.</p>')
 }
 if(pageKey==='market/updates'){
  const part=m.items.find(i=>i.kind==='part')
  return top+`<div class="cols"><div>${panel('합성 발급자',`<p>시험용 명세를 로컬에서만 교체합니다. 009는 계속 미출시 상태이며 실제 설치는 일어나지 않아요.</p>
   <div class="actions">${button('marketRefresh:valid','시험 명세 1판','primary')}${button('marketRefresh:update','2판 비교')}${button('marketRefresh:offline','연결 끊김 시험')}</div>`)}
   ${panel('명세 오류 시험',`<p>유료 부품, 범위를 벗어난 권한이나 잘못된 의존성을 거절하고 마지막 유효 목록을 보존합니다.</p>
   <div class="actions">${button('marketRefresh:paid','유료 의존성')}${button('marketRefresh:cycle','의존성 순환')}${button('marketRefresh:expanded','권한 확대')}</div>`)}</div>
   <div>${panel('부품 회수',part?`<p>${esc(part.ref)}을 회수하면 영향을 받는 합성 위임과 결과 저장이 중단됩니다. 기존 원장과 검토본은 남습니다.</p>${button('withdrawView:'+part.ref,'회수 범위 확인','',part.withdrawn)}`:'<p>회수할 시험 명세가 없습니다.</p>')}</div></div>`
 }
 if(pageKey==='market/parts'){
  const parts=m.items.filter(it=>it.kind==='part')
  return top+panel('검산 구성 요소',stack(parts.map(p=>linkRow('inspect:'+p.ref,'정산 자료 표준화',p.ref,tag(p.withdrawn?'회수됨':'합성 부품'))),'시험용 부품을 아직 불러오지 않았어요.'),go('market/updates','시험 명세 보기','text'))
 }
 const extra=m.items.filter(it=>it.kind==='worker'&&!it.candidate)
 return top+`<div class="cols"><div>${panel('경리 모아 · 내장 정산',`<p>발주와 입고, 반품과 감액을 함께 대조하고 검토본에 전표 근거를 남깁니다.</p>
 <div class="scopeLine">합성 전표 읽기 · 내부 검토본 작성<br>지급과 거래처 연락은 허용하지 않아요.</div>
 <div class="actions">${grants.some(g=>g.source==='built_in'&&!['BLOCKED','RETIRED'].includes(g.state))?go('people','직원 확인'):button('draft','내 회사에 추가','primary')}${go('lab/practice','실습실 열기')}</div>`,tag('시험 후 위임 가능','green'))}
 ${extra.map(it=>panel('시험 발급자 · 정산 '+it.version+'판',`<p>합성 부품으로만 구성한 시험용 명세입니다. 승인한 범위는 유효기한까지만 유지돼요.</p>
 <div class="actions">${button('adopt:'+it.ref,'초안 만들기','primary',!it.available)}${button('inspect:'+it.ref,'세부 정보')}</div>`,tag(it.available?'발급 검증':'신규 위임 보류'))).join('')}</div><div>
 ${panel('009 · 정산 대조 후보',`<p>버전과 배포 지문이 없는 미출시 후보입니다. 합성 예시를 비교하고 비활성 초안까지 저장할 수 있어요.</p><p class="hint">제공자 사용 조건 미확인 · 권한 부여와 예약 불가</p><div class="actions">
 ${button('adopt:'+candidate,'초안 저장')}${button('tryPreview:'+candidate,'합성 시험')}${button('inspect:'+candidate,'근거 보기','text')}</div>`,tag('실습만 가능','warn'))}</div></div>`
}
ext.pages.market=renderMarket
ext.actions.push(async(verb,ref)=>{
 if(!['inspect','withdrawView','adopt','tryPreview','marketRefresh','withdraw'].includes(verb))return false
 if(verb==='inspect'){
  const item=await read('market.evidence',{ref})
  present('검증 기록',`<h3>${esc(item.item_id)}</h3><dl class="facts">
   <dt>판본</dt><dd>${esc(item.version||'미측정')}</dd><dt>검증 등급</dt><dd>미부여</dd>
   <dt>환경</dt><dd>합성 자료</dd><dt>외부 설치</dt><dd>사용 안 함</dd>
   <dt>위임 비용 한도</dt><dd>${item.price_krw===0?'0원':'미확인'}</dd>
   <dt>승인 기한</dt><dd>${kst(item.valid_until)}</dd><dt>회수 확인 기한</dt><dd>${kst(item.revocation_due)}</dd></dl>
   <p class="hint">실행물 지문 ${esc(item.artifact_digest||'미측정')}</p>
   <p>금지 작업 · 지급, 원본 편집, 외부 발송</p>`)
  return true
 }
 if(verb==='withdrawView'){
  present('시험 부품 회수',`<p>의존하는 합성 업무의 진행 중 결과도 폐기됩니다.</p>${button('withdraw:'+ref,'이 시험 부품 회수','primary')}`)
  return true
 }
 const revision=extras.market.revision
 if(verb==='adopt'||verb==='tryPreview'){
  const draft=await mutate('market.adopt',{ref},revision)
  if(verb==='tryPreview'){
   const sample=await mutate('simulate',{id:draft.id},draft.revision)
   await refresh()
   present('009 · 내장 원장 6개 비교',sample.cases.map(c=>`<div class="row datum"><b>${esc(c.scenario)}</b>${tag(nameOf(c.status))}<strong>${won(c.difference)}</strong></div>`).join('')+'<p>비활성 초안으로 유지됩니다. 위임과 예약은 생성하지 않았어요.</p>')
   return true
  }
  location.hash='#/people'
 }else if(verb==='marketRefresh'){
  await mutate('market.refresh',{scenario:ref},revision)
 }else if(verb==='withdraw'){
  await mutate('market.withdraw',{ref},revision)
  dismiss()
 }else return false
 await refresh('합성 목록과 위임을 다시 확인했습니다.')
 return true
})
