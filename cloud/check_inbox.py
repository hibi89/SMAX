"""Opt-in QA only. Run with a newly provisioned, isolated office 3."""
import sys,issue,requests
from datetime import datetime,timedelta
sys.path.insert(0,str(issue.root.parent/'autonomy'))
import local
from playwright.sync_api import sync_playwright
root='https://smax-square-moa.godls5898.workers.dev'
def call(key,**r):
    resp=requests.post(root+'/local',json=r,headers={'X-Smax':key},timeout=20)
    assert resp.ok,resp.status_code
    return resp.json()
session=call(issue.issue(3))['session']
s=call(session,action='state')
def step(a,**r):
    global s
    s=call(session,action=a,rev=s['rev'],version=s['version'],**r)
try:
    print('server',s['night']['now'])
    if 'start' in sys.argv:
        if s['state']=='NONE':
            for a in ['hire','test','request','approve']:step(a)
        if not s['night']['daily']:
            due=(datetime.fromisoformat(s['night']['now'])+timedelta(minutes=1)).isoformat()[:16]
            step('schedule',kind='daily',due=due,consent=True)
        print('daily',s['night']['daily'])
    if 'send' in sys.argv:
        t=s['night']['tasks'][0]
        print('prior attempts',t['attempts'])
        assert t['attempts'] and t['status']=='pending'
        step('connect',consent=True)
        key=s['inboxToken']
        day=t['due'][:10]
        def send(k,text):
            return requests.post(root+'/inbox/'+day,headers={'Authorization':'Bearer '+k,'Content-Type':'text/csv'},data=text.encode(),timeout=15)
        for text,status in [(local.SAMPLE,202),(local.SAMPLE,200),(local.SAMPLE+'감액,C1,P100,1,부품A,EA,5,24000,I11',409)]:
            resp=send(key,text)
            print(resp.status_code,resp.json().get('code'))
            assert resp.status_code==status
        step('state')
        assert 'inboxToken' not in s and 'digest' not in s['night']['inbox']
    if 'finish' in sys.argv:
        print(s['night']['inbox'],len(s['jobs']))
        assert len(s['jobs'])==1 and s['night']['tasks'][0]['status']=='done'
        r=call(session,action='read',id=s['jobs'][0]['id'])
        assert r['received'] and r['lines'][0]['difference']==120000
        assert any(x.get('tag','').endswith('conflict') for x in s['night']['items'])
        print('PASS late ingestion',r['received'],r['created'],r['lines'][0]['difference'])
        step('stopdaily')
        assert not s['night']['inbox']
finally:
    call(session,action='logout')
