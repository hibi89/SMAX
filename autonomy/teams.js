
Object.assign(names,{BUDGET_REVIEW:'예산 검토',ROLE_BLOCKED:'담당자 확인',REJECT_STALE_DECISION:'옛 결정 거부',
 ESCALATED:'소유자 인계',REVIEWED:'근거 확인 완료',BUDGET_CONFLICT:'합산 초과',REVIEWABLE:'합계 검토 가능'})
const teamCases={OVER:'주말 품절 대비',COVERED:'수요 충족',UNKNOWN:'입고 미상',PAUSED:'루키 정지',
 NEW_RECEIPT:'입고 6개로 정정',STALE:'지난 결정 재사용 시험',ONE_MORE:'입고 1개 추가',PRICE:'단가 1천 원 인상',AUDITOR_LEFT:'모아 이탈'}
const nodeLabels={stock:'판매 가능 재고',price:'단가 근거',draft:'발주 수량 초안',audit:'독립 금액 검산',brief:'소유자 검토본',
 unapplied_change:'미반영된 변경',owner_review:'추가 판단 요청'}
const teamRole={panda:'판다',luki:'루키',moa:'모아',desk:'검토함'}
const teamWarnings={REPLAN_LIMIT:'두 차례 재계획을 마쳐 다음 변경은 소유자 확인이 필요해요.',
 MISSING_STOCK_INPUT:'입고 자료가 없어 수량을 계산하지 않았어요.',DEADLINE:'검토 기한을 지났어요.',
 NO_SUBSTITUTE_AUTHORITY:'승인된 대체 담당자가 없어 다음 작업을 중단했어요.',
 CLOCK_REGRESSION:'시계가 뒤로 이동했어요. 현재 시각을 확인해 주세요.',
 POLICY_CHANGED:'도구나 정책이 변경되어 이전 결정을 이어서 쓸 수 없어요.',
 CHECKPOINT_DAMAGED:'저장한 검토 근거가 일치하지 않습니다. 원본을 격리해 주세요.',
 CROSSCHECK_FAILED:'금액 검산에 실패해 결과를 격리했어요.'}
const amountKRW=v=>v==null?'미확인':v.toLocaleString('ko-KR')+'원'
const pieces=v=>v==null?'미확인':v.toLocaleString('ko-KR')+'개'
async function teamFetch(id,revision){
 teamResult=await read('team.read',{id,...(revision?{revision}:{})})
}
async function loadTeam(){
 const list=await read('team.list')
 extras.teams=list
 if(!list.items.length){teamResult=null;return}
 const now=list.items.find(g=>g.id===teamResult?.id)||list.items[0]
 await teamFetch(now.id)
}
ext.load.push(async()=>{if(location.hash==='#/lab/teams')await loadTeam()})
function teamAmount(doc){
 const r=doc.result
 const src=doc.plan?.source
 const note=doc.handoff
 if(note||doc.reason){
  const code=note?.code||doc.reason
  return panel('확인이 필요합니다',`<p>${esc(teamWarnings[code]||code)}</p><p>마지막 검증 ${kst(note?.last_good||doc.last_good,true)}</p>
  ${note?`<p>남은 일 · ${esc(note.remaining.map(k=>nodeLabels[k]||k).join(' / '))}</p>`:button('teamResume','인계 기록 남기기')}`,tag('확정 중단','warn'))
 }
 if(!r)return panel('검증 중단 지점',`<p>${doc.steps.length}단계까지 저장됐어요. 이미 확인한 근거는 다시 만들지 않습니다.</p>${button('teamResume','저장 지점부터 재개','primary')}`)
 const lead=r.state==='REJECT_STALE_DECISION'?'자료가 바뀌어 이전 판단을 거절했어요. 현재 금액만 표시합니다.':
 r.state==='BUDGET_REVIEW'?`예산보다 ${amountKRW(r.over_krw)} 더 필요합니다.`:r.state==='DRAFT_REVIEW'?'예산 이내입니다. 실제 입고와 발주는 별도 확인해 주세요.':
 r.state==='NO_DRAFT'?'재고가 충분해 발주안을 만들지 않았어요.':teamWarnings[r.reason]||r.reason
 const decision=['DRAFT_REVIEW','BUDGET_REVIEW'].includes(r.state)
 const alt=r.over_krw>0?`<div class="tradeOption"><b>예산 내 대안</b><p>${pieces(r.alternative)} · ${amountKRW(r.alternative_krw)} · ${pieces(r.uncovered)} 부족</p></div>`:''
 const actions=decision&&!doc.read_only&&!doc.acknowledged?button('teamReview','근거 확인 표시','primary'):''
 return panel(`${doc.revision}판 · ${esc(nameOf(r.state))}`,`<p>${esc(lead)}</p>
 <div class="teamValue"><div><small>부족 수량</small><b>${pieces(r.shortage)}</b></div><div><small>발주 검토액</small><b>${amountKRW(r.draft_krw)}</b></div></div>
 ${alt}<dl class="facts"><dt>사용 가능 / 수요</dt><dd>${pieces(r.available)} / ${pieces(src.demand)}</dd>
 <dt>단가 / 한도</dt><dd>${amountKRW(src.unit_price_krw)} / ${amountKRW(src.budget_krw)}</dd>
 <dt>외부 발주 · 지급</dt><dd>0건</dd></dl>
 <details class="tradeProof"><summary>수량 근거 · ${esc(src.sku)}</summary>
 <p>현재 ${pieces(src.on_hand)} − 예약 ${pieces(src.reserved)} + 확정 입고 ${pieces(src.confirmed_inbound)}</p>
 <small>입력 ${esc(r.source_digest.slice(0,12))} · 검토본 ${esc(doc.digest.slice(0,12))}</small></details>
 ${actions}${doc.acknowledged?tag('근거 확인 완료','green'):''}`,tag(doc.read_only?'과거 기록':r.verified?'검산 완료':'조치 대기',r.verified?'green':'warn'))
}
function teamDetail(doc){
 if(!doc)return panel('첫 실험을 시작하세요','<p>주말 품절 대비를 고르면 같은 자료를 판다와 루키, 모아가 나눠 확인합니다. 입고가 바뀌면 기존 판단이 어떻게 무효화되는지 따라갈 수 있어요.</p>')
 const timeline=(doc.timeline||[]).map(t=>linkRow(`teamHistory:${doc.id}:${t.revision}`,`${t.revision}판 · ${teamCases[t.scenario]}`,kst(t.created,true),tag(t.invalidated?'확인 무효':t.revision===doc.current_revision?'현재':'이전',t.invalidated?'warn':'')))
 const src=doc.plan?.source
 const nodes=(doc.steps||[]).map(s=>`<div class="datum"><div class="row"><b>${esc(teamRole[s.role])} · ${esc(nodeLabels[s.node])}</b>${tag(s.reused?'근거 재사용':'검증 완료',s.reused?'':'green')}</div>
 <small>입력 ${esc(s.input_digest.slice(0,10))} → 결과 ${esc(s.output_digest.slice(0,10))}</small></div>`)
 const blocked=doc.result?.missing_role
 const moves=src?doc.changes.filter(k=>!(k==='STALE'||k==='NEW_RECEIPT')||src.confirmed_inbound!==6)
 .filter(k=>k!=='PAUSED'||!src.unavailable.includes('luki')).filter(k=>k!=='AUDITOR_LEFT'||!src.unavailable.includes('moa'))
 .filter(k=>src.confirmed_inbound!=null||!['ONE_MORE','UNKNOWN'].includes(k)):[]
 const editor=!doc.read_only&&doc.result?panel('조건 변경',`<p>${doc.remaining_replans?`재계획 ${doc.remaining_replans}회 남음`:'다음 변경은 재계산 없이 한 번만 인계합니다.'} · 기한 ${kst(doc.deadline,true)}</p>
 <div class="actions">${moves.map(k=>button('teamChange:'+k,teamCases[k],k==='NEW_RECEIPT'?'primary':'')).join('')}</div>`):''
 return teamAmount(doc)+editor+
 (doc.steps?panel('실행 근거',nodes.join('')+(blocked?`<p>${esc(teamRole[blocked])} · 대체 권한 없음</p>`:''),tag(`실행 ${doc.steps.filter(s=>!s.reused).length} · 재사용 ${doc.steps.filter(s=>s.reused).length}`)):'')+
 (timeline.length?panel('변경 이력',timeline.join('')):'')
}
function teamPage(){
 const list=extras.teams
 if(!list)return labHeading()+'<p>연구 자료 확인 중</p>'
 const rows=list.items.map(g=>linkRow('teamHistory:'+g.id,`#${g.id} · ${teamCases[g.label]}`,`${g.revision}판 · ${kst(g.last_good)}`,tag(nameOf(g.status))))
 return labHeading()+`<div class="labHero"><div><div class="eyebrow">주말 재고 · 분리된 실험실</div>
 <h2>10만 원으로 품절을 막을 수 있을까요?</h2>
 <p>가상 마감 전 1시간을 재생합니다. 주문과 구매 권한은 없어요.</p></div>${button('teamStart:OVER','주말 품절 대비','primary')}</div>
 <div class="cols"><div id="teamDetail">${teamDetail(teamResult)}</div><div>
 ${panel('다른 조건으로 시작',`<div class="actions">${list.starts.slice(1).map(k=>button('teamStart:'+k,teamCases[k])).join('')}</div>`)}
 ${panel('두 발주안 합산',`<p>각 초안이 한도 안에 있어도 합계가 넘으면 두 안 모두 보류합니다.</p>
 <div class="actions">${button('teamPool:CONFLICT','합산 초과 시험')}${button('teamPool:FIT','예산 내 시험')}</div>`+list.pools.map(r=>`<div class="row datum"><b>${amountKRW(r.total)} / ${amountKRW(r.budget)}</b>${tag(nameOf(r.status),r.status==='BUDGET_CONFLICT'?'warn':'green')}</div>`).join(''))}
 ${panel('최근 목표',stack(rows,'완료한 실험이 없어요.'),tag('최근 20개'))}
 </div></div>`
}
ext.pages['lab/teams']=teamPage
ext.actions.push(async(verb,param,other)=>{
 if(!['teamStart','teamChange','teamHistory','teamResume','teamReview','teamPool'].includes(verb))return false
 const d=teamResult
 if(verb==='teamHistory'){
  await teamFetch(Number(param),Number(other))
  render()
  $('teamDetail')?.scrollIntoView({block:'start'})
  return true
 }
 let receipt
 if(verb==='teamStart')receipt=await mutate('team.plan',{scenario:param},0)
 if(verb==='teamChange')receipt=await mutate('team.replay',{id:d.id,scenario:param},d.revision)
 if(verb==='teamResume')receipt=await mutate('team.resume',{id:d.id},d.revision)
 if(verb==='teamReview')receipt=await mutate('team.review',{id:d.id,digest:d.digest},d.revision)
 if(verb==='teamPool')receipt=await mutate('team.pool',{scenario:param},0)
 if(receipt.id)teamResult={id:receipt.id}
 await refresh(`${nameOf(receipt.state)} · 실제 주문과 외부 지급은 없어요.`)
 return true
})
