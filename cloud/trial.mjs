// Disposable localhost trial, isolated from Cloudflare and owner credentials.
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {createServer} from 'node:http'
import {createHash,randomBytes} from 'node:crypto'
import worker from './worker.mjs'
const file=p=>readFileSync(new URL(p,import.meta.url),'utf8')
export async function trial(){
 const db=new DatabaseSync(':memory:')
 db.exec(file('schema.sql'))
 const DB={prepare(sql){return {all:()=>({results:db.prepare(sql).all()}),bind(...args){
  const st=db.prepare(sql)
  return {first:()=>st.get(...args),run:()=>({meta:st.run(...args)}),all:()=>({results:st.all(...args)})}
 }}},batch(ops){
  db.exec('BEGIN')
  try{const out=ops.map(x=>x.run());db.exec('COMMIT');return out}
  catch(e){db.exec('ROLLBACK');throw e}
 }}
 const key=randomBytes(32).toString('hex')
 db.prepare('INSERT INTO access_keys VALUES(?,unixepoch()+10800,1)').run(createHash('sha256').update(key).digest('hex'))
 const call=async r=>{
  const body=JSON.stringify(r)
  const res=await worker.fetch(new Request('http://localhost/local',{method:'POST',body,headers:{'Content-Type':'application/json','Content-Length':String(Buffer.byteLength(body)),'X-Smax':key}}),{DB})
  const v=await res.json()
  if(!res.ok)throw Error(v.error)
  return v
 }
 let v=await call({action:'state'})
 for(const action of ['hire','test','request','approve','pandaOn','run']){
  v=await call({action,rev:v.rev,version:v.version,consent:true,period:'2026-12',mode:'sample',scenario:'ready'})
 }
 return {db,v,call,cron:()=>worker.scheduled({},{DB})}
}
if(process.argv.includes('--serve')){
 const port=Number(process.argv[3]||48371),host='127.0.0.1:'+port
 const page=file('dist/index.html').replaceAll('https://smax-square-moa.godls5898.workers.dev/local','/local')
 .replace('let exampleView=false','let exampleView=true')
 .replace('async function enter(){',"async function enter(){sessionStorage.setItem(sessionKey,'trial');")
 .replace('SMAX²　 /　 ${label}','SMAX²　 /　 체험 전용 · 새로고침하면 초기화')
 let current
 createServer(async(req,res)=>{
  const send=(status,type,value)=>{res.writeHead(status,{'Content-Type':type+'; charset=utf-8','Cache-Control':'no-store','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'"});res.end(value)}
  try{
   if(req.headers.host===host&&req.method==='GET'&&req.url==='/'){
    current?.db.close()
    current=await trial()
    return send(200,'text/html',page)
   }
   if(req.method==='POST'&&req.url==='/local'&&req.headers.origin==='http://'+host&&req.headers.host===host&&Number(req.headers['content-length'])<60000){
    let body=''
    req.setEncoding('utf8')
    for await(const c of req)body+=c
    const r=JSON.parse(body)
    if(['state','wake','read','approveDraft','rejectDraft','stockAck','pause','resume'].includes(r.action))
     return send(200,'application/json',JSON.stringify(await current.call(r)))
   }
   send(403,'application/json',JSON.stringify({error:'체험판에서는 예제 발주안만 검토할 수 있어요.'}))
  }catch(e){send(400,'application/json',JSON.stringify({error:e.message}))}
 }).listen(port,'127.0.0.1',()=>console.log('http://'+host+'/'))
}
