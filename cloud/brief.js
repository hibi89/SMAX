let exampleView=false
const kstLabel=ms=>new Date(ms+32400000).toISOString().slice(5,16).replace('-','/').replace('T',' ')
function sunrise(){
 return `<svg viewBox="0 0 640 240" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
 <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#5166b7"/><stop offset=".64" stop-color="#f9a789"/><stop offset="1" stop-color="#ffdf9b"/></linearGradient>
 <linearGradient id="fade"><stop stop-color="#152956"/><stop offset="1" stop-color="#152956" stop-opacity="0"/></linearGradient></defs>
 <path fill="url(#sky)" d="M0 0H640V240H0Z"/>
 <circle cx="422" cy="157" r="118" fill="none" stroke="#ffe2af" opacity=".32"/>
 <circle cx="422" cy="157" r="86" fill="#ffe5ac" opacity=".14"/>
 <circle cx="422" cy="157" r="62" fill="#fff1bb"/>
 <path fill="#b27c90" d="M0 146L163 97 219 124 260 118 399 166 506 142 547 153 640 106V240H0Z"/>
 <path fill="#75648a" d="M0 163L96 148 194 169 228 144 402 189 507 158 584 161 640 141V240H0Z"/>
 <g fill="#354878"><path d="M3 212V126H65V99H96V196H185V160H215V121H249V198H309V179H328V155H353V210H470V173H492V154H527V125H549V163H610V104H640V240H0Z"/>
 <path stroke="#354878" stroke-width="3" d="M539 130V89M232 122V81M333 155V131"/></g>
 <path fill="#182e59" d="M0 219L96 163 213 207H285V193L353 169 420 193V240H0ZM461 240V203L510 179 563 200V159H612V191H640V240Z"/>
 <path stroke="#f8c585" stroke-width="5" stroke-dasharray="9 6" d="M311 205H394M486 212H542M573 173H605M573 183H593M226 136H240M501 162H519"/>
 <path d="M294 75q8-3 13 3 4-8 12-8M325 59q6-2 10 2 4-6 10-6" stroke="#233a69" fill="none" stroke-width="2"/>
 <path fill="url(#fade)" d="M0 0H340V240H0Z"/></svg>`
}
function briefing(){
 const b=summarize(office,exampleView),count=b.entries.length
 const tag=exampleView?'합성 예제':office.state==='PAUSED'?'일시 정지':b.late?'예약 지연':b.silent?'실행 신호 확인 필요':b.next?'예약 실행 중':'예정된 예약 없음'
 const when=b.now<b.end?'현재까지':'09:00까지'
 const stock=b.missing?'기록 일부 없음':!office.panda&&!b.paired?'협업 전':b.stock+'건'
 const label=exampleView?'합성 기록만 표시 중':'대표 전용'
 return `<section class="brief dawn" aria-label="대표 경영 브리핑">
 <div class="bhead"><div><small>SMAX²　 /　 ${label}</small><h1>경영 브리핑</h1></div>
 <div class="bswitch"><button data-local="liveBrief" aria-pressed="${!exampleView}">실제 업무</button><button data-local="demoBrief" aria-pressed="${exampleView}">합성 예제</button></div></div>
 <div class="bsky">${sunrise()}<div class="bintro"><span>${kstLabel(b.start)} – ${when} · 한국 시간</span>
 <h2>${count?'대표님이 확인할 일 <em>'+count+'건</em>':'남은 결정이 없어요'}</h2>
 <div>야간 예약 완료 <b>${b.runs.length}건</b>　·　지금 발주 검토 <b>${b.drafts}건</b></div></div></div>
 <div class="bstatus"><span><i class="${b.silent||b.late||office.state==='PAUSED'?'caution':''}"></i>${tag}${b.next?'　·　다음 '+clockText(b.next):''}</span>
 <span>${kstLabel(b.now).slice(-5)} 기준　${action('state','새로고침','text')}</span></div>
 ${auditPanel()}<div class="bcols"><div class="bpanel">
 <div class="btitle"><h2>지금 결정할 일</h2><strong>${count}</strong></div>
 ${count?b.entries.map(briefEntry).join(''):'<p>현재 확인을 기다리는 항목이 없어요.</p>'}
 <div class="bnote">기간과 관계없이 열린 건만 표시해요. 내부 승인은 주문이나 결제를 실행하지 않아요.</div></div>
 <div class="bpanel"><div class="btitle"><h2>야간 처리 내역</h2><small>예약 기준</small></div>
 <div class="bperson"><i>모</i><div><b>모아 · 정산</b><span>증빙 해소 ${b.closed}건 · 재개 ${b.reopened}건</span></div><strong>${b.lines}행</strong></div>
 <div class="bperson bp"><i>판</i><div><b>판다 · 품목 검토</b><span>${b.missing?'이전 검토본에서 확인':'공동 검토 '+b.paired+'건 · 보류 '+b.held+'건'}</span></div><strong>${stock}</strong></div>
 ${b.runs.length?'<details class="bruns"><summary>처리한 원장 '+b.runs.length+'건 보기</summary>'+b.runs.map(r=>'<div>'+clockText(r.stamp)+' · '+modeName[r.mode]+action('read:'+r.id,'검토본','text')+'</div>').join('')+'</details>':'<p>이 시간대에 완료된 예약이 없어요.</p>'}
 <div class="bnote">같은 원장을 함께 검토해도 예약은 1건이에요. 품목 검토는 회차별로 세고 수동 업무는 제외해요. 현재 증빙 추적 ${b.tracking}건.</div>
 </div></div></section>`
}
function briefEntry(e){
 const {c,i}=e
 let title='',message='',actions='',who=''
 if(e.kind==='scope')return '<div class="bitem"><b>모아 업무 범위 승인</b>'+action('scope','범위 확인','primary')+'</div>'
 if(i){
  who='모아 · 자료 수신'
  title=i.reason
  message=clockText(i.due)+' · 자료함과 원본을 확인하세요.'
  actions=link('work','업무 현황')+action('ack:'+i.id,'확인 완료')
 }else if(e.kind==='case'){
  who='모아 · '+c.period+' · '+c.po+' / '+c.ref
  title=caseName(c)+'　'+money(c.amount)
  message=c.detail
  actions=caseActions(c)
 }else{
  const r=c.row
  who='판다 × 모아 · '+c.period+' · '+r.sku
  title=stockLabels[r.status]+(r.qty?'　'+r.qty+'개 · '+won(r.cost):'')
  message=r.issues.join(' · ')||(r.status==='EXCESS'?'재고 상한보다 '+r.excess+'개 많아요.':'부족 '+r.need+'개 · 예산 '+won(r.stock.budget)+' · 발주 시 '+(r.need-r.qty)+'개 부족')
  actions=action('briefRow:'+c.token,r.status==='REQUEST'?'발주안 검토':'수량 근거',r.status==='REQUEST'?'primary':'')
 }
 return '<article class="bitem"><small>'+esc(who)+'</small><b>'+esc(title)+'</b><p>'+esc(message)+'</p><div class="actions">'+actions+'</div></article>'
}
function briefRow(token){
 const c=office.stock.find(x=>x.token===Number(token))
 if(!c)return
 const r=c.row
 const buttons=office.state!=='ACTIVE'?'':r.status==='REQUEST'?action('approveDraft:'+token,r.qty+'개 내부 승인','primary')+action('rejectDraft:'+token,'반려'):r.status==='HOLD'?'':action('stockAck:'+token,'확인 완료')
 dialog('재고 검토 · '+c.period+(c.scope==='demo'?' · 합성 예제':''),inventoryRow(r)+'<p>내부 승인 후에도 실제 발주나 송금은 일어나지 않아요.</p><div class="actions">'+buttons+action('read:'+c.job,'원장 보기')+'</div>')
}
function auditPanel(){
 const labels={approve:'모아 위임',pandaOn:'판다 협업 동의',pandaOff:'판다 협업 종료',pause:'위임 중단',resume:'위임 재개',approveDraft:'발주안 내부 승인',rejectDraft:'발주안 반려',stockAck:'재고 확인',ack:'정산 확인',follow:'추적 위임',run:'수동 검토',tick:'예약 점검',schedule:'예약 동의',receive:'원장 수신',connect:'수신 연결',disconnect:'수신 해제',cancel:'예약 취소',stopdaily:'반복 종료',hire:'직원 추가',test:'합성 시험',request:'위임 요청',stage:'자료 등록',unstage:'등록 해제',retry:'다시 시도'}
 const events=(office.sovia||[]).filter(x=>x.mode?exampleView===['demo','sample'].includes(x.mode):true)
 const last=events[0]
 const title=x=>esc(labels[x.action]||'상태 변경')+(x.cost!=null?' · '+esc(x.sku)+' '+x.qty+'개 / '+won(x.cost):x.proof?' · 전표 '+x.proof+'건'+(x.inventory!=null?' / 재고 '+x.inventory+'종':''):'')
 return '<details class="sovia"><summary><b>S0V1A</b><span>'+(last?'기록 대조 완료　'+title(last):'이 화면에 표시할 검증 기록 없음')+'</span></summary><div><p>모아 · '+(office.state==='ACTIVE'?'정산·추적':'실행 중지')+'　판다 · '+(office.panda&&office.state==='ACTIVE'?'재고·발주안 작성':'실행 중지')+'　두 직원 모두 송금·실발주 권한 없음</p>'+
 events.map(x=>'<div class="srow"><small>'+esc(kstLabel(Date.parse(x.stamp)))+'　'+esc(x.actor)+'</small><strong>'+title(x)+'</strong>'+(x.job?action('read:'+x.job,'근거 보기','text'):'')+'</div>').join('')+
 '<small>최근 24개 변경 중 선택한 업무와 공통 설정을 보여줘요. 도입 이전 기록은 소급 검증하지 않아요.</small></div></details>'
}
