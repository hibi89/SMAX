
ext.load.push(async()=>{
 const [brief,week,history]=await Promise.all([read('briefing'),read('weekly'),read('close.list')])
 if(brief.snapshot_id!==office.snapshot_id||week.snapshot_id!==office.snapshot_id)throw Error('집계 중 업무가 바뀌었어요. 새로고침해 주세요.')
 extras.brief=brief;extras.week=week;extras.closes=history.items
})
function changes(){
 const b=extras.brief
 if(!b)return ''
 const gaps=b.prior_gaps.length?`<p class="alert">이전 마감에 미수신 자료가 ${b.prior_gaps.length}건 있어요.</p>`:''
 return panel('지난 마감 이후',gaps+stack(b.changes.slice(0,5).map(r=>linkRow('case:'+r.cid,`사건 ${r.cid} · ${nameOf(r.phase)}`,`${kst(r.stamp)} · ${nameOf(r.reason)}`,esc(won(r.amount)))),'새로운 사건 변동이 없어요.'),tag(`이월 ${b.carried.length}건`))
}
function branchStatus(b){
 return ({MISSING:'자료 미수신 · 합계 미확인',EMPTY:'유효한 빈 원장 · 0원',RECEIVED:`원장 수신 · ${won(b.total_krw)}`,UNCONFIGURED:'연결 전'})[b.status]
}
function reports(){
 const b=extras.brief,w=extras.week
 const known=w.net_minutes
 return heading('경영 보고서',`한국 시간 ${b.day} · 기준 ${b.snapshot_id.slice(0,10)} · ${kst(b.as_of_utc,true)}`,button('closeView',b.revision?'오늘 마감 정정':'오늘 마감하기','primary'))+
 countStrip()+`<div class="cols"><div>
 ${panel('마감 기록',stack(extras.closes.map(c=>linkRow('closing:'+c.id,`${c.day} · ${c.revision}판`,kst(c.at_utc,true),tag(c.prior_close?'정정':'최초'))),'아직 작성된 마감표가 없어요.'))}
 ${changes()}</div><div>${panel('주간 성과',`<p>${esc(w.start)} ~ ${esc(w.end)}</p>
 <dl class="facts"><dt>마감한 날</dt><dd>${w.closed_days} / 7일</dd><dt>부분 마감</dt><dd>${w.partial_days.length}일</dd>
 <dt>중복 제외 사건</dt><dd>${w.unique_cases}건</dd><dt>시간 기록</dt><dd>${w.timed_days} / 7일</dd>
 <dt>순절감 시간</dt><dd>${known==null?'미측정':known+'분'}</dd>
 <dt>이용료 / 자원 비용</dt><dd>0원 / 미측정</dd></dl>
 <p class="hint">수작업에서 준비·검토·수습 시간을 뺍니다. 의심 금액은 확정 이익에 포함하지 않습니다.</p>`)}
 ${panel('지점 원장 실험',`<p>${esc(branchStatus(b.branch))}</p><div class="actions">${button('source:missing','미도착')}${button('source:empty','정상 0건')}${button('source:normal','자료 도착')}</div>`)}
 </div></div>`
}
ext.pages.reports=reports
function closePreview(){
 const b=extras.brief
 const labels={manual:'기존 수작업',prepare:'준비',review:'검토',repair:'수습'}
 present('오늘 마감 확인',`<p>추적 중 ${b.counts.tracking}건과 아직 확인하지 않은 ${b.counts.pending}건을 이월합니다.</p>
 <p class="scopeLine">지점 원장 · ${esc(branchStatus(b.branch))}</p>
 <p>실제 소요 시간을 분으로 입력하거나, 기록이 없으면 모두 비워 두세요.</p>
 <div class="minuteInputs">${Object.entries(labels).map(([k,label])=>`<label>${label}<input type="number" min="0" max="1440" id="time-${k}" placeholder="미측정"></label>`).join('')}</div>
 ${button('makeClose','이 기준으로 마감','primary')}`)
}
function closingView(doc){
 present(`${doc.day} 마감 · ${doc.revision}판`,`${tag(doc.partial?'일부 누락':'마감 기록',doc.partial?'warn':'green')}
 <p>${kst(doc.at_utc,true)} · 기준 ${esc(doc.snapshot_id.slice(0,10))}</p>
 <dl class="facts"><dt>해소 / 전체 사건</dt><dd>${doc.counts.closed} / ${doc.counts.total}건</dd>
 <dt>다음 날 이월</dt><dd>${doc.carry_ids.length}건</dd><dt>누락 자료</dt><dd>${doc.gaps.length}건</dd>
 <dt>순절감 시간</dt><dd>${doc.minutes?doc.minutes.net+'분':'미측정'}</dd><dt>이용료 / 자원 비용</dt><dd>0원 / 미측정</dd></dl>
 <p class="scopeLine">${esc(branchStatus(doc.branch))}</p>
 ${doc.cases.map(c=>`<div class="row datum"><b>사건 ${c.id} · ${c.revision}판</b><span>${esc(nameOf(c.phase))} · ${won(c.amount)}</span></div>`).join('')}
 <div class="actions">${doc.prior_close?button('closing:'+doc.prior_close,'이전 마감표'):''}${office.role==='owner'?button('downloadClose:'+doc.id,'검증된 마감표 저장'):''}</div>`)
}
ext.actions.push(async(verb,param)=>{
 const b=extras.brief
 if(verb==='source'){
  await mutate('source.sample',{scenario:param},b.branch.revision)
  await refresh('합성 지점 자료를 다시 확인했어요.')
 }else if(verb==='closeView')closePreview()
 else if(verb==='makeClose'){
  const minutes={}
  for(const key of ['manual','prepare','review','repair']){
   const field=$('time-'+key)
   if(!field.checkValidity()){field.reportValidity();return true}
   if(field.value!=='')minutes[key]=field.valueAsNumber
  }
  const receipt=await mutate('close',{day:b.day,snapshot_id:b.snapshot_id,minutes:Object.keys(minutes).length?minutes:null},b.revision)
  await refresh('마감 기록을 저장했습니다.')
  closingView(await read('close.read',{id:receipt.id}))
 }else if(verb==='closing'||verb==='downloadClose'){
  const doc=await read('close.read',{id:Number(param)})
  if(verb==='closing')closingView(doc)
  else downloadReport(doc,'close-'+doc.id)
 }else return false
 return true
})
