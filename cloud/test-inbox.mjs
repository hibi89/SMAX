import {test} from 'node:test'
import assert from 'node:assert/strict'
import {fresh,change,tick} from './worker.mjs'
import {receive,publicInbox,ingest} from './inbox.mjs'
import {examples,sample} from './engine.mjs'
const day='2026-12-26',stamp=day+'T10:00:00+09:00',now=Date.parse(stamp)
async function setup(){
 const s={...fresh(),state:'ACTIVE',daily:stamp}
 const {token}=await change(s,{action:'connect',consent:true},now)
 return {s,token}
}
test('inbox secret rotation, pause, revocation and no readback',async()=>{
 const {s,token}=await setup()
 assert(!JSON.stringify(publicInbox(s)).includes(s.inbox.digest))
 const db={prepare:()=>({bind:()=>({first:()=>({body:JSON.stringify(s),seq:10})})})}
 const post=async key=>ingest(new Request('https://example.org/inbox/'+day,{method:'POST',body:sample,headers:{Authorization:'Bearer 1.'+key,'Content-Type':'text/csv','Content-Length':String(Buffer.byteLength(sample))}}),{DB:db},stamp,()=>true,async()=>{})
 assert.equal((await post(token)).status,202)
 const next=await change(s,{action:'connect',consent:true},now)
 assert.equal((await post(token)).status,401)
 await change(s,{action:'pause'},now)
 assert.equal((await post(next.token)).status,423)
 await change(s,{action:'disconnect'},now)
 assert.equal((await post(next.token)).status,401)
})
test('same document, conflicts and invalid rows',async()=>{
 const {s}=await setup()
 assert.equal((await receive(s,day,'not csv',stamp)).status,409)
 assert.equal(s.items.length,1)
 assert.equal((await receive(s,day,sample,stamp)).status,202)
 assert.equal(s.items.length,0)
 assert.equal((await receive(s,day,sample.replaceAll('\n','\r\n'),stamp)).status,200)
 assert.equal((await receive(s,day,examples.credit,stamp)).status,409)
 const {report}=tick(s,now)
 assert.equal(report.received,stamp)
 assert.equal(report.lines[0].difference,120000)
 assert.equal((await receive(s,day,sample,stamp)).status,200)
 assert.equal(tick(s,now),undefined)
 assert.equal(s.items.length,1)
})
test('late delivery resumes missing job without operator',async()=>{
 const {s}=await setup()
 for(let i=0;i<4;i++)tick(s,now+i*1800000)
 assert.equal(s.tasks[0].status,'issue')
 const late=day+'T12:00:00+09:00'
 await receive(s,day,sample,late)
 assert.equal(s.items.length,0)
 assert.equal(tick(s,Date.parse(late)).report.lines[0].difference,120000)
 assert.equal(s.tasks[0].status,'done')
 await change(s,{action:'stopdaily'},now)
 assert(!s.inbox)
})
test('three dated ledgers auto reconcile, then reopen',async()=>{
 const {s}=await setup()
 for(const [i,text] of [sample,examples.credit,sample].entries()){
  const t=now+i*86400000
  await receive(s,'2026-12-'+(26+i),text,stamp)
  tick(s,t)
  assert.equal(s.cases[0].phase,['OPEN','CLOSED','OPEN'][i])
  if(!i)await change(s,{action:'follow',id:s.cases[0].token},t)
 }
 assert.equal(s.cases[0].reason,'REOPENED')
})
