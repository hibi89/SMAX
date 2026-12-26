// SMAX² · use a private standalone Apps Script. Add script properties
// FOLDER_ID and MOA_KEY. Never paste credentials into this code.
function installMoa() {
  const props = PropertiesService.getScriptProperties()
  if (!props.getProperty('FOLDER_ID') || !props.getProperty('MOA_KEY')) throw Error('FOLDER_ID / MOA_KEY 설정 필요')
  DriveApp.getFolderById(props.getProperty('FOLDER_ID')).getName()
  removeMoa()
  props.setProperty('START', dayMoa(new Date()))
  ScriptApp.newTrigger('syncMoa').timeBased().everyMinutes(15).create()
  syncMoa()
}
function removeMoa() {
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'syncMoa').forEach(t => ScriptApp.deleteTrigger(t))
}
function dayMoa(date) {
  return Utilities.formatDate(date, 'Asia/Seoul', 'yyyy-MM-dd')
}
function syncMoa() {
  const lock = LockService.getScriptLock()
  if (!lock.tryLock(1000)) return
  try {
    const props = PropertiesService.getScriptProperties()
    const folder = DriveApp.getFolderById(props.getProperty('FOLDER_ID'))
    const key = props.getProperty('MOA_KEY')
    const errors = []
    for (let i=0;i<2;i++) {
      const day=dayMoa(new Date(Date.now()-i*86400000))
      if (day<props.getProperty('START')) continue
      const files=folder.getFilesByName(day+'.ready.csv')
      if (!files.hasNext()) continue
      const file=files.next()
      if (files.hasNext() || file.getSize()>24000 || file.getMimeType().startsWith('application/vnd.google-apps.')) {
        errors.push(day+' 중복 파일·용량·형식 확인')
        continue
      }
      const mark=file.getId()+'-'+file.getLastUpdated().getTime()
      if (props.getProperty('sent:'+day)===mark) continue
      const res=UrlFetchApp.fetch('https://smax-square-moa.godls5898.workers.dev/inbox/'+day,{
        method:'post', contentType:'text/csv',headers:{Authorization:'Bearer '+key},
        payload:file.getBlob().getBytes(),followRedirects:false,muteHttpExceptions:true
      })
      const status=res.getResponseCode()
      if ([200,202].includes(status)) props.setProperty('sent:'+day,mark)
      else if (status!==423 && !(status===422 && JSON.parse(res.getContentText()).code==='outside_schedule')) errors.push(day+' 수신 실패 '+status)
    }
    props.deleteProperty('sent:'+dayMoa(new Date(Date.now()-3*86400000)))
    if (errors.length) throw Error(errors.join(' / '))
  } finally { lock.releaseLock() }
}
