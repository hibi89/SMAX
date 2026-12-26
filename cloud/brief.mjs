const hour=3600000,day=24*hour
// Window is anchored to server time. Browser time zones never affect the cut.
export function nightWindow(stamp){
 const now=Date.parse(stamp)
 const start=Math.floor((now-9*hour)/day)*day+9*hour // 09 UTC = 18 KST
 return {now,start,end:start+15*hour}
}
export function rememberRun(s,report){
 if(!['once','daily','demo'].includes(report.mode))return
 const stamp=report.created
 const runs=(s.runs||[]).filter(r=>Date.parse(r.stamp)>=Date.parse(stamp)-2*day)
 runs.unshift({id:report.id,stamp,mode:report.mode,count:report.lines.length,
  inventory:report.inventory?.filter(r=>r.stock).length||0,
  held:report.inventory?.filter(r=>r.status==='HOLD').length||0,
  paired:!!report.inventory})
 s.runs=runs
}
export function summarize(v,demo=false){
 const n=v.night,{now,start,end}=nightWindow(n.now)
 const during=stamp=>Date.parse(stamp)>=start&&Date.parse(stamp)<end&&Date.parse(stamp)<=now
 const same=x=>(x.scope==='demo')===demo
 const seen=new Set()
 const runs=[]
 for(const r of [...(n.runs||[]),...v.jobs]){
  if(!during(r.stamp)||!(demo?['demo'].includes(r.mode):['once','daily'].includes(r.mode))||seen.has(r.id))continue
  seen.add(r.id)
  runs.push(r)
 }
 runs.sort((a,b)=>Date.parse(b.stamp)-Date.parse(a.stamp))
 const missing=runs.some(r=>r.inventory==null)
 const changes=n.cases.filter(same).flatMap(c=>c.history.filter(h=>h.actor==='모아'&&during(h.stamp)&&seen.has(h.job)))
 const entries=[]
 if(!demo&&v.state==='PENDING_APPROVAL')entries.push({kind:'scope',rank:0})
 for(const c of n.cases.filter(same)){
  if(c.phase==='OPEN')entries.push({kind:'case',c,rank:c.reason==='REOPENED'?0:2})
 }
 for(const c of v.stock.filter(same)){
  if(c.current&&!c.decision&&c.row.status!=='OK')entries.push({kind:'stock',c,rank:c.row.status==='REQUEST'?1:2})
 }
 for(const i of n.items){
  if(!i.caseId&&((i.kind==='demo')===demo))entries.push({kind:'source',i,rank:0})
 }
 entries.sort((a,b)=>a.rank-b.rank)
 const next=[...n.tasks.filter(t=>t.status==='pending'&&(t.kind==='demo')===demo).map(t=>t.next_at),...(!demo&&n.daily?[n.daily]:[])].sort()[0]
 const late=!!next&&now-Date.parse(next)>180000
 const silent=!!next&&(!n.beat||now-Date.parse(n.beat)>180000)
 return {start,end,now,runs,entries,next,late,silent,missing,lines:runs.reduce((a,r)=>a+r.count,0),
  stock:runs.reduce((a,r)=>a+(r.inventory||0),0),held:runs.reduce((a,r)=>a+(r.held||0),0),
  paired:runs.filter(r=>r.paired).length,
  closed:changes.filter(h=>h.phase==='CLOSED').length,
  reopened:changes.filter(h=>h.reason==='REOPENED').length,
  tracking:n.cases.filter(c=>same(c)&&c.phase==='TRACKING').length,
  drafts:entries.filter(e=>e.kind==='stock'&&e.c.row.status==='REQUEST').length}
}
