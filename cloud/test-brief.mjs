import {test} from 'node:test'
import assert from 'node:assert/strict'
import {summarize,rememberRun} from './brief.mjs'
const office=()=>({night:{now:'2026-12-27T10:00:00+09:00',tasks:[],items:[],cases:[]},jobs:[],stock:[]})
const job=(id,stamp,mode='daily')=>({id,stamp:stamp+'+09:00',mode,count:1})
test('KST including 18:00 excluding 09:00 and early morning partial night',()=>{
 const s=office()
 s.jobs=[job('a','2026-12-26T17:59'),job('b','2026-12-26T18:00'),job('c','2026-12-27T08:59'),job('d','2026-12-27T09:00')]
 assert.deepEqual(summarize(s).runs.map(x=>x.id),['c','b'])
 s.night.now='2026-12-26T23:59Z'
 assert.deepEqual(summarize(s).runs.map(x=>x.id),['c','b'])
 s.night.now='2026-12-27T01:00+09:00'
 assert.equal(summarize(s).runs.length,1)
 s.night.now='2026-12-27T18:00+09:00'
 assert.equal(summarize(s).runs.length,0)
})
test('shared review counted once even with two staff, duplicate jobs, old manual and test work',()=>{
 const s=office(),stamp='2026-12-27T01:30'
 s.jobs=['daily','once','sample','demo','file'].map(m=>job(m,stamp,m))
 rememberRun(s.night,{id:'daily',created:stamp+'+09:00',mode:'daily',lines:[{},{}],inventory:[{stock:{},status:'HOLD'}]})
 const b=summarize(s)
 assert.deepEqual([b.runs.length,b.lines,b.stock,b.held,b.missing],[2,3,1,1,true])
 assert.equal(summarize(s,true).runs.length,1)
})
test('old unresolved cases persist, no duplication from inbox pointers, closed stock and demo excluded',()=>{
 const s=office()
 s.night.items=[{caseId:1},{kind:'daily'}]
 s.night.cases=[{scope:'file',phase:'OPEN',history:[]},{scope:'demo',phase:'OPEN',history:[]}]
 s.stock=[{current:true,scope:'file',row:{status:'REQUEST'}},{current:true,decision:'approveDraft',row:{status:'REQUEST'}},{current:false,row:{status:'HOLD'}}]
 assert.equal(summarize(s).entries.length,3)
 assert.equal(summarize(s).drafts,1)
 assert.equal(summarize(s,true).entries.length,1)
})
test('only server transitions from overnight scheduled work count',()=>{
 const s=office(),j=job('one','2026-12-27T01:00')
 s.jobs=[j]
 const event={phase:'CLOSED',stamp:j.stamp,actor:'모아',job:j.id}
 s.night.cases=[{history:[event,{...event,actor:'대표'},{...event,job:'other'},{...event,phase:'OPEN',reason:'REOPENED'}]}]
 assert.equal(summarize(s).closed,1)
 assert.equal(summarize(s).reopened,1)
})
