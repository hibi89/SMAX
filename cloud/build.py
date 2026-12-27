"""Generate only the public application shell and synthetic lab."""
from pathlib import Path
import sys,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'autonomy'))
import local,moa
def read(f):return (moa.HERE/f).read_text('utf8')
data=moa.load()
payload=moa.encode(dict(period=data['period'],cases=moa.review(data),catalog=json.loads(moa.INPUT.with_name('catalog.json').read_text('utf8')),local=True,sample=local.SAMPLE)).replace('<',r'\u003c')
page=read('review.html').replace('/*STYLE*/',read('square.css')).replace('/*PAYLOAD*/',payload)
js='\n'.join(read(f) for f in ['square.js','morning.js','follow.js','local.js'])
def replace(a,b):
 global js
 assert a in js,a
 js=js.replace(a,b)
def section(a,b,v):
 global js
 i=js.index(a)
 js=js[:i]+v+'\n'+js[js.index(b,i):]
section("const sessionKey=","let office,","const sessionKey='moa-cloud-owner'")
section('function officeInfo()', 'function localMarket()',"""function officeInfo(){
 dialog('대표 전용 · Cloudflare','<p>대표 전용 세션은 최대 12시간 유지돼요. 공용 PC에서는 로그아웃하세요. 클라우드 자료는 로컬판과 분리됩니다. 원장과 검토본은 D1에 저장됩니다. 개인 정보와 영업 비밀은 올리지 마세요.</p>'+action('logout','로그아웃','primary'))
}""")
section("api('state').then","// Do not",'''async function enter(){
 if(sessionStorage.getItem(sessionKey)){
  try{office=await api('state');draw();return}catch{sessionStorage.removeItem(sessionKey)}
 }
 app.innerHTML='<div class="hero"><div class="summary"><span class="pill">SMAX²　 /　CLOUD</span><h2>퇴근 후에도<br>모아가 확인해요.</h2><p>예약한 정산을 대조하고 대표의 결정이 필요한 일만 남깁니다.</p><form id="login"><label>일회용 코드　<input type="password" autocomplete="off" id="owner" required maxlength="24"></label> <button class="primary">들어가기</button></form><p id="hint">대표 PC에서 Cloud.cmd 실행 → 코드 복사 → 5분 안에 붙여넣기</p></div><div class="art">'+illustration(data.cases[0].lines[0],true)+'</div></div>'
 $('#login').onsubmit=async e=>{
  e.preventDefault()
  const code=$('#owner').value.trim()
  $('#owner').value=''
  try{
   const res=await fetch('https://smax-square-moa.godls5898.workers.dev/local',{method:'POST',headers:{'Content-Type':'application/json','X-Smax':code},body:'{}'})
   const auth=await res.json()
   if(!auth.session)throw Error(auth.error||'코드를 확인하세요.')
   sessionStorage.setItem(sessionKey,auth.session)
   office=await api('state');draw()
  }catch(err){sessionStorage.removeItem(sessionKey);$('#hint').textContent=err.message}
 }
}
enter()
''')
replace("fetch('/local'","fetch('https://smax-square-moa.godls5898.workers.dev/local'")
replace("if(cmd==='timeline')","if(cmd==='logout'){try{await api('logout')}finally{sessionStorage.removeItem(sessionKey);location.reload()}return}\n if(cmd==='timeline')")
replace("if(cmd==='follow')", """if(cmd==='stage'){
   const f=$('#dayFile').files[0]
   if(!f||f.size>24000||!f.name.toLowerCase().endsWith('.csv'))throw Error('24 KB 이하 CSV를 선택하세요.')
   args={day:$('#day').value,text:new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())}
  }
  if(cmd==='unstage')args={day:id}
  if(cmd==='follow')""")
replace("if(!res.ok)throw", "if(res.status===401){sessionStorage.removeItem(sessionKey);if(office)location.reload()} if(!res.ok)throw")
replace("const verbs={","const verbs={stage:'날짜별 자료 등록',unstage:'자료 회수',")
section(" '<p class=\"sub\">매일 입력 폴더", "function decisions()", """ (n.daily?'<div class="paper"><h3>날짜별 자료함</h3><p>PC를 끄기 전, 실행일별로 CSV를 올려 두세요. 해당 날짜의 월로 정산합니다. 전표는 클라우드에 저장됩니다.</p><label>실행일 <input id="day" type="date" value="'+n.daily.slice(0,10)+'"></label> <input id="dayFile" type="file" accept=".csv">'+action('stage','자료 맡기기','primary')+n.files.map(d=>'<p>'+d+' · 준비됨 '+action('unstage:'+d,'회수')+'</p>').join('')+'</div>':''))
}""")
section('<div id="dailyHelp"',' <label><input type="checkbox" id="consent"',"""<div id="dailyHelp" hidden><p>업무 현황에서 실행일별 CSV를 미리 등록하세요. <b id="filename"></b>에 해당하는 자료부터 시작해요. 미수신 시 30분 간격으로 최대 3회 재확인하고 결정함에 남겨요. 반복 종료 시 대기 자료가 삭제돼요.</p></div>
 <p>PC가 꺼져 있어도 Cloudflare가 분 단위로 확인해요. 실행은 지연될 수 있어요. 일시 정지 후 재개하면 밀린 회차도 처리해요.</p>
 <p>선택한 CSV와 근거 전표를 Cloudflare D1에 저장합니다. 100행 · 24 KB 이내의 비민감 자료만 사용하세요. 지급과 외부 발송은 하지 않습니다.</p>""")
replace("+'.ready.csv'"," + ' 실행일'")
for a,b in [
 ("250000","24000"),("500행, 250 KB","100행, 24 KB"),("250 KB","24 KB"),
 ("25000","180000"),("연결 확인 중 · 30초 이상 지연되면 다시 연결","실행 신호 대기 중"),("다시 연결","상태 조회"),
 ("전표와 금액은 이 Windows 계정에 암호화 없이 저장돼요. 공유 PC에서는 예제만 사용하세요.","선택한 CSV와 금액은 Cloudflare D1에 저장됩니다. 민감한 자료는 올리지 마세요."),
 ("원본을 수정하거나 외부로 보내지 않아요. 전표 정보가 이 PC의 검토본에 남아요. 같은 월의 같은 파일은 기존 결과를 열어요.","검토 시 CSV를 Cloudflare로 보내고 전표와 결과를 저장합니다. 민감한 자료는 제외하세요."),
 ("내 PC에서 CSV 선택","클라우드 검토용 CSV 선택 · 민감 자료 제외"),
 ("이 PC에서만 실행","클라우드에서 실행"),("사용자가 선택한 한 회차만 처리하고 자동으로 폴더를 읽지 않아요.","직접 등록한 자료만 검토하고 PC 폴더는 읽지 않아요."),
 ("이 PC에","Cloudflare에"),("로컬에","클라우드에"),("내 PC · ","클라우드 · "),
 ("SMAX² 로컬판 · 선택한 업무만 실행 · 외부 전송 없음","SMAX² Cloud · 대표 전용 · 전표 저장 · 지급 및 발송 없음"),
 ("실행기 연결을 확인하고 SMAX.cmd로 다시 열어 주세요.","네트워크 연결을 확인하세요."),
 ("SMAX.cmd를 다시 열어","새로고침해"),
 ("setInterval(refreshNight,15000)","setInterval(refreshNight,60000)")]:replace(a,b)
replace('원본 수정, 외부 전송, 지급 실행','원본 수정, 거래처 발송, 지급 실행')
replace("const status=office.state", "const late=next&&Date.parse(n.now)-Date.parse(next)>180000; const status=office.state")
replace("!next?'예약 없음':alive", "!next?'예약 없음':late?'예약 지연 · 대기 중인 회차를 확인하세요':alive")
replace("모아의 아침 브리핑","모아의 아침 브리핑 · Cloud")
replace("const verbs={","const verbs={connect:'자동 수신 키 발급',disconnect:'자동 수신 해제',")
replace("if(cmd==='plan')", """if(cmd==='feedGuide')return guideFeed()
 if(cmd==='linkFeed')return linkFeed()
 if(cmd==='plan')""")
replace("if(cmd==='schedule')args=", "if(cmd==='connect')args.consent=true\n  if(cmd==='schedule')args=")
replace("office=await api(actionName,args)", """office=await api(actionName,args)
  if(office.inboxToken){
   const token=office.inboxToken
   delete office.inboxToken
   draw()
   revealFeed(token)
   return
  }""")
replace("morning()+agenda()", "morning()+inboxCard(office.night)+agenda()")
replace("개별 파일 검산 · 지급 실행 없음", "개별 파일 검산 · 지급 실행 없음${r.received?'<br>자동 수신 · '+eventTime(r.received):''}")
replace("반복 종료 시 대기 자료가 삭제돼요.", "반복 종료 시 수신 키와 대기 자료가 삭제돼요. 업무 현황에서 자동 수신도 연결할 수 있어요.")
replace("const verbs={","const verbs={pandaOn:'판다 협업 승인',pandaOff:'판다 협업 정지',")
replace("if(cmd==='feedGuide')","""if(cmd==='pandaHire')return pandaHire()
 if(cmd==='stockFile')return download('SMAX-stock.csv','\\ufeff'+data.sample+'감액,C1,P100,1,부품A,EA,5,24000,I11\\n'+stockTemplate)
 if(cmd==='feedGuide')""")
replace("if(cmd==='connect')args.consent", """if(['approveDraft','rejectDraft','stockAck'].includes(cmd))args.id=Number(id)
  if(cmd==='pandaOn')args.consent=true
  if(cmd==='connect')args.consent""")
replace("const count=n.items.length+", "const count=n.items.length+pendingStock().length+")
replace("morning()+decisions()", "morning()+inventoryBoard(true)+decisions()")
replace("morning()+inboxCard(office.night)", "morning()+inventoryBoard()+inboxCard(office.night)")
replace('<div id="result">','<div id="result">${pandaCard()}')
replace("모아 정산 대조 청구","판다 재고 창고 모아 정산 대조 청구")
replace("${samples()}","${stockExamples()}${samples()}")
replace("${route==='people'&&history?", "${route==='people'?pandaCard():''}${route==='people'&&history?")
replace("직접 선택한 파일만 검토해요. 지급과 발송은 하지 않아요.","선택·예약한 원장을 검토해요. 지급과 발송은 하지 않아요.")
replace("matchReport(r)}", "matchReport(r)}${r.inventory?'<h3>판다 · 재고 대조</h3>'+r.inventory.map(inventoryRow).join('')+link('decisions','결정함에서 검토','btn'):''}")
replace("const employees=state==='NONE'?0:1","const employees=state==='NONE'?0:office.panda?2:1")
replace("employees?'모아 · ':''","employees===2?'모아 × 판다 · ':employees?'모아 · ':''")
page=page.replace('</style>',(root/'panda.css').read_text('utf8')+'</style>')
import subprocess
template=subprocess.check_output(['node','--input-type=module','-e',"import {template} from './stock.mjs'; process.stdout.write(template)"],cwd=root).decode('utf8')
js+='\nconst stockTemplate='+json.dumps(template)+'\n'+(root/'inbox.js').read_text('utf8')+'\n'+(root/'panda.js').read_text('utf8')
replace("if(cmd==='pandaHire')","""if(cmd==='briefRow')return briefRow(id)
 if(cmd==='demoBrief'||cmd==='liveBrief'){exampleView=cmd==='demoBrief';draw();return}
 if(cmd==='pandaHire')""")
replace("if(route==='reports')return '<h1>경영 보고서</h1>'+ledger", "if(route==='reports')return briefing()+ledger")
replace('<h1>${menus[route]}</h1>${active||office.night.tasks.length||office.night.daily?morning():""}', '''${route==='home'?briefing():'<h1>'+menus[route]+'</h1>'+((active||office.night.tasks.length||office.night.daily)?morning():'')}''')
replace("$('.dawn').outerHTML=updated?", """if($('.brief')){if(!updated&&!$('.brief').contains(focused)&&!$('.brief details[open]'))$('.brief').outerHTML=briefing()
   else if(updated&&!$('.brief .notice'))$('.brief').insertAdjacentHTML('afterbegin','<div class="notice">'+action('state','바뀐 업무 확인')+'</div>')
   return}
   $('.dawn').outerHTML=updated?""")
replace("if(updated&&(!$('#ledger')", "if(updated&&!$('.brief details[open]')&&(!$('#ledger')")
page=page.replace('</style>',(root/'brief.css').read_text('utf8')+'</style>')
js+='\n'+(root/'brief.mjs').read_text('utf8').replace('export function ','function ')+'\n'+(root/'brief.js').read_text('utf8')
# Public R&D is a separate static page. The owner shell never calls GitHub.
portal='''<a class="rd-link" href="/research"><span class="rd-art" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span><span><b>연구개발센터</b><small>연구 브리핑 · 음성 비교</small></span><strong>열기　→</strong></a>'''
replace('붙여넣기</p></div><div class="art">','붙여넣기</p>'+portal+'</div><div class="art">')
replace('<div class="bcols">',portal+'<div class="bcols">')
page=page.replace('</style>', '''.rd-link{display:flex;gap:12px;align-items:center;border:1px solid #c7daef;background:linear-gradient(110deg,#f5fbff,#e8f2ff);color:#163d68;border-radius:15px;text-decoration:none;padding:14px 16px;margin:16px 0;line-height:1.4;text-align:left;max-width:100%;min-width:0}.rd-link:hover{border-color:#4279bb}.rd-link b{font-size:16px}.rd-link small{display:block;font-size:12px;color:#536987;margin-top:3px}.rd-link strong{margin-left:auto;font-size:13px;color:#244fae;white-space:nowrap}.rd-art{width:42px;height:42px;border-radius:12px;display:flex;align-items:center;justify-content:center;gap:2px;background:#183f73;flex-shrink:0}.rd-art i{display:block;width:2px;border-radius:2px;background:#92eddb;height:6px}.rd-art i:nth-child(2n){height:16px}.rd-art i:nth-child(3n){height:24px}.rd-art i:nth-child(6){height:12px}@media(max-width:460px){.rd-link{padding:10px;gap:8px}.rd-art{display:none}.rd-link strong{font-size:11px}}</style>''')
public=root/'dist'
public.mkdir(exist_ok=True)
(public/'index.html').write_text(page.replace('/*APP*/',js),encoding='utf8')
(public/'_headers').write_text("""/*
  Cache-Control: no-store
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
  X-Content-Type-Options: nosniff
/research
  Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src https://api.github.com/repos/hibi89/SMAX/; media-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
/axi
  Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src https://api.github.com/repos/hibi89/SMAX/; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
/lab
  Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src https://api.github.com/repos/hibi89/SMAX/; media-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
/index.html
  Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src https://smax-square-moa.godls5898.workers.dev; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
/
  Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src https://smax-square-moa.godls5898.workers.dev; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
""",encoding='utf8')
(public/'Drive.txt').write_bytes((root/'Drive.gs').read_bytes())
(public/'axi.html').write_bytes((root/'axi.html').read_bytes())
(public/'lab.html').write_bytes((root/'lab.html').read_bytes())
(public/'research.html').write_bytes((root/'research.html').read_bytes())
(public/'rd').mkdir(exist_ok=True)
clips={v+'-'+x+'.mp3' for v in ('F1','M1') for x in ('decision','empty','late','silent','paused','demo')}
for name in clips:(public/'rd'/name).write_bytes((root/'rd'/name).read_bytes())
assert {p.name for p in (public/'rd').iterdir()}==clips
(public/'404.html').write_text('<!doctype html><title>SMAX</title><a href=/ >SMAX Home</a>',encoding='utf8')
assert {p.name for p in public.iterdir()}=={'_headers','index.html','Drive.txt','research.html','rd','404.html','lab.html','axi.html'}
