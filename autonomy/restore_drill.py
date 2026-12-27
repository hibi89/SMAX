"""A23 rehearsal on a new path, with an explicit separate-PC attestation gap.

Only restore a trusted synthetic backup you created locally. Neither machine
identifiers nor current user folders are read. No network or scheduler.
"""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import secrets

import moa
import night
import policy
import snapshot
import studio


def clock():
    return datetime(2026,12,28,9,tzinfo=night.KST)


def require(ok):
    if not ok:
        raise ValueError('Synthetic restoration assertion failed')


class Owner:
    def __init__(self,portal):
        self.portal=portal
        self.token=portal.initial

    def view(self):
        return self.portal.invoke(self.token,dict(action='overview'))

    def call(self,action,expected=None,**fields):
        state=self.view()
        command=dict(action=action,scope_ref=state['scope_ref'],**fields)
        if action not in policy.READS:
            command.update(expected_revision=state['rev'] if expected is None else expected,
                           version=state['version'],rev=state['rev'],request_id=secrets.token_hex(12))
        return self.portal.invoke(self.token,command)

    def approve_new(self):
        grant=self.call('draft',0)
        for action in ('simulate','request','approve'):
            grant=next(g for g in self.call('grant.list')['items'] if g['id']==grant['id'])
            fields=dict(id=grant['id'])
            if action=='approve':
                fields.update(simulation_ref=grant['simulation_ref'],scope_digest=grant['scope_digest'])
            grant=self.call(action,grant['revision'],**fields)
        require(grant['state']=='ACTIVE')

    def close(self):
        brief=self.call('briefing')
        self.call('close',brief['revision'],day=brief['day'],snapshot_id=brief['snapshot_id'])

    def run(self,scenario):
        return self.call('run',mode='sample',scenario=scenario,period='2026-12')['job']


def check_history(owner):
    case=owner.call('case',id=1)
    first=owner.call('close.read',id=1)
    amended=owner.call('close.read',id=2)
    role=owner.call('industry.read',id=1)
    require(case['phase']=='CLOSED' and case['reason']=='PROVEN'
            and case['base']['net']==95 and case['base']['difference']==120000
            and case['latest_line']['difference']==0
            and [r['phase'] for r in case['events']]==['CLOSED','TRACKING','OPEN'])
    require(first['counts']['tracking']==1 and first['counts']['outputs']==1
            and amended['prior_close']==1 and amended['counts']['closed']==1
            and amended['counts']['outputs']==2)
    require(role['scenario']=='budget' and not role['external_actions'])
    return policy.digest([case,first,amended,role])


def make(folder):
    with TemporaryDirectory(prefix='smax-a23-') as tmp:
        lab=studio.Studio(tmp,clock)
        a=Owner(lab)
        a.approve_new()
        a.run('base')
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        a.close()
        a.run('credit')
        a.close()
        a.call('industry.check',scenario='budget')
        a.call('schedule',due='2026-12-28T10:00',consent=True)
        require(a.view()['counts']['queued']==1)
        history=check_history(a)
        saved=snapshot.backup(lab.folders['north'],folder)
        require(saved['case_events']==3 and len(saved['jobs'])==2)
    return dict(action='make',history=history,format=saved['format'],queued=1,
                receipt=moa.digest((folder/'receipt.json').read_bytes()),physical_second_pc='NOT_VERIFIED')


def verify(folder,new_root,receipt):
    src=folder/'receipt.json'
    if (not src.is_file() or src.stat().st_size>1024*1024 or src.absolute()!=src.resolve()
            or moa.digest(src.read_bytes())!=receipt):
        raise ValueError('Unexpected synthetic receipt')
    saved=snapshot.restore(folder,new_root)
    require(saved['workspace']=='north' and saved['case_events']==3 and len(saved['jobs'])==2)
    lab=studio.Studio(new_root,clock)
    a=Owner(lab)
    lab.tick('north')
    before=a.view()
    require(before['state']=='DRAFT' and before['counts']['queued']==0
            and before['counts']['outputs']==2)
    old=a.call('grant.list')['items']
    require(len(old)==1 and old[0]['state']=='BLOCKED'
            and old[0]['reason']=='REAUTHORIZE_AFTER_RESTORE')
    history=check_history(a)
    try:
        a.run('base')
    except policy.Problem as blocked:
        require(blocked.status==403 and blocked.code=='NO_ACTIVE_GRANT')
    else:
        raise ValueError('Original authorization was carried forward')
    a.approve_new()
    replay=a.run('base')
    require(a.view()['counts']['outputs']==3 and replay not in saved['jobs']
            and a.call('case',id=1)['phase']=='OPEN')
    return dict(action='verify',history=history,before=2,after=3,old_permission='BLOCKED',
                old_queue=0,original_closings=2,physical_second_pc='NOT_VERIFIED')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(dest='action',required=True)
    modes.add_parser('make').add_argument('backup',type=Path)
    verify_mode=modes.add_parser('verify')
    verify_mode.add_argument('backup',type=Path)
    verify_mode.add_argument('new_root',type=Path)
    verify_mode.add_argument('receipt',help='Digest from make, obtained on the source PC')
    args=cli.parse_args()
    result=make(args.backup) if args.action=='make' else verify(args.backup,args.new_root,args.receipt)
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
