function inboxCard(n){
 const box=n.inbox
 const on=office.state==='ACTIVE'
 return cards('원장 자동 수신',`<div class="row"><span class="pill ${box?'green':''}">${box?(on?'연결 키 발급됨':'수신 정지'):'연결 안 됨'}</span>
 <b>${box?.result||'첫 수신 전'}</b></div>
 ${box?.last?'<p>'+box.day+' 원장 · '+eventTime(box.last)+'</p>':''}
 <p>주문 시스템이나 Google Drive에서 날짜별 원장을 받으면 예약 시각에 정산합니다. 늦게 들어온 원장도 다음 실행 때 다시 확인해요.</p>
 <div class="actions">${on&&n.daily?action('linkFeed',box?'키 재발급':'수신 연결','primary'):!n.daily&&on?action('plan','매일 예약 먼저 만들기','primary'):''}
 ${box?action('disconnect','연결 해제'):''}
 ${action('feedGuide','연결 방법','text')}</div>`)
}
function guideFeed(){
 dialog('원장 보낼 곳',`<p>한 날짜에 완성한 누적 원장 한 장만 받습니다. 날짜는 한국 기준 정산 실행일입니다. 같은 날짜에 다른 파일을 보내면 기존 자료를 보존하고 결정함에 알려요.</p>
 <h3>Google Drive</h3><p>전용 폴더에 YYYY-MM-DD.ready.csv가 자동 저장되도록 설정하세요. 비공개 Apps Script 프로젝트에 아래 코드를 넣고 스크립트 속성 FOLDER_ID에 폴더 ID, MOA_KEY에 발급된 수신 키를 넣으세요. installMoa를 한 번 실행하면 오늘과 어제 파일을 15분마다 확인합니다. Drive 읽기 권한과 외부 전송 권한을 확인하세요.</p>
 <a href="/Drive.txt" download="Drive.txt">연결 스크립트 받기</a>
 <h3>주문 시스템 직접 전송</h3><p>서버에서만 호출하세요. 본문은 UTF-8 CSV, 최대 100행과 24 KB입니다.</p>
 <code style="overflow-wrap:anywhere">POST https://smax-square-moa.godls5898.workers.dev/inbox/YYYY-MM-DD<br>Authorization: Bearer 수신키<br>Content-Type: text/csv</code>`)
}
function linkFeed(){
 dialog('자동 수신 허용',`<p>키를 가진 시스템이 날짜별 원장을 넣을 수 있습니다. 조회와 지급 권한은 없습니다. 재발급 시 이전 키는 즉시 만료됩니다. 키는 한 번만 표시돼요.</p>
 <p>전표는 Cloudflare에 저장됩니다. 개인정보나 영업비밀은 제외하세요. 연결을 해제해도 이미 받은 원장은 예약대로 처리됩니다.</p>`+action('connect','허용하고 키 발급','primary'))
}
function revealFeed(token){
 dialog('한 번만 표시되는 수신 키','<p>전송 시스템의 비밀 설정에 보관하세요. 채팅이나 코드에 올리지 마세요.</p><input id="feedSecret" aria-label="수신 키" type="password" readonly style="width:95%"><p>입력 칸을 눌러 전체 선택한 뒤 복사하세요.</p>'+action('feedGuide','연결 방법'))
 const field=$('#feedSecret')
 field.value=token
 // Browsers disable copying password fields. Reveal only on an explicit click.
 field.onclick=()=>{field.type='text';field.select()}
 modal.addEventListener('close',()=>{field.value=''},{once:true})
}
