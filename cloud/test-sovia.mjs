import {test} from 'node:test'
import assert from 'node:assert/strict'
import {trial} from './trial.mjs'
import {verifyReport} from './sovia.mjs'
import {change,fresh} from './worker.mjs'
import {demos} from './stock.mjs'
const approve=v=>({action:'approveDraft',id:v.stock[0].token,version:v.version,rev:v.rev})
test('owner approval tied to original job and stock snapshot exactly once',async()=>{
 const {db,v,call}=await trial()
 const next=await call(approve(v))
 assert.equal(next.sovia[0].cost,96000)
 assert.equal(next.sovia[0].job,v.jobs[0].id)
 assert.equal(next.stock[0].decision,'approveDraft')
 await assert.rejects(call({...approve(v),rev:next.rev}))
 assert.equal(db.prepare("SELECT count(*) AS n FROM reports WHERE id LIKE 'sovia:%'").get().n,7)
 db.close()
})
test('altered evidence blocks both read and decision without a write',async()=>{
 const {db,v,call}=await trial()
 db.exec("UPDATE reports SET body=json_set(body,'$.inventory[0].cost',1) WHERE id LIKE '1/%'")
 await assert.rejects(call(approve(v)),/S0V1A/)
 await assert.rejects(call({action:'read',id:v.jobs[0].id}),/S0V1A/)
 assert.equal((await call({action:'state'})).rev,v.rev)
 db.close()
})
test('missing receipt or altered permission holds office',async()=>{
 for(const sql of ["DELETE FROM reports WHERE id='sovia:1:6'","UPDATE office SET body=json_set(body,'$.panda',0)"]){
  const {db,v,call}=await trial()
  db.exec(sql)
  await assert.rejects(call(approve(v)),/S0V1A/)
  db.close()
 }
})
test('recompute amount, stock, delegation and prohibited payments',async()=>{
 const {db,v,call}=await trial()
 const r=await call({action:'read',id:v.jobs[0].id})
 assert.equal(verifyReport(v,r),5)
 for(const fn of [x=>x.lines[0].bill++,x=>x.inventory[0].qty++,x=>x.inventory[0].moves.pop(),x=>x.payments++,x=>x.lines[0].proof.pop()]){
  const copy=structuredClone(r)
  fn(copy)
  assert.throws(()=>verifyReport(v,copy))
 }
 for(const state of [{...v,panda:false},{...v,state:'PAUSED'}])assert.throws(()=>verifyReport(state,r))
 db.close()
})
test('replaced evidence voids the approved draft, holds cannot carry quantities',async()=>{
 const {db,v,call}=await trial()
 const next=await call(approve(v))
 const last=await call({action:'run',mode:'sample',scenario:'gap',period:'2026-12',rev:next.rev,version:v.version})
 assert.equal(last.stock[0].decision,null)
 assert.equal(last.stock[0].history[1].status,'VOID')
 db.close()
 const s={...fresh(),state:'ACTIVE',panda:true}
 const {report}=await change(s,{action:'run',mode:'file',text:demos.ready.replace(',18,25,',',18,10,'),period:'2026-12'},Date.now())
 assert.equal(report.inventory[0].qty,0)
 assert.equal(verifyReport(s,report),5)
})
test('scheduled work is verified and retained across owner decisions',async()=>{
 const {db,v,call,cron}=await trial()
 const due=new Date(Date.now()+32400000+120000).toISOString().slice(0,16)
 const next=await call({action:'schedule',kind:'demo',consent:true,due,period:'2026-12',rev:v.rev,version:v.version})
 const advance=Date.now
 try{
  Date.now=()=>advance()+180000
  await cron()
 }finally{Date.now=advance}
 const current=await call({action:'state'})
 assert.equal(current.rev,next.rev+1)
 assert.equal(current.sovia[0].action,'tick')
 assert.equal(current.sovia[0].proof,4)
 const c=current.night.cases[0]
 const tracked=await call({action:'follow',id:c.token,rev:current.rev,version:v.version})
 assert.equal(tracked.sovia[0].amount,120000)
 db.close()
})
