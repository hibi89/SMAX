"""Remote, synthetic only. Requires separate test office #2."""
import requests,sys,issue
from datetime import datetime,timedelta
api="https://smax-square-moa.godls5898.workers.dev/local"
def call(key,**fields):
    r=requests.post(api,json=fields,headers={'X-Smax':key},timeout=15)
    if not r.ok:raise RuntimeError(r.status_code,r.json().get("error"))
    return r.json()
session=call(issue.issue(2))['session']
state=call(session,action='state')
def step(action,**fields):
    global state
    state=call(session,action=action,rev=state['rev'],version=state['version'],**fields)
try:
    print("server",state['night']['now'],"heartbeat",state['night']['beat'])
    print([(x['kind'],x['status'],x['due'],x['finished'] if 'finished' in x else '') for x in state['night']['tasks']])
    assert state['state']=='ACTIVE'
    if 'start' in sys.argv:
        due=(datetime.fromisoformat(state['night']['now'])+timedelta(minutes=2)).isoformat()[:16]
        step('schedule',kind="daily",due=due,consent=True)
        sys.path.insert(0,str(issue.root.parent/'autonomy'))
        import local
        step('stage',day=due[:10],text=local.SAMPLE)
        assert due[:10] in state['night']['files']
        print('daily ready',due)
    if 'finish' in sys.argv:
        assert all(t['status']=='done' for t in state['night']['tasks'])
        cases=state['night']['cases']
        assert len(cases)==2 and all(c['amount']==120000 for c in cases)
        assert state['night']['files']==[]
        step('stopdaily')
        demo=next(c for c in cases if c['scope']=='demo')
        step('follow',id=demo['token'])
        for scenario,phase in [('credit','CLOSED'),('base','OPEN')]:
            step('run',mode='sample',period=demo['period'],scenario=scenario)
            current=next(c for c in state['night']['cases'] if c['scope']=='demo')
            assert current['phase']==phase
            print('PASS',phase,current['reason'])
        assert current['reason']=='REOPENED'
        report=call(session,action='read',id=demo['latest'])
        assert report['lines'][0]['difference']==120000
finally:
    call(session,action='logout')
    assert requests.post(api,json={'action':'state'},headers={'X-Smax':session},timeout=15).status_code==401
