import {sample,examples,compute,check} from './engine.mjs'
const movement='창고전표,유형,원장전표,품목,수량'
const balance='품목,기초,판매출고,실사,예약,확정입고,신규수요,상한,예산'
const id=v=>/^[가-힣A-Za-z0-9_][가-힣A-Za-z0-9_ ./()-]{0,63}$/.test(v)
const qty=v=>/^(0|[1-9]\d{0,8})$/.test(v)
export const template=[movement,'W1,입고,R11,부품A,60','W2,입고,R12,부품A,40','W3,반출,RT1,부품A,5',balance,'부품A,0,83,12,4,5,18,25,100000'].join('\n')
export const demos={
 gap:sample+template.replace('RT1,부품A,5','RT1,부품A,3').replace(',83,12',',83,14'),
 budget:examples.credit+'\n'+template,
 ready:examples.credit+'\n'+template.replace(',4,5,18',',4,6,18'),
 excess:examples.credit+'\n'+template.replace(',4,5,18',',4,24,18')
}
export function parseBundle(text){
 check(typeof text==='string'&&new TextEncoder().encode(text).length<=24000,'원장과 창고 자료 합계 24 KB 이내로 준비하세요.')
 const rows=text.replaceAll('\r\n','\n').trimEnd().split('\n')
 const i=rows.indexOf(movement),j=rows.indexOf(balance)
 if(i<0)return {lines:compute(text)}
 check(j>i&&j<rows.length-1&&rows.length<=103,'창고 양식과 전체 100행 제한을 확인하세요.')
 const lines=compute(rows.slice(0,i).join('\n'))
 const seen=new Set(),moves=[],stocks=new Map()
 for(const raw of rows.slice(i+1,j)){
  const cells=raw.split(',').map(v=>v.trim())
  const [doc,kind,ref,sku,n]=cells
  check(cells.length===5&&[doc,ref,sku].every(id)&&!seen.has(doc)&&['입고','반출'].includes(kind)&&qty(n)&&+n>0,'창고 전표의 중복·수량·유형을 확인하세요.')
  seen.add(doc)
  moves.push({doc,kind,ref,sku,n:+n})
 }
 for(const raw of rows.slice(j+1)){
  const [sku,...fields]=raw.split(',').map(v=>v.trim())
  check(id(sku)&&fields.length===8&&fields.every(qty)&&!stocks.has(sku),'품목별 재고 수치와 중복 행을 확인하세요.')
  const [start,sold,actual,held,incoming,demand,limit,budget]=fields.map(Number)
  stocks.set(sku,{start,sold,actual,held,incoming,demand,limit,budget})
 }
 return {lines,moves,stocks}
}
export function assess({lines,moves=[],stocks=new Map()}){
 const result=[]
 for(const sku of new Set([...lines.map(l=>l.sku),...stocks.keys(),...moves.map(m=>m.sku)])){
  const src=lines.filter(l=>l.sku===sku),stock=stocks.get(sku)
  const docs=src.flatMap(l=>l.proof.filter(r=>r.source==='receipts'))
  const wh=moves.filter(m=>m.sku===sku)
  const proof=docs.map(r=>{
   const kind=r.returns?'반출':'입고'
   const matched=wh.filter(m=>m.ref===r.id&&m.kind===kind)
   return {ref:r.id,kind,expected:r.qty,actual:matched.reduce((a,m)=>a+m.n,0),docs:matched.map(m=>m.doc)}
  })
  const issues=[]
  const row={sku,stock,proof,issues,moves:wh,status:'HOLD',qty:0,cost:0}
  result.push(row)
  if(!stock||!src.length)issues.push('재고 또는 정산 원장 미도착')
  if(!stock)continue
  for(const p of proof)if(p.expected!==p.actual)issues.push(p.ref+' '+p.kind+' · 모아 '+p.expected+'개 / 창고 '+p.actual+'개')
  for(const m of wh)if(!proof.some(p=>p.docs.includes(m.doc)))issues.push(m.doc+' · 원장과 연결되지 않는 창고 전표')
  const {start,sold,actual,held,incoming,demand,limit,budget}=stock
  row.inward=wh.filter(m=>m.kind==='입고').reduce((a,m)=>a+m.n,0)
  row.outward=wh.filter(m=>m.kind==='반출').reduce((a,m)=>a+m.n,0)
  row.count=start+row.inward-row.outward-sold
  if(row.count!==actual)issues.push('수불부 '+row.count+'개 / 실사 '+actual+'개')
  if(held>actual)issues.push('예약분이 실사 수량을 초과해요.')
  if(new Set(src.map(l=>l.price)).size!==1)issues.push('단가를 하나로 확정할 수 없어요.')
  if(src.some(l=>!['RECONCILED','EMPTY'].includes(l.status)))issues.push('모아의 정산 차이 확인 필요')
  if(issues.length)continue
  const price=src[0].price
  const available=actual-held+incoming
  const need=Math.max(0,demand-available)
  const full=price*need
  if(!Number.isSafeInteger(full)){issues.push('발주 검토 금액 범위 초과');continue}
  const quantity=Math.min(need,Math.floor(budget/price))
  const cost=quantity*price
  // Independent ledger check. Reserved units are excluded from new demand.
  const verified=start+src.reduce((a,l)=>a+l.net,0)-sold-held+incoming
  if(verified!==available||quantity!==Math.min(Math.max(0,demand-verified),Math.floor(budget/price))||cost>budget){
   issues.push('모아 독립 검산 불일치')
   continue
  }
  const excess=Math.max(0,available-limit)
  Object.assign(row,{price,available,need,full,excess,qty:quantity,cost,
   status:need&&excess?'HOLD':need?(quantity?'REQUEST':'BUDGET'):excess?'EXCESS':'OK'})
  if(need&&excess){row.qty=row.cost=0;issues.push('신규 수요와 재고 상한을 함께 검토하세요.')}
 }
 return result
}
export function collaborate(s,bundle,report,scope,at){
 if(!s.panda)return
 const cases=s.stockCases??=[]
 const results=assess(bundle)
 for(const old of cases){
  if(old.scope===scope&&old.row.status==='REQUEST'&&!results.some(r=>r.sku===old.sku)){
   results.push({sku:old.sku,status:'HOLD',issues:['새 자료에 기존 발주 후보 품목이 없어요.'],proof:[],moves:[],qty:0,cost:0})
  }
 }
 report.inventory=results
 for(const row of results){
  let c=cases.find(x=>x.scope===scope&&x.sku===row.sku)
  if(c&&at<c.at){row.historical=true;continue}
  if(!c){
   c={id:++s.uid,scope,sku:row.sku,history:[]}
   cases.push(c)
  }
  c.at=at
  const signature=JSON.stringify(bundle.lines.filter(l=>l.sku===row.sku))
  if(c.signature===signature&&c.period===report.period&&JSON.stringify(c.row)===JSON.stringify(row))continue
  if(c.decision)c.history.unshift({status:'VOID',stamp:report.created,job:c.job,decision:c.decision})
  Object.assign(c,{row,job:report.id,signature,period:report.period,decision:null,stamp:report.created,token:++s.uid})
  c.history.unshift({status:row.status,stamp:c.stamp,job:c.job,qty:row.qty,cost:row.cost})
  c.history=c.history.slice(0,20)
 }
}
export function stockAction(s,r,now){
 check(s.state==='ACTIVE','모아 위임을 활성화하세요.')
 if(r.action==='pandaOn'){
  check(!s.panda&&r.consent===true,'재고 협업 범위를 확인하세요.')
  const test=assess(parseBundle(demos.ready))[0]
  check(test.qty===4&&test.cost===96000&&assess(parseBundle(demos.gap))[0].status==='HOLD','재고 검산 시험 실패')
  s.panda=true
  s.heads={}
 }else if(r.action==='pandaOff'){
  s.panda=false
  s.heads={}
  for(const c of s.stockCases||[])c.signature=null
 }else{
  const c=s.stockCases?.find(x=>x.token===r.id)
  check(s.panda&&c&&!c.decision&&c.signature,'변경된 자료를 다시 확인하세요.')
  check(['approveDraft','rejectDraft','stockAck'].includes(r.action)&&
    (r.action==='stockAck'?['EXCESS','BUDGET'].includes(c.row.status):c.row.status==='REQUEST'),'지금은 승인할 수 없어요.')
  c.decision=r.action
  c.history.unshift({status:r.action,stamp:now,job:c.job,qty:c.row.qty,cost:c.row.cost})
  c.token=++s.uid
 }
}
