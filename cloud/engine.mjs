export const sample = `구분,전표,발주번호,행,품목,단위,수량,단가,참조
발주,P100,P100,1,부품A,EA,100,24000,
입고,R11,P100,1,부품A,EA,60,24000,
입고,R12,P100,1,부품A,EA,40,24000,
반품,RT1,P100,1,부품A,EA,5,24000,R12
청구,I11,P100,1,부품A,EA,100,24000,
`
export const examples = {
 base:sample,credit:sample+'감액,C1,P100,1,부품A,EA,5,24000,I11',
 lost:sample.replace(/반품,RT1.*\n/,''),rewrite:sample.replace('청구,I11,P100,1,부품A,EA,100,24000,\n','청구,I11,P100,1,부품A,EA,95,24000,\n')
}
export function check(ok,message='전표와 연결 근거를 확인하세요.'){
 if(!ok)throw new Error(message)
}
const pair=r=>JSON.stringify([r.order,r.line])
const doc=r=>JSON.stringify([r.source,r.id])
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
export function compute(text){
 check(typeof text==='string'&&new TextEncoder().encode(text).length<=24000,'UTF-8 CSV 24 KB 이하만 지원해요.')
 const [header,...rows]=text.replace(/^\uFEFF/,'').trimEnd().split(/\r?\n/)
 const split=s=>s.split(',').map(v=>v.trim().replace(/^"([^"]*)"$/,'$1'))
 check(split(header).join(',')===sample.split('\n')[0]&&rows.length>0&&rows.length<=100,'예제 양식과 최대 100행을 확인하세요.')
 const orders=new Map(),docs=new Map(),used=new Map()
 for(const raw of rows){
  const fields=split(raw)
  const [kind,id,po,line,sku,unit,q,p,target]=fields
  check(fields.length===9&&[id,po,line,sku].every(v=>/^[가-힣A-Za-z0-9_][가-힣A-Za-z0-9_ ./()-]{0,63}$/.test(v)))
  check(unit==='EA'&&[q,p].every(v=>/^[1-9]\d{0,8}$/.test(v)))
  check(['발주','입고','반품','청구','감액'].includes(kind)&&Boolean(target)===['반품','감액'].includes(kind))
  const row={id,order:po,line,sku,unit,qty:+q,unit_price:+p}
  if(kind==='발주'){
   check(id===po)
   check(!orders.has(pair(row))||equal(orders.get(pair(row)),row))
   orders.set(pair(row),row)
  }else{
   row.source=['입고','반품'].includes(kind)?'receipts':'invoices'
   if(target)row[kind==='반품'?'returns':'credits']=target
   check(!docs.has(doc(row))||equal(docs.get(doc(row)),row))
   docs.set(doc(row),row)
  }
 }
 check(orders.size)
 const lines=new Map()
 for(const [key,o] of orders)lines.set(key,{order:o.order,line:o.line,sku:o.sku,price:o.unit_price,ordered:o.qty,net:0,invoiced:0,proof:[]})
 for(const r of docs.values()){
  const l=lines.get(pair(r)),target=r.returns||r.credits
  check(l&&l.sku===r.sku&&l.price===r.unit_price)
  if(target){
   const parent=docs.get(doc({...r,id:target}))
   check(parent&&!parent.returns&&!parent.credits&&pair(parent)===pair(r))
   used.set(parent,(used.get(parent)||0)+r.qty)
   check(used.get(parent)<=parent.qty)
  }
  l[r.source==='receipts'?'net':'invoiced']+=(target?-1:1)*r.qty
  l.proof.push(r)
 }
 for(const l of lines.values()){
  check(new Set(l.proof.map(r=>r.source)).size===2)
  l.proof.sort((a,b)=>doc(a)<doc(b)?-1:1)
  l.bill=l.invoiced*l.price
  l.due=l.net*l.price
  check(Number.isSafeInteger(l.bill)&&Number.isSafeInteger(l.due))
  l.difference=l.bill-l.due
  l.status=l.net>l.ordered?'HOLD_QUANTITY':l.difference>0?'WAIT_CREDIT':l.difference<0?'CHECK_SHORT':l.bill?'RECONCILED':'EMPTY'
 }
 return [...lines.values()].sort((a,b)=>pair(a)<pair(b)?-1:1)
}
export function log(s,c,phase,detail,stamp,actor='모아'){
 Object.assign(c,{phase,detail,stamp,token:-(++s.uid)})
 c.history.push({phase,reason:c.reason,detail,stamp,actor,job:c.latest,amount:c.amount})
}
export function observe(s,report,scope,at){
 const {period,id,created}=report
 for(const l of report.lines){
  let c=s.cases.find(x=>x.scope===scope&&x.period===period&&x.po===l.order&&x.ref===l.line)
  if(!c){
   if(['RECONCILED','EMPTY'].includes(l.status))continue
   c={id:++s.uid,scope,period,po:l.order,ref:l.line,base:l,history:[],watch:false,latest:id,amount:l.difference,reason:l.status,at,last:l}
   s.cases.push(c)
   log(s,c,'OPEN','첫 검토에서 차이를 발견했어요.',created)
   continue
  }
  if(at<c.at)continue
  c.at=at
  if(equal(l,c.last))continue
  const before=c.last,b=c.base
  Object.assign(c,{latest:id,last:l,amount:l.difference})
  const removed=(prev)=>prev.proof.filter(r=>!l.proof.some(n=>equal(n,r)))
  const added=l.proof.filter(r=>!b.proof.some(n=>equal(n,r)))
  let reason=l.status,phase='OPEN',note='바뀐 전표를 확인하세요.'
  if(b.sku!==l.sku||b.price!==l.price||b.ordered!==l.ordered||removed(b).some(r=>l.proof.some(n=>doc(n)===doc(r))))reason='HOLD_REVISION'
  else if(removed(b).length)reason='HOLD_EVIDENCE'
  else if(removed(before).some(r=>r.credits))reason=c.phase==='CLOSED'?'REOPENED':'CREDIT_CHANGED'
  else if(added.some(r=>!r.credits||!b.proof.some(p=>p.source==='invoices'&&!p.credits&&p.id===r.credits)))reason='HOLD_REVISION'
  else if(b.status==='WAIT_CREDIT'&&added.length){
   if(l.status==='RECONCILED'&&l.difference===0){
    reason='PROVEN'
    phase=c.watch?'CLOSED':'OPEN'
    note='원청구에 연결된 감액으로 수량과 금액이 맞아요.'
   }else if(c.phase==='CLOSED')reason='REOPENED'
   else if(!l.difference)reason='HOLD_EVIDENCE'
   else note='감액 후에도 남은 차액을 확인하세요.'
  }else if(!l.difference)reason='HOLD_EVIDENCE'
  c.reason=reason
  log(s,c,phase,reason==='REOPENED'?'해소 근거인 감액이 사라져 다시 보고해요.':note,created)
 }
}
