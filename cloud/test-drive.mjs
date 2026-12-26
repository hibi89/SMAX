import {test} from 'node:test'
import assert from 'node:assert/strict'
import vm from 'node:vm'
import {readFileSync} from 'node:fs'
test('Apps Script adapter filters names, skips unchanged files and refuses duplicate names',()=>{
 const store=new Map([['START','2026-12-26'],['FOLDER_ID','demo'],['MOA_KEY','test']])
 const calls=[]
 let duplicates=false
 const context={
  PropertiesService:{getScriptProperties:()=>({getProperty:k=>store.get(k),setProperty:(k,v)=>store.set(k,v),deleteProperty:k=>store.delete(k)})},
  LockService:{getScriptLock:()=>({tryLock:()=>true,releaseLock(){}})},
  Utilities:{formatDate:d=>Date.now()-d.getTime()<86400000?'2026-12-26':'2026-12-25'},
  DriveApp:{getFolderById:id=>({getFilesByName(name){
   assert.equal(id,'demo')
   assert.equal(name,'2026-12-26.ready.csv')
   let count=duplicates?2:1
   return {hasNext:()=>count>0,next:()=>{count--;return {getId:()=>1,getLastUpdated:()=>new Date(0),getSize:()=>2,getMimeType:()=> 'text/csv',getBlob:()=>({getBytes:()=>[1,2]})}}}
  }})},
  UrlFetchApp:{fetch(url,params){
   assert.equal(params.headers.Authorization,'Bearer test')
   assert.equal(params.followRedirects,false)
   calls.push(url)
   return {getResponseCode:()=>202}
  }}
 }
 vm.runInNewContext(readFileSync(new URL('Drive.gs',import.meta.url),'utf8'),context)
 context.syncMoa()
 context.syncMoa()
 assert.equal(calls.length,1)
 duplicates=true
 assert.throws(()=>context.syncMoa(),/중복/)
 assert.equal(calls.length,1)
})
