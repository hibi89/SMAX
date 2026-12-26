"""Isolated QA after check_stock.py. No production company data."""
import requests,subprocess,issue,sys
from datetime import datetime,timedelta
url='https://smax-square-moa.godls5898.workers.dev'
def api(key,**r):
    response=requests.post(url+'/local',json=r,headers={'X-Smax':key},timeout=15)
    assert response.ok,response.status_code
    return response.json()
key=api(issue.issue(4))['session']
s=api(key,action='state')
def step(a,**fields):
    global s
    s=api(key,action=a,rev=s['rev'],version=s['version'],**fields)
try:
    assert s['panda']
    if 'start' in sys.argv:
        due=(datetime.fromisoformat(s['night']['now'])+timedelta(minutes=1)).isoformat()[:16]
        step('schedule',kind='daily',due=due,consent=True)
        step('connect',consent=True)
        payload=subprocess.check_output(['node','--input-type=module','-e',"import {demos} from './stock.mjs';process.stdout.write(demos.budget)"],cwd=issue.root)
        resp=requests.post(url+'/inbox/'+due[:10],headers={'Authorization':'Bearer '+s['inboxToken'],'Content-Type':'text/csv'},data=payload,timeout=15)
        assert resp.status_code==202,resp.status_code
        print('PASS scheduled',due)
    else:
        print(s['night']['tasks'][0]['status'])
        entry=next(c for c in s['stock'] if c['scope']=='file')
        r=entry['row']
        assert (r['need'],r['qty'],r['cost'])==(5,4,96000)
        print('PASS',entry['stamp'],r['status'])
        step('stopdaily')
finally:api(key,action='logout')
