
const tradeNames={shop:'쇼핑몰',store:'예약 매장',office:'사무팀'}
const tradeReasons={
 SUPPLY_UNCONFIRMED:'주문 전 재고와 단가를 확인하세요. 실제 확보 수량은 아직 미정입니다.',
 SUFFICIENT:'신규 수요를 충족해 추가 발주 초안이 없어요.',
 PRICE_CHANGED:'견적과 단가가 달라 수량만 확인했어요.',
 BUDGET_REVIEW:'예산을 초과했어요. 대안으로 남는 부족 수량도 확인하세요.',
 STOCK_UNKNOWN:'실사표가 도착하기 전에는 부족 수량을 정할 수 없어요.',
 PROOF_MISSING:'상품 설명과 일치하는 승인 근거가 없어 홍보 문구를 보류했어요.',
 APPROVED_FACT:'검증한 사실만 담은 홍보 초안입니다. 게시되지 않았어요.',
 OVERLAP:'한 담당자의 예약 시간이 겹칩니다. 원본 일정을 확인해 주세요.',
 NO_OVERLAP:'같은 담당자의 예약이 겹치지 않습니다.',
 TIME_OR_PERSON_UNKNOWN:'시간대 또는 담당자가 없어 예약 검토를 멈췄어요.',
 INVALID_PERIOD:'예약 종료 시각이 시작보다 늦어야 해요.',
 PERIOD_OR_BRANCH:'마감 일자 또는 지점이 다릅니다. 전체 합계를 내지 않았어요.',
 MISSING_BRANCH:'지점 마감표가 오지 않았어요. 수신한 지점만 따로 표시합니다.',
 RESPONSES_CHECKED:'거래처와 견적을 대조해 미회신 목록을 만들었어요.',
 BUYER_CONFLICT:'견적서와 회신의 거래처가 다릅니다. 연락은 보류했어요.',
 NEXT_14_DAYS:'기한이 지났거나 14일 안에 만료될 문서를 확인하세요.',
 EXPIRY_UNKNOWN:'만료일을 모르는 문서가 있어 갱신 판단을 보류했어요.',
 FIELD_DEFECT:'누락되거나 충돌한 필수 항목이 있어요. 원본 위치를 확인하세요.',
 COMPLETE:'필수 근거를 모두 확인했어요.',INVALID_EVIDENCE:'입력 자료를 다시 확인하세요.'
}
const tradeFields={available:'판매 가능',shortage:'부족 수량',requested:'발주 검토 수량',
 draft_krw:'검토 금액',alternative:'예산 내 최대 수량',alternative_krw:'대안 금액',
 uncovered:'대안 적용 후 부족',draft:'홍보 초안',proof:'승인 원문',within_budget:'예산 이내',
 total_krw:'전체 지점 합계',partial_by_branch:'수신한 지점',missing:'미수신 지점',row:'문제 행',quote:'견적',
 conflicts:'충돌한 예약',defects:'항목 위치',unanswered:'미회신 견적',unknown:'만료일 미상',upcoming:'기한 도래 문서'}
function tradeValue(k,v){
 if(v==null)return '미확인'
 if(k.endsWith('_krw'))return v.toLocaleString('ko-KR')+'원'
 if(k==='partial_by_branch')return Object.entries(v).map(([b,n])=>b+' · '+won(n)).join(', ')||'없음'
 if(typeof v==='number')return v.toLocaleString()+'개'
 if(typeof v==='boolean')return v?'예':'아니요'
 if(Array.isArray(v))return v.map(r=>Array.isArray(r)?r.join(' ↔ '):typeof r==='string'?r:
   k==='upcoming'?`${r.id} · ${r.days}일`:`${r.row} · ${r.field}`).join(', ')||'없음'
 return String(v)
}
Object.assign(names,{DRAFT_REVIEW:'초안 검토',CHECKED:'대조 완료',NO_DRAFT:'초안 없음'})
const industryTabs=()=>sectionTabs([['work','정산 업무'],['work/industry','업종별 확인']])
ext.load.push(async()=>{extras.industry=await read('industry.list')})
ext.pages['work/industry']=()=>{
 const demo=extras.industry
 const roles=Object.keys(tradeNames).map(group=>panel(tradeNames[group],stack(demo.items.filter(t=>t.group===group).map(t=>
 linkRow('checkTrade:'+t.key,t.title,`${t.role} · 합성 예제`,tag('확인'))),'자료 없음'))).join('')
 const last=demo.history.map(r=>linkRow('readTrade:'+r.id,`${r.role} · ${demo.items.find(i=>i.key===r.scenario)?.title||r.scenario}`,kst(r.at_utc,true),tag(nameOf(r.state),['HOLD','WAITING_SOURCE'].includes(r.state)?'warn':'green')))
 return heading('업종별 확인','일곱 담당자가 합성 자료로 검토본을 만듭니다. 발주·게시·연락과 원본 변경을 하지 않습니다.',tag('실험실 전용'))+
 industryTabs()+`<div class="tradeGrid">${roles}</div><div class="cols"><div>${panel('확인한 근거',stack(last,'업무 한 개를 골라 보세요.'),tag(last.length+'건'))}</div><div>
 ${panel('검토 범위','<p>합성 원문의 판본과 지문을 검토본에 보존합니다. 자료가 그대로면 기존 검토본을 다시 열어요.</p><p>실험실의 확인 횟수는 회사의 정산 건수에 포함하지 않습니다.</p>')}</div></div>`
}
ext.actions.push(async(verb,param)=>{
 if(!['checkTrade','readTrade'].includes(verb))return false
 let key=Number(param)
 if(verb==='checkTrade'){
  const r=await mutate('industry.check',{scenario:param})
  key=r.id
  await refresh(r.reused?'같은 합성 입력으로 확인한 검토본이 있어요.':'합성 검토본을 만들었어요.')
 }
 const doc=await read('industry.read',{id:key})
 const label=extras.industry.items.find(r=>r.key===doc.scenario)
 const fields=Object.keys(tradeFields).filter(k=>Object.hasOwn(doc.result,k))
 const details=fields.map(k=>`<dt>${esc(tradeFields[k]||k)}</dt><dd>${esc(tradeValue(k,doc.result[k]))}</dd>`).join('')
 present(`${doc.role} · ${label?.title||doc.scenario}`,`${tag(nameOf(doc.state),['HOLD','WAITING_SOURCE'].includes(doc.state)?'warn':'green')}
 <p>${esc(tradeReasons[doc.reason]||doc.reason)}</p><dl class="facts">${details}</dl>
 <details class="tradeProof"><summary>합성 원본 ${esc(doc.source.id)} · ${esc(doc.version)}</summary><pre>${esc(JSON.stringify(doc.source,null,2))}</pre></details>
 <small>검토본 ${doc.id} · ${esc(doc.digest.slice(0,12))} · 외부 실행 ${doc.external_actions}건</small>`)
 return true
})
