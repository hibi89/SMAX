import {check} from './engine.mjs'
import {parseBundle} from './stock.mjs'
export const hash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))),n=>n.toString(16).padStart(2,'0')).join('')
export async function connect(s,stamp){
 check(s.daily,'매일 정산 일정을 먼저 등록하세요.')
 const token=crypto.randomUUID().replaceAll('-','')+crypto.randomUUID().replaceAll('-','')
 s.inbox={digest:await hash(token),since:stamp}
 return token
}
export function disconnect(s){
 delete s.inbox
}
export function publicInbox(s){
 if(!s.inbox)return null
 const {since,last,day,result}=s.inbox
 return {since,last,day,result}
}
export async function receive(s,day,text,stamp){
 const pending=s.tasks.find(t=>t.kind==='daily'&&t.due.startsWith(day)&&t.status!=='cancelled')
 const key=await hash(text.replace(/^\uFEFF/,'').replaceAll('\r\n','\n').trimEnd())
 const old=s.receipts?.[day]
 const result=(status,code)=>({status,code})
 if(old?.key===key)return result(200,'duplicate')
 if(!pending&&(day<s.daily.slice(0,10)||Date.parse(day)>Date.parse(s.daily.slice(0,10))+7*86400000))return result(422,'outside_schedule')
 function alert(code,reason){
  const tag=day+code
  if(s.items.some(x=>x.tag===tag))return result(409,code)
  s.items.unshift({id:++s.uid,tag,kind:'daily',due:stamp,reason:day+' · '+reason})
  Object.assign(s.inbox,{last:stamp,day,result:reason})
  return {status:409,code,changed:true}
 }
 if(old||s.files[day]||pending?.status==='done')return alert('conflict','같은 날짜의 다른 원장 · 덮어쓰기 차단')
 try{parseBundle(text)}catch{return alert('invalid','원장 형식 또는 연결 오류 · 정산 보류')}
 s.files[day]=text
 s.receipts??={}
 s.receipts[day]={key,received:stamp}
 for(const date of Object.keys(s.receipts).sort().slice(0,-150))delete s.receipts[date]
 s.items=s.items.filter(x=>x.tag!==day+'invalid')
 if(pending){
  s.items=s.items.filter(x=>x.slot!==pending.id)
  Object.assign(pending,{status:'pending',next_at:stamp})
 }
 Object.assign(s.inbox,{last:stamp,day,result:'수신 완료'})
 return {status:202,code:'accepted',changed:true}
}
export async function ingest(req,env,stamp,validDay,save){
 const reply=(status,code)=>Response.json({code},{status,headers:{'Cache-Control':'no-store'}})
 const path=new URL(req.url).pathname.match(/^\/inbox\/(\d{4}-\d\d-\d\d)$/)
 if(req.method!=='POST'||!path||!validDay(path[1])||req.headers.has('Origin'))return reply(403,'blocked')
 const auth=req.headers.get('Authorization')?.match(/^Bearer ([1-9]\d{0,5})\.([a-f0-9]{64})$/)
 if(!auth)return reply(401,'unauthorized')
 if(!/^text\/csv(?:;\s*charset=utf-8)?$/i.test(req.headers.get('Content-Type')||''))return reply(415,'csv_required')
 if(!req.headers.has('Content-Length')||Number(req.headers.get('Content-Length'))>24000)return reply(413,'size')
 const id=Number(auth[1])
 const row=await env.DB.prepare('SELECT body,seq FROM office WHERE id=?').bind(id).first()
 const s=JSON.parse(row?.body||'{}')
 if(!s.inbox||s.inbox.digest!==await hash(auth[2]))return reply(401,'unauthorized')
 if(s.state!=='ACTIVE'||!s.daily)return reply(423,'paused')
 let text
 try{text=new TextDecoder('utf-8',{fatal:true}).decode(await req.arrayBuffer())}catch{return reply(422,'encoding')}
 const {changed,status,code}=await receive(s,path[1],text,stamp)
 if(changed){
  try{await save(env.DB,id,row.seq,s)}catch{return reply(503,'retry')}
 }
 return reply(status,code)
}
