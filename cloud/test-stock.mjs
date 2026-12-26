import {test} from 'node:test'
import assert from 'node:assert/strict'
import {fresh,change,tick} from './worker.mjs'
import {assess,parseBundle,demos} from './stock.mjs'
import {receive} from './inbox.mjs'
import {sample} from './engine.mjs'
const time=Date.parse('2026-12-26T10:00:00+09:00')
const row=t=>assess(parseBundle(t))[0]
const active=()=>({...fresh(),state:'ACTIVE'})
const on=s=>change(s,{action:'pandaOn',consent:true},time)
const run=(s,scenario,at=time)=>change(s,{action:'run',mode:'sample',scenario,period:'2026-12'},at)
test('warehouse mismatch blocks draft, including a matched invoice',()=>{
 const r=row(demos.gap)
 assert.equal(r.status,'HOLD')
 assert.match(r.issues[0],/RT1.*5개.*3개/)
 assert.equal(row(demos.ready.replace('RT1,부품A,5','RT1,부품A,3')).status,'HOLD')
 assert.equal(row(sample).status,'HOLD')
 assert.throws(()=>parseBundle(demos.ready.replace('W2','W1')))
})
test('availability and budget with no double counting',()=>{
 const r=row(demos.budget)
 assert.deepEqual([r.available,r.need,r.full,r.qty,r.cost],[13,5,120000,4,96000])
 assert.equal(row(demos.excess).excess,7)
 assert.equal(row(demos.ready.replace('100000','100')).status,'BUDGET')
 assert.equal(row(demos.ready.replace(',83,12',',83,13')).status,'HOLD')
})
test('explicit approval, changed incoming, stale decision, pause',async()=>{
 const s=active()
 assert.equal((await run(s,'ready')).report.inventory,undefined)
 await on(s)
 await run(s,'budget')
 const c=s.stockCases[0]
 const id=c.token
 await change(s,{action:'approveDraft',id},time)
 assert.equal(c.decision,'approveDraft')
 await run(s,'ready',time+1)
 assert.equal(c.row.need,4)
 assert.equal(c.decision,null)
 assert.equal(c.history[1].status,'VOID')
 await assert.rejects(change(s,{action:'approveDraft',id},time))
 await change(s,{action:'pandaOff'},time)
 await assert.rejects(change(s,{action:'approveDraft',id:c.token},time))
})
test('automatic receipt and approval must stay isolated from samples',async()=>{
 const s=active()
 await on(s)
 await run(s,'ready')
 s.daily='2026-12-26T10:00:00+09:00'
 s.inbox={}
 await receive(s,'2026-12-26',demos.gap,s.daily)
 const result=tick(s,time)
 assert.equal(result.report.inventory[0].status,'HOLD')
 assert.equal(s.stockCases.length,2)
 assert.equal(s.stockCases[0].row.status,'REQUEST')
 await assert.rejects(change(s,{action:'approveDraft',id:s.stockCases[1].token},time))
})
test('older work cannot replace newer and changes lose prior permission',async()=>{
 const s=active()
 await on(s)
 await run(s,'ready')
 await run(s,'gap',time-1)
 assert.equal(s.stockCases[0].row.status,'REQUEST')
 await run(s,'excess',time+10)
 assert.equal(s.stockCases[0].row.status,'EXCESS')
 await change(s,{action:'stockAck',id:s.stockCases[0].token},time+20)
 assert.equal(s.stockCases[0].decision,'stockAck')
})
test('unchanged evidence preserves internal approval, omitted SKU invalidates it',async()=>{
 const s=active()
 await on(s)
 const send=text=>change(s,{action:'run',mode:'file',period:'2026-12',text},time)
 await send(demos.ready)
 const c=s.stockCases[0]
 await change(s,{action:'approveDraft',id:c.token},time)
 await send(demos.ready.replaceAll('\n','\r\n'))
 assert.equal(c.decision,'approveDraft')
 await send(demos.ready.replaceAll('부품A','부품B'))
 assert.equal(c.decision,null)
 assert.equal(c.row.status,'HOLD')
 assert.equal(c.history[1].status,'VOID')
})
test('split movements must sum to proof, physical mismatch and price ambiguity block',()=>{
 const split=demos.ready.replace('W3,반출,RT1,부품A,5','W3,반출,RT1,부품A,3\nW4,반출,RT1,부품A,2')
 assert.equal(row(split).status,'REQUEST')
 assert.equal(row(split.replace('W4,반출','W4,입고')).status,'HOLD')
 assert.equal(row(demos.ready.replace('W3,반출,RT1','W3,반출,RT2')).status,'HOLD')
 assert.equal(row(demos.ready.replace(',12,4,6',',12,14,6')).status,'HOLD')
})
test('pause and unapproved input cannot authorize or run a purchase',async()=>{
 const s=active()
 await assert.rejects(change(s,{action:'pandaOn'},time))
 await on(s)
 const {report}=await run(s,'ready')
 assert.equal(report.payments,0)
 await change(s,{action:'pause'},time)
 await assert.rejects(change(s,{action:'approveDraft',id:s.stockCases[0].token},time))
})
