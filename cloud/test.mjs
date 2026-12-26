import {test} from 'node:test'
import assert from 'node:assert/strict'
import {fresh,change,tick} from './worker.mjs'
import {compute,examples,sample} from './engine.mjs'
const time=Date.parse('2026-12-26T00:00:00+09:00'),day='2026-12-26'
const minute=60000
const active=()=>({...fresh(),state:'ACTIVE'})
const schedule=(s,kind='daily',text)=>change(s,{action:'schedule',consent:true,due:day+'T00:01',period:'2026-12',kind,text},time)
test('delegation required',async()=>{
 const s=fresh()
 await assert.rejects(schedule(s))
 for(const action of ['hire','test','request','approve'])await change(s,{action},time)
 await schedule(s,'demo')
 await change(s,{action:'pause'},time)
 assert.equal(tick(s,time+minute),undefined)
 await change(s,{action:'resume'},time+minute)
 assert.equal(tick(s,time+minute).report.lines[0].difference,120000)
 assert.equal(tick(s,time+minute),undefined)
})
test('daily staging, missing file, retries',async()=>{
 const s=active()
 await schedule(s)
 await change(s,{action:'stage',day,text:sample},time)
 assert.equal(tick(s,time+minute).report.mode,'daily')
 assert.equal(s.files[day],undefined)
 for(const i of [1,31,61,91])tick(s,time+86400000+i*minute)
 assert.equal(s.items.length,1)
 await change(s,{action:'stage',day:'2026-12-27',text:examples.credit},time)
 await change(s,{action:'retry',id:s.items[0].slot},time)
 assert.equal(tick(s,time+86400000+92*minute).report.lines[0].difference,0)
 assert.equal(s.items.length,0)
})
test('proof, reversal and stable case',async()=>{
 const s=active()
 const run=scenario=>change(s,{action:'run',mode:'sample',period:'2026-12',scenario},time)
 await run('base')
 const c=s.cases[0]
 await change(s,{action:'follow',id:c.token},time)
 await run('lost')
 assert.equal(c.reason,'HOLD_EVIDENCE')
 await run('rewrite')
 assert.equal(c.reason,'HOLD_REVISION')
 await run('credit')
 assert.equal(c.phase,'CLOSED')
 await run('base')
 assert.equal(c.reason,'REOPENED')
 assert.equal(s.cases.length,1)
})
test('invalid references, duplicate rows and unsafe numbers',()=>{
 assert.throws(()=>compute(examples.credit.replace('I11','I12')))
 assert.throws(()=>compute(sample.replaceAll('24000','999999999').replace('60,999999999','999999999,999999999')))
 assert.equal(compute(sample+sample.split('\n')[2])[0].difference,120000)
})
test('one-shot CSV, cancellation',async()=>{
 const s=active()
 await schedule(s,'once',sample)
 await change(s,{action:'cancel',id:s.tasks[0].id},time)
 assert.equal(tick(s,time+minute),undefined)
 assert.equal(s.tasks[0].source,undefined)
})
