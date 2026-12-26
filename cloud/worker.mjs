import {audit,auditKey,checkedState,checkedReport,digest as sealReport} from './sovia.mjs'
import {compute,check,log,observe,examples,sample} from './engine.mjs'
import {connect,disconnect,publicInbox,ingest} from './inbox.mjs'
const origin='https://smax-square.pages.dev'
import {parseBundle,collaborate,stockAction,demos} from './stock.mjs'
import {rememberRun,nightWindow} from './brief.mjs'
const version='cloud-5'
const kst=time=>new Date(time+32400000).toISOString().slice(0,19)+'+09:00'
const ms=d=>Date.parse(d)
const period=p=>check(typeof p==='string'&&/^20\d\d-(0[1-9]|1[0-2])$/.test(p),'정산 월을 확인하세요.')
const validDay=d=>typeof d==='string'&&/^20\d\d-\d\d-\d\d$/.test(d)&&Number.isFinite(ms(d))&&new Date(d).toISOString().startsWith(d)
const flow={NONE:{hire:'DRAFT'},DRAFT:{test:'TESTED'},TESTED:{request:'PENDING_APPROVAL'},PENDING_APPROVAL:{approve:'ACTIVE'},ACTIVE:{pause:'PAUSED'},PAUSED:{resume:'ACTIVE'}}
export const fresh=()=>({state:'NONE',events:[],cases:[],jobs:[],tasks:[],items:[],files:{},daily:null,uid:0,heads:{}})
function view(s,rev,beat,now,selected){
 const {state,events,jobs,items,cases,daily,tasks,files}=s
 const stock=(s.stockCases||[]).map(({signature,at,...c})=>({...c,current:!!signature}))
 return {sovia:s.sovia||[],version,state,events,jobs,rev,selected,panda:!!s.panda,stock,night:{now,beat,runs:s.runs||[],inbox:publicInbox(s),items:items.concat(cases.filter(c=>c.phase==='OPEN').map(c=>({caseId:c.id}))),
 cases:cases.map(({base,last,at,watch,...c})=>c),daily,files:Object.keys(files).sort(),tasks:tasks.map(({source,...t})=>t)}}
}
function review(s,text,mode,p,stamp,at){
 period(p)
 const bundle=parseBundle(text),lines=bundle.lines,scope=['demo','sample'].includes(mode)?'demo':'file'
 const key=scope+p
 const report={id:crypto.randomUUID(),lines,period:p,created:stamp,mode,payments:0,version,employee:'moa'}
 observe(s,report,scope,at)
 collaborate(s,bundle,report,scope,at)
 rememberRun(s,report)
 s.jobs.unshift({id:report.id,period:p,mode,stamp,count:lines.length,open:lines.filter(l=>!['EMPTY','RECONCILED'].includes(l.status)).length})
 s.jobs.length=Math.min(s.jobs.length,150)
 delete s.heads[key]
 return report
}
function task(s,kind,due,p,source){
 const t={kind,due,period:p,source,next_at:due,id:++s.uid,status:'pending',attempts:0}
 s.tasks.unshift(t)
 return t
}
export function tick(s,time){
 if(s.state!=='ACTIVE')return
 const now=kst(time)
 if(s.daily&&s.daily<=now){
  task(s,'daily',s.daily,s.daily.slice(0,7))
  s.daily=kst(ms(s.daily)+86400000)
 }
 const t=s.tasks.filter(t=>t.status==='pending'&&t.next_at<=now).sort((a,b)=>a.due.localeCompare(b.due)||a.id-b.id)[0]
 if(!t)return
 const date=t.due.slice(0,10)
 const csv=t.kind==='daily'?s.files[date]:t.source
 t.attempts++
 if(!csv){
  if(t.attempts<4&&time-ms(t.due)<5400000){
   t.next_at=kst(time+1800000)
   return {}
  }
  t.status='issue'
  s.items.unshift({id:++s.uid,reason:date+' 정산 자료 미수신',kind:t.kind,slot:t.id,line:-1,due:t.due})
  return {}
 }
 const report=review(s,csv,t.kind,t.period,now,ms(t.due))
 if(t.kind==='daily'){
  if(s.receipts?.[date]){
   report.received=s.receipts[date].received
   t.received=report.received
   if(s.inbox?.day===date)s.inbox.result='정산 완료'
  }
  delete s.files[date]
 }
 Object.assign(t,{status:'done',job:report.id,finished:now})
 delete t.source
 s.tasks=s.tasks.filter((x,i)=>x.status==='pending'||x.status==='issue'||i<120)
 return {report}
}
export async function change(s,r,time){
 const a=r.action,now=kst(time),next=flow[s.state]?.[a]
 if(['pandaOn','pandaOff','approveDraft','rejectDraft','stockAck'].includes(a)){
  stockAction(s,r,now)
 }else if(typeof next==='string'){
  if(a==='test')check(compute(sample)[0].difference===120000&&compute(examples.credit)[0].difference===0)
  s.state=next
 }else if(a==='ack'||a==='follow'){
  const c=s.cases.find(x=>x.token===r.id)
  if(c){
   check(c.phase==='OPEN'||(c.phase==='ACK'&&a==='follow'))
   if(a==='follow'){
    check(s.state==='ACTIVE')
    c.watch=true
    log(s,c,c.reason==='PROVEN'?'CLOSED':'TRACKING','추가 증빙 확인을 맡겼어요.',now,'대표')
   }else log(s,c,'ACK','보고를 읽었어요. 지급 승인은 아닙니다.',now,'대표')
  }else{
   check(a==='ack'&&s.items.some(x=>x.id===r.id))
   s.items=s.items.filter(x=>x.id!==r.id)
  }
 }else if(a==='disconnect'){
  disconnect(s)
 }else if(a==='stopdaily'){
  disconnect(s)
  s.receipts={}
  s.daily=null
  s.files={}
  for(const t of s.tasks)if(t.kind==='daily'&&t.status==='pending')t.status='cancelled'
 }else if(a==='cancel'){
  const t=s.tasks.find(t=>t.id===r.id&&t.status==='pending'&&t.kind!=='daily')
  check(t)
  t.status='cancelled'
  delete t.source
 }else{
  check(s.state==='ACTIVE','위임 상태를 확인하세요.')
  if(a==='connect'){
   check(r.consent===true,'자동 수신 범위를 확인하세요.')
   const token=await connect(s,now)
   s.events.unshift({action:a,stamp:now})
   s.events=s.events.slice(0,8)
   return {token}
  }else if(a==='schedule'){
   check(r.consent===true&&['daily','once','demo'].includes(r.kind))
   check(typeof r.due==='string'&&r.due.length===16&&validDay(r.due.slice(0,10)))
   const at=ms(r.due+':00+09:00')
   check(at>time&&kst(at).slice(0,16)===r.due,'미래의 한국 시각을 선택하세요.')
   if(r.kind==='daily'){
    check(!s.daily,'기존 반복을 먼저 종료하세요.')
    s.daily=kst(at)
   }else{
    period(r.period)
    const csv=r.kind==='demo'?sample:r.text
    parseBundle(csv)
    task(s,r.kind,kst(at),r.period,csv)
   }
  }else if(a==='stage'||a==='unstage'){
   check(validDay(r.day))
   if(a==='stage'){
    check(s.daily&&!s.files[r.day]&&(r.day>=s.daily.slice(0,10)||s.tasks.some(t=>t.kind==='daily'&&['pending','issue'].includes(t.status)&&t.due.startsWith(r.day))),'예약일과 중복을 확인하세요.')
    parseBundle(r.text)
    s.files[r.day]=r.text
   }else {
    delete s.files[r.day]
    if(s.receipts)delete s.receipts[r.day]
   }
  }else if(a==='retry'){
   const t=s.tasks.find(x=>x.id===r.id&&x.status==='issue')
   check(t&&s.files[t.due.slice(0,10)],'업무 현황에 해당 날짜의 CSV를 먼저 올리세요.')
   s.items=s.items.filter(x=>x.slot!==t.id)
   Object.assign(t,{status:'pending',next_at:now})
  }else if(a==='run'){
   check(['file','sample'].includes(r.mode))
   period(r.period)
   const text=r.mode==='sample'?(examples[r.scenario||'base']??demos[r.scenario]):r.text
   check(typeof text==='string')
   const key=(r.mode==='sample'?'demo':'file')+r.period
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)))).join('-')
   if(s.heads[key]?.hash===hash)return {selected:s.heads[key].id}
   const report=review(s,text,r.mode,r.period,now,time)
   s.heads[key]={id:report.id,hash}
   return {report}
  }else check(false,'지원하지 않는 요청입니다.')
 }
 s.events.unshift({action:a,stamp:now})
 s.events=s.events.slice(0,8)
 return {}
}
async function save(db,id,seq,s,report,request={action:'receive'},stamp=kst(Date.now())){
 const prior=await db.prepare('SELECT body,seq FROM office WHERE id=?').bind(id).first()
 check(prior.seq===seq,'업무가 변경됐어요. 다시 확인하세요.')
 const before={...fresh(),...await checkedState(db,id,seq,prior.body)}
 const receipt=await audit(db,id,seq,before,s,report,request,stamp)
 const body=JSON.stringify(s)
 check(new TextEncoder().encode(body).length<1550000,'클라우드 저장 한계에 접근했어요. 추가 등록을 중단하고 검토본을 보관하세요.')
 const ops=[db.prepare('INSERT INTO reports SELECT ?,? FROM office WHERE id=? AND seq=?').bind(auditKey(id,seq+1),receipt,id,seq)]
 if(report)ops.push(db.prepare('INSERT INTO reports SELECT ?,? FROM office WHERE id=? AND seq=?').bind('proof:'+id+':'+report.id,await sealReport(JSON.stringify(report)),id,seq))
 if(report)ops.push(db.prepare('INSERT INTO reports SELECT ?,? FROM office WHERE id=? AND seq=?').bind(id+'/'+report.id,JSON.stringify(report),id,seq))
 ops.push(db.prepare('UPDATE office SET body=?,seq=seq+1 WHERE id=? AND seq=?').bind(body,id,seq))
 const result=await db.batch(ops)
 check(result.at(-1).meta.changes===1,'다른 작업으로 상태가 바뀌었어요. 새로고침하세요.')
}
export default {
 async scheduled(event,env){
  const time=Date.now()
  await env.DB.prepare('UPDATE office SET beat=?').bind(kst(time)).run()
  for(const {id,body,seq} of (await env.DB.prepare('SELECT id,body,seq FROM office').all()).results){
   const s=JSON.parse(body)
   if(s.state!=='ACTIVE')continue
   const result=tick(s,time)
   if(result)try{await save(env.DB,id,seq,s,result.report,{action:'tick'},kst(time))}catch{console.error('Scheduled write held',seq)}
  }
 },
 async fetch(req,env){
  if(new URL(req.url).pathname.startsWith('/inbox/'))return ingest(req,env,kst(Date.now()),validDay,save)
  const headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Headers':'X-Smax,Content-Type','Access-Control-Allow-Methods':'POST','Cache-Control':'no-store'}
  const json=(v,status=200)=>Response.json(v,{headers,status})
  if(req.headers.has('Origin')&&req.headers.get('Origin')!==origin)return json({},403)
  if(req.method==='OPTIONS')return new Response(null,{headers})
  if(req.method!=='POST'||new URL(req.url).pathname!=='/local'||req.headers.get('Content-Type')!=='application/json')return json({},403)
  const key=req.headers.get('X-Smax')||''
  const deny=()=>json({error:'코드나 세션이 만료됐어요. Cloud.cmd로 새 코드를 발급하세요.'},401)
  if(!/^(?:[a-f0-9]{24}|[a-f0-9]{64})$/.test(key))return deny()
  const hash=async k=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(k))),b=>b.toString(16).padStart(2,'0')).join('')
  const digest=await hash(key)
  if(key.length===24){
   const session=crypto.randomUUID().replaceAll('-','')+crypto.randomUUID().replaceAll('-','')
   const redeemed=await env.DB.prepare('UPDATE access_keys SET digest=?, expires=unixepoch()+43200 WHERE digest=? AND expires>unixepoch() RETURNING office_id').bind(await hash(session),'P'+digest).first()
   return redeemed?json({session}):deny()
  }
  const auth=await env.DB.prepare('SELECT office_id FROM access_keys WHERE digest=? AND expires>unixepoch()').bind(digest).first()
  if(!auth)return deny()
  if(!req.headers.has('Content-Length')||Number(req.headers.get('Content-Length'))>60000)return json({},413)
  const r=await req.json().catch(()=>null)
  if(typeof r?.action!=='string')return json({},400)
  const id=auth.office_id
  if(r.action==='logout'){
   await env.DB.prepare('DELETE FROM access_keys WHERE digest=?').bind(digest).run()
   return json({})
  }
  const time=Date.now()
  if(r.action==='read'){
   try{
    const raw=await checkedReport(env.DB,id,r.id)
    return raw?json(JSON.parse(raw)):json({},404)
   }catch{return json({error:'S0V1A · 원본 검토본 대조 실패'},409)}
  }
  const {body,seq,beat}=await env.DB.prepare('SELECT * FROM office WHERE id=?').bind(id).first()
  let s
  try{s={...fresh(),...await checkedState(env.DB,id,seq,body)}}catch{return json({error:'S0V1A · 검증 원본을 확인할 수 없어 업무를 보류했어요.'},409)}
  // Older jobs have no inventory counters. Read only this company's overnight summaries.
  const {start,end}=nightWindow(kst(time))
  const indexed=new Set((s.runs||[]).map(r=>r.id))
  const legacy=s.jobs.filter(j=>['once','daily','demo'].includes(j.mode)&&!indexed.has(j.id)&&j.inventory==null&&ms(j.stamp)>=start&&ms(j.stamp)<end)
  if(legacy.length){
   const rows=await env.DB.prepare(`SELECT id, json_array_length(body,'$.inventory') AS paired,
     (SELECT count(*) FROM json_each(reports.body,'$.inventory') WHERE json_type(value,'$.stock')='object') AS stock,
     (SELECT count(*) FROM json_each(reports.body,'$.inventory') WHERE json_extract(value,'$.status')='HOLD') AS held
     FROM reports WHERE id IN (SELECT value FROM json_each(?))`).bind(JSON.stringify(legacy.map(j=>id+'/'+j.id))).all()
   for(const j of legacy){
    const row=rows.results.find(x=>x.id===id+'/'+j.id)
    if(row)Object.assign(j,{paired:row.paired!=null,inventory:row.stock,held:row.held})
   }
  }
  if(['state','wake'].includes(r.action))return json(view(s,seq,beat,kst(time)))
  if(r.rev!==seq||r.version!==version)return json({error:'최신 상태를 불러온 후 다시 확인하세요.'},409)
  try{
   const {report,selected,token}=await change(s,r,time)
   await save(env.DB,id,seq,s,report,r,kst(time))
   const data=view(s,seq+1,beat,kst(time),report?.id||selected)
   if(token)data.inboxToken=id+'.'+token
   return json(data)
  }catch(e){return json({error:/^[가-힣]|^UTF|^S0V1A/.test(e.message)?e.message:'저장 실패 · 입력과 연결을 확인하세요.'},400)}
 }
}
