const modeName={sample:'합성 예제',file:'선택한 CSV',once:'예약 CSV',daily:'매일 정산',demo:'예약 예제'}
const clockText=d=>d?d.slice(5,16).replace('T',' '):'—'
const waiting=n=>n.tasks.filter(t=>t.status==='pending')
function morning(){
 const n=office.night
 const count=n.items.length+Number(office.state==='PENDING_APPROVAL')
 const done=n.tasks.filter(t=>t.status==='done').length
 const next=[n.daily,...waiting(n).map(t=>t.next_at)].filter(Boolean).sort()[0]
 const alive=n.beat&&Date.parse(n.now)-Date.parse(n.beat)<25000
 const status=office.state==='PAUSED'?'일시 정지':!next?'예약 없음':alive?'예약 실행기 작동 중':'연결 확인 중 · 30초 이상 지연되면 다시 연결'
 return `<div class="dawn">
 <div class="row"><span class="inline"><span class="sun">☀</span> 모아의 아침 브리핑</span>${action('state','새로고침','text')}</div>
 <h2>${count?'직접 확인할 일 '+count+'건':'결정할 일이 없어요.'}</h2>
 ${caseCounts()}<div class="row"><span>누적 예약 완료 ${done}회 · ${next?'다음 확인 '+clockText(next)+' KST':'대기 중인 예약 없음'}</span>
 <div class="actions">${route!=='decisions'?link('decisions','결정함 열기','btn'):''}${office.state==='ACTIVE'?action('plan','예약 만들기','primary'):''}</div></div>
 <div class="row"><small>${status} · 마지막 확인 ${clockText(n.beat)}</small>${next&&office.state==='ACTIVE'&&!alive?action('wake','다시 연결','text'):''}</div>
 </div>`
}
function agenda(){
 const n=office.night
 const label={pending:'예약 대기',cancelled:'취소',issue:'확인 필요',done:'검토 완료'}
 return cards('예약 일정 · 한국 시간', (n.daily?`<div class="paper row"><b>매일 ${n.daily.slice(11,16)} · 다음 ${n.daily.slice(0,10)}</b>${action('stopdaily','반복 종료')}</div><p class="sub">다음 파일 · ${n.daily.slice(0,10)}.ready.csv</p>`:'')+
 (n.tasks.map(t=>`<div class="paper row"><div><b>${clockText(t.due)} · ${modeName[t.kind]}</b><br><small>${t.status==='pending'&&t.attempts?'미수신 · 다음 확인 '+clockText(t.next_at):label[t.status]}${t.finished?' · '+clockText(t.finished):''}</small></div>
 ${t.job?action('read:'+t.job,'검토본'):t.status==='pending'&&t.kind!=='daily'?action('cancel:'+t.id,'예약 취소'):''}</div>`).join('')||(!n.daily?'<p>아직 예약된 업무가 없어요.</p>':''))+
 '<p class="sub">매일 입력 폴더 · %LOCALAPPDATA%&#92;IL-LABS&#92;SMAX-Square&#92;inbox</p>')
}
function decisions(){
 return cards('미확인 항목',(office.night.items.map(v=>v.caseId?caseRow(caseById(v.caseId)):`<div class="detail nightItem">
 <div><small>${clockText(v.due)} · ${modeName[v.kind]}</small>
 <h3>${esc(reasons[v.reason]||v.reason)}</h3>
 ${v.job?'<p>'+esc(v.order)+' / '+esc(v.ref)+' · '+(v.amount>0?'+':'')+won(v.amount)+'</p>':''}
 </div><div class="actions">${v.job?action('read:'+v.job,'전표 근거'):v.kind==='daily'&&v.line===-1&&office.state==='ACTIVE'?action('retry:'+v.slot,'파일 다시 확인'):''}
 ${action('ack:'+v.id,'확인 완료')}</div></div>`).join('')||'<p>남은 정산 예외가 없어요.</p>')+
 '<small>추가 증빙 확인은 다음 원장이 들어올 때까지 모아가 추적해요. 확인 완료는 읽음 처리이며 지급 승인이 아닙니다.</small>')+trails()
}
function plan(){
 const dt=new Date(Date.now()+9*3600000+120000).toISOString().slice(0,16)
 dialog('모아에게 예약 맡기기',`<div class="planner">
 <label>업무<select id="kind"><option value="demo">한 번 · 합성 예제 (12만 원 차이)</option><option value="once">한 번 · 내 CSV</option><option value="daily">매일 · 날짜별 CSV</option></select></label>
 <label>첫 실행 시각 · 한국 시간<input type="datetime-local" id="due" value="${dt}"></label>
 <label id="per">정산 월<input type="month" id="runMonth" value="${dt.slice(0,7)}"></label>
 <label id="one" hidden>예약할 CSV<input type="file" accept=".csv" id="runFile"></label>
 <div id="dailyHelp" hidden><p>실행 날짜의 월을 정산 월로 사용해요. 전용 폴더에 완성된 파일을 옮기고 아래 이름으로 바꿔 주세요.</p><code>%LOCALAPPDATA%&#92;IL-LABS&#92;SMAX-Square&#92;inbox&#92;<b id="filename"></b></code>
 <p>미수신이면 30분 간격으로 최대 3회 더 확인해요. 다음 오전 11시가 먼저 오면 그때 결정함에 남겨요. 형식 오류는 즉시 보류해요.</p></div>
 <p>브라우저와 실행 창을 닫아도 이 PC에 로그인한 동안 처리합니다. 절전·종료 중에는 실행하지 못하며 복귀하거나 SMAX.cmd를 다시 열면 밀린 회차를 처리합니다.</p>
 <p>단건은 CSV 사본을 실행까지, 매일은 지정 폴더의 해당 날짜 파일만 읽습니다. 검토본과 전표는 이 PC에 암호화 없이 저장합니다. 원본 수정·송금·발송은 하지 않습니다.</p>
 <label><input type="checkbox" id="consent"> 이 범위로 백그라운드 정산을 허용합니다.</label>
 ${action('schedule','예약 확정','primary')}</div>`)
 const update=()=>{
  $('#dailyHelp').hidden=$('#kind').value!=='daily'
  $('#per').hidden=!$('#dailyHelp').hidden
  $('#one').hidden=$('#kind').value!=='once'
  $('#filename').textContent=$('#due').value.slice(0,10)+'.ready.csv'
  $('#consent').checked=false
 }
 for(const input of document.querySelectorAll('.planner input:not(#consent),.planner select'))input.oninput=update
 update()
}
async function scheduleFields(){
 const kind=$('#kind').value
 const args={kind,due:$('#due').value,period:$('#runMonth').value,consent:$('#consent').checked}
 if(!args.consent)throw Error('예약 실행 범위를 승인해야 합니다.')
 if(kind==='once'){
  const f=$('#runFile').files[0]
  if(!f||f.size>250000||!f.name.toLowerCase().endsWith('.csv'))throw Error('250 KB 이하의 CSV를 선택하세요.')
  args.text=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())
 }
 return args
}
