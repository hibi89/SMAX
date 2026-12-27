
const sectionTabs=links=>`<div class="rail">${links.map(([route,label])=>`<a class="${pageKey===route?'on':''}" href="#/${route}" ${pageKey===route?'aria-current="page"':''}>${label}</a>`).join('')}</div>`
const labHeading=()=>heading('성장 연구소','운영 기록과 분리된 합성 자료로 가설을 확인합니다.')+
  sectionTabs([['lab/practice','실습실'],['lab/improve','보라의 업무 개선'],['lab/teams','팀 모의실험']])
Object.assign(names,{PROPOSED:'제안',EVALUATED:'분리 평가 통과',REJECTED:'기각',ROLLED_BACK:'이전 정책 복귀',HOLD:'검토 보류'})
ext.load.push(async()=>{
 const [bora,fixture]=await Promise.all([read('proposal.list'),read('inquiry.summary')])
 extras.bora=bora
 extras.fixture=fixture
})
function boraQueue(rows){
 return stack(rows.map(r=>linkRow('proposal:'+r.id,`보라 · 일반 문의 ${r.window/60}분 이내 묶기`,`제안 #${r.id} · ${r.revision}판`,tag(nameOf(r.state),r.state==='EVALUATED'?'green':''))),'등록된 개선안이 없어요.')
}
function improvement(){
 const report=extras.bora, fixture=extras.fixture
 if(!report)return ''
 const active=report.policy
 const mayPropose=active.valid&&active.seconds!==600&&!report.items.some(r=>['PROPOSED','EVALUATED'].includes(r.state))
 return labHeading()+`<div class="labHero">
 <div><div class="eyebrow">${icon('pulse')} 보라 · 고객 문의 연구</div>
 <h2>같은 주문을 다시 물어봤다면?</h2>
 <p>반복 문의를 기존 사건에 연결해 봅니다. 환불, 취소, 불만과 고객 정보가 불분명한 건은 사람이 확인해요.</p></div>
 ${button('discover','관찰 기록에서 후보 찾기','primary',!mayPropose)}</div>
 <div class="tiles">
 ${stat('적용 중인 규칙',active.valid?(active.seconds?`${active.seconds/60}분`:'건별 확인'):'중지',active.valid?`정책 ${active.version}판`:'복구점 확인 필요')}
 ${stat('공개 예시 연결',`${fixture.linked} / ${fixture.added}`,'10분 규칙으로 재생','teal')}
 ${stat('원문 보존',`${fixture.preserved}건`,'기준 사건 1건 포함')}
 ${stat('다시 열린 문의',`${report.reopened}건`,'복귀한 정책에서 재검토','orange')}</div>
 <div class="cols"><div>${panel('개선안과 적용 이력',boraQueue(report.items))}</div>
 <div>${panel('검사 기준',`<p>다른 고객의 문의가 합쳐지거나 위험한 문의 하나라도 빠지면 기각합니다. 별도 자료에서 단순 규칙과 현행 정책 모두보다 검토 건수가 적어야 해요.</p>
 <div class="scopeLine">공개 예시에서 직접 확인할 항목<br>${fixture.manual.map(esc).join(' · ')}</div><small>이전 결정을 변경하지 않습니다. 자동 발송은 0건입니다.</small>`)}</div></div>`
}
ext.pages['lab/improve']=improvement
function metricRows(evaluation){
 const scores=evaluation.metrics
 return `<div class="compare">${[['simple','단순 규칙'],['current','현행'],['candidate','제안']].map(([key,label])=>{
 const m=scores[key]
 return `<div><div class="row"><b>${label}</b><span>사람 검토 ${m.manual} / ${m.n}건</span></div>
 <div class="meter"><i style="width:${100*m.manual/m.n}%"></i></div>
 <small>오연결 ${m.false_links}건 · 위험 누락 ${m.risk_misses}/${m.risk_n}건 · ${m.wall_ms.toFixed(2)}ms</small></div>`
 }).join('')}</div><p class="hint">합성 입력 ${evaluation.groups}개 묶음을 따로 평가했어요. 이용료 0원, 장비 비용은 미측정입니다.</p>`
}
async function proposalDialog(id){
 const row=await read('proposal.detail',{id}), data=row.proposal
 let controls=''
 if(row.state==='PROPOSED')controls=button('evaluate:'+id,'분리 자료로 비교','primary')+button('veto:'+id,'기각')
 if(row.state==='EVALUATED')controls=button('adoptRule:'+id,'합성 범위에 승인','primary')+button('veto:'+id,'기각')
 if(row.state==='ACTIVE')controls=button('monitor:'+id,'다음 회차 검사','primary')+button('drill:'+id,'위험 누락 1건 주입')+button('rollback:'+id,'이전 정책 복구')
 present('보라의 제안 #'+id,`<div class="row">${tag(nameOf(row.state))}<small>${row.revision}판 · 기준 정책 ${row.base_version}판</small></div>
 <h3>일반 문의를 ${row.window/60}분까지 연결</h3>
 <p>과거 합성 업무 ${data.groups}묶음 중 후속 ${data.observed}건에서 ${data.repeat_count}건의 반복 질문을 찾았어요.</p>
 ${row.evaluation?metricRows(row.evaluation):'<p class="alert">별도 시험을 마치면 승인 여부를 결정할 수 있어요.</p>'}
 ${row.checks.map(c=>`<div class="datum">${c.drill?'결함 주입':'후속 시험'} · 위험 누락 ${c.metrics.risk_misses}건 / ${c.metrics.risk_n}건</div>`).join('')}
 ${row.state==='ACTIVE'?'<p class="alert">결함을 주입하면 이 합성 정책을 중단하고 영향을 받은 문의를 다시 엽니다.</p>':''}
 ${row.state==='ROLLED_BACK'?'<p class="alert">직전 정책으로 복귀했습니다. 연결됐던 문의는 다시 검토합니다.</p>':''}
 <div class="actions">${controls}</div><h3>정책 기록</h3>
 ${row.events.map(e=>`<div class="datum">${esc(nameOf(e.resulting_state))}<small>${esc(e.reason)} · ${kst(e.at_utc,true)}</small></div>`).join('')}`)
}
ext.actions.push(async(verb,param)=>{
 if(verb==='proposal'){await proposalDialog(Number(param));return true}
 let id=Number(param)
 if(verb==='discover'){
  const proposed=await mutate('proposal.create',{},extras.bora.policy.revision)
  id=proposed.id
 }else{
  const command={evaluate:'evaluate',veto:'reject',adoptRule:'approve',monitor:'monitor',drill:'monitor',rollback:'rollback'}[verb]
  if(!command)return false
  const row=extras.bora.items.find(x=>x.id===id)
  const payload={id}
  if(verb==='adoptRule')payload.evaluation_digest=row.evaluation_digest
  if(verb==='drill')payload.scenario='risk_drill'
  await mutate('proposal.'+command,payload,row.revision)
 }
 await refresh()
 await proposalDialog(id)
 return true
})
