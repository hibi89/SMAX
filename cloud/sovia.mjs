// S0V1A / BOA policy checks. No imports from either employee's calculation code.
function requireProof(ok){
 if(!ok)throw Error('S0V1A 검증 보류 · 권한, 전표 또는 승인 원본을 확인하세요.')
}
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
const amount=(rows,source)=>rows.filter(x=>x.source===source).reduce((n,x)=>n+(x.returns||x.credits?-x.qty:x.qty),0)
export function verifyReport(s,r){
 requireProof(s.state==='ACTIVE'&&r.employee==='moa'&&r.payments===0&&r.lines.length&&
   Boolean(s.panda)===Array.isArray(r.inventory))
 let count=0
 for(const l of r.lines){
  const p=l.proof
  requireProof(p.every(x=>x.sku===l.sku&&x.order===l.order&&x.line===l.line&&x.unit_price===l.price&&
    ['receipts','invoices'].includes(x.source)&&x.qty>0&&Number.isSafeInteger(x.qty)))
  for(const source of ['receipts','invoices']){
   const group=p.filter(x=>x.source===source)
   requireProof(group.length&&new Set(group.map(x=>x.id)).size===group.length)
   for(const x of group){
    const ref=x.returns||x.credits
    if(ref)requireProof(group.some(y=>y.id===ref&&!y.returns&&!y.credits)&&
      (source==='receipts'?x.returns:x.credits)===ref)
    else requireProof(group.filter(y=>(y.returns||y.credits)===x.id).reduce((n,y)=>n+y.qty,0)<=x.qty)
   }
  }
  count+=p.length
  const net=amount(p,'receipts'),bill=amount(p,'invoices'),diff=(bill-net)*l.price
  requireProof(l.net===net&&l.invoiced===bill&&l.bill===bill*l.price&&l.due===net*l.price&&l.difference===diff&&
   l.status===(net>l.ordered?'HOLD_QUANTITY':diff>0?'WAIT_CREDIT':diff<0?'CHECK_SHORT':bill?'RECONCILED':'EMPTY'))
 }
 if(r.inventory){
  const keys=new Set(r.inventory.map(x=>x.sku))
  requireProof(keys.size===r.inventory.length&&r.lines.every(x=>keys.has(x.sku)))
 }
 for(const x of r.inventory||[]){
  if(x.status==='HOLD'){requireProof(!x.qty&&!x.cost&&x.issues.length);continue}
  const lines=r.lines.filter(l=>l.sku===x.sku),b=x.stock
  requireProof(b&&lines.length&&lines.every(l=>l.net===l.invoiced&&l.net<=l.ordered&&l.price===x.price))
  const receipts=lines.flatMap(l=>l.proof.filter(p=>p.source==='receipts'))
  const linked=(p,m)=>m.sku===x.sku&&m.ref===p.id&&m.kind===(p.returns?'반출':'입고')
  requireProof(x.moves.every(m=>receipts.some(p=>linked(p,m)))&&receipts.every(p=>
    x.moves.filter(m=>linked(p,m)).reduce((n,m)=>n+m.n,0)===p.qty))
  const actual=b.start+amount(receipts,'receipts')-b.sold
  const available=actual+b.incoming-b.held,need=Math.max(0,b.demand-available)
  const qty=Math.min(need,Math.floor(b.budget/x.price))
  requireProof(actual===b.actual&&actual>=b.held&&available===x.available&&need===x.need&&
    x.qty===qty&&x.cost===qty*x.price&&x.cost<=b.budget&&!(need&&available>b.limit)&&
    x.status===(qty?'REQUEST':need?'BUDGET':available>b.limit?'EXCESS':'OK'))
 }
 return count
}
export const digest=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))),x=>x.toString(16).padStart(2,'0')).join('')
const read=async(db,key)=>(await db.prepare('SELECT body FROM reports WHERE id=?').bind(key).first())?.body
export const auditKey=(id,seq)=>'sovia:'+id+':'+seq
export async function checkedState(db,id,seq,body){
 const s=JSON.parse(body),receipt=await read(db,auditKey(id,seq))
 if(receipt||s.sovia){
  requireProof(receipt&&s.sovia)
  const last=JSON.parse(receipt)
  requireProof(last.hash===await digest(body)&&last.seq===seq)
 }
 return s
}
export async function audit(db,id,seq,before,s,report,request,stamp){
 const a=request.action
 const event={seq:seq+1,stamp,action:a,actor:a==='tick'?'예약':a==='receive'?'수신기':'대표'}
 const grants={approve:['PENDING_APPROVAL','ACTIVE'],resume:['PAUSED','ACTIVE'],pause:['ACTIVE','PAUSED'],hire:['NONE','DRAFT'],test:['DRAFT','TESTED'],request:['TESTED','PENDING_APPROVAL']}
 if(before.state!==s.state)requireProof(equal(grants[a],[before.state,s.state]))
 if(!!before.panda!==!!s.panda)requireProof(before.state==='ACTIVE'&&(s.panda?a==='pandaOn'&&request.consent===true:a==='pandaOff'))
 if(report){
  requireProof(['run','tick'].includes(a)&&before.state==='ACTIVE'&&!!before.panda===!!s.panda)
  if(a==='tick'){
   const t=s.tasks.find(t=>t.job===report.id)
   requireProof(t&&t.kind===report.mode&&t.status==='done'&&t.due<=stamp&&t.period===report.period&&
    (before.tasks.some(x=>x.id===t.id&&x.status==='pending'&&x.due===t.due&&x.next_at<=stamp)||
     t.kind==='daily'&&before.daily===t.due))
  }
  Object.assign(event,{job:report.id,mode:report.mode,proof:verifyReport(before,report),inventory:report.inventory?.length,actor:before.panda?'모아 × 판다':'모아'})
 }
 if(['approveDraft','rejectDraft','stockAck','ack','follow'].includes(a)){
  const stock=['approveDraft','rejectDraft','stockAck'].includes(a)
  const c=(stock?before.stockCases:before.cases)?.find(x=>x.token===request.id)
  if(!c)requireProof(a==='ack'&&before.items.some(x=>x.id===request.id))
  else{
   const job=stock?c.job:c.latest
   const raw=await checkedReport(db,id,job)
   requireProof(raw)
   const r=JSON.parse(raw)
   requireProof((['sample','demo'].includes(r.mode)?'demo':'file')===c.scope&&r.id===job&&r.period===c.period&&r.payments===0)
   Object.assign(event,{job,mode:r.mode})
   if(stock){
    requireProof(before.panda&&before.state==='ACTIVE'&&!c.decision&&c.signature&&
     r.inventory?.some(x=>equal(x,c.row)&&x.sku===c.sku&&!x.historical)&&
     (a==='stockAck'?['BUDGET','EXCESS'].includes(c.row.status):c.row.status==='REQUEST'))
    verifyReport(before,r)
    const next=s.stockCases.find(x=>x.id===c.id)
    requireProof(next.decision===a&&next.job===job&&next.history[0].status===a&&next.history[0].job===job&&
      next.history[0].qty===c.row.qty&&next.history[0].cost===c.row.cost)
    Object.assign(event,{qty:c.row.qty,cost:c.row.cost,sku:c.sku})
   }else{
    requireProof(r.lines.some(x=>equal(x,c.last))&&s.cases.find(x=>x.id===c.id).history.at(-1).actor==='대표')
    event.amount=c.amount
   }
  }
 }
 s.sovia=[event,...(before.sovia||[])].slice(0,24)
 return JSON.stringify({...event,hash:await digest(JSON.stringify(s))})
}

export async function checkedReport(db,id,job){
 const raw=await read(db,id+'/'+job)
 const seal=await read(db,'proof:'+id+':'+job)
 if(seal||raw&&JSON.parse(raw).version==='cloud-5')requireProof(raw&&seal===await digest(raw))
 return raw
}
