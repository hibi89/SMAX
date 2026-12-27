
let lesson=1
ext.separate.lab=ext.separate['lab/practice']=async(parts,get)=>{
 parts.practice=await get('practice.list',{lesson})
}
function renderPractice(){
 const training=extras.practice
 if(!training)return ''
 const q=training.question
 return labHeading()+`<section class="labHero"><div><div class="eyebrow">모아 · 정산 실습</div><h2>차액이 0원이면 끝일까요?</h2>
 <p>이전 자료와 오늘 전표를 비교해 처리 방법과 근거를 고르세요. 회사 업무에는 영향을 주지 않아요.</p></div>${tag('분리된 합성 원장')}</section>
 <div class="actions topgap">${[1,2,3].map(n=>button('lesson:'+n,'사례 '+n,n===q.lesson?'primary':'')).join('')}</div>
 <div class="cols"><div>${panel('처음 접수한 증빙',evidence(q.base),tag('차액 '+won(q.base.difference),'warn'))}
 ${panel('오늘 접수한 증빙',evidence(q.today),tag('차액 '+won(q.today.difference)))}</div>
 <div>${panel('어떻게 처리할까요?',`<div class="inputs"><label>판단<select id="answer"><option value="hold">추가 확인</option><option value="resolve">사건 해소</option></select></label>
 <label>판단 근거<select id="reason"><option value="zero">차액이 0원</option><option value="credit">원청구에 연결된 감액 전표</option><option value="lost">기존 반품 증빙이 사라짐</option><option value="rewrite">원청구 수량이 바뀜</option></select></label>
 ${button('submitLesson','답변 제출','primary')}</div>`)}
 ${panel('최근 시도',stack(training.attempts.map(r=>`<div class="datum"><b>사례 ${r.lesson} · ${r.try_index}차</b> ${tag(r.correct?'정답':'다시 확인',r.correct?'green':'warn')}
 <p>${esc(r.feedback)}</p>${button('copyLesson:'+r.id,'위임 양식만 복사','text')}</div>`),'첫 답변을 제출하면 해설을 보여 드려요.'),button('resetView','실습 초기화','text'))}
 </div></div>`
}
ext.pages['lab/practice']=renderPractice
ext.pages.lab=renderPractice
ext.actions.push(async(verb,param)=>{
 const training=extras.practice
 if(verb==='lesson'){
  lesson=Number(param)
  extras.practice=await read('practice.list',{lesson});render()
 }else if(verb==='submitLesson'){
  const result=await mutate('practice.submit',{lesson,answer:$('answer').value,reason:$('reason').value},training.revision)
  await refresh()
  present(result.correct?'정답입니다':'다시 확인해 보세요',`<p>${esc(result.feedback)}</p>${button('copyLesson:'+result.attempt,'위임 양식만 복사')}`)
 }else if(verb==='copyLesson'){
  const template=await mutate('practice.copy',{attempt:Number(param)},training.revision)
  dismiss()
  history.pushState(null,'','#/people')
  render()
  const form=$('create')
  form.elements.title.value=template.title
  form.elements.goal.value=template.goal
  form.elements.confirmation.checked=false
  form.elements.title.focus()
  say('이름과 목표만 옮겼어요. 새로 시험하고 승인을 받아야 합니다.')
 }else if(verb==='resetView'){
  present('실습을 처음부터 시작할까요?',`<p>현재 실습 기록을 보관하고 새 실습을 엽니다. 회사의 실제 결정과 위임은 바뀌지 않아요.</p>${button('resetPractice','새 실습 시작','primary')}`)
 }else if(verb==='resetPractice'){
  await mutate('practice.reset',{},training.revision)
  lesson=1
  dismiss();await refresh('새 실습을 시작했어요.')
 }else return false
 return true
})
