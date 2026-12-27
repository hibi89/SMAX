"""Emit sanitized synthetic measurements from real /local handler calls."""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from studio import Studio
from test_office import Client


def experiment():
    with TemporaryDirectory() as tmp:
        portal=Studio(Path(tmp))
        actor=Client(portal,portal.initial)
        yield dict(case='A18',**actor.call('inquiry.summary'))
        prop=actor.call('proposal.create',1)
        tested=actor.call('proposal.evaluate',1,id=prop['id'])
        evaluation=actor.call('proposal.detail',id=prop['id'])['evaluation']
        yield dict(case='A19',**evaluation)
        actor.call('proposal.approve',2,id=prop['id'],evaluation_digest=tested['evaluation_digest'])
        yield dict(case='A20',**actor.call('proposal.list')['policy'])
        for i,name in enumerate(('healthy','risk_drill')):
            actor.call('proposal.monitor',3+i,id=prop['id'],scenario=name)
            detail=actor.call('proposal.detail',id=prop['id'])
            info=actor.call('proposal.list')
            yield dict(case='A21',scenario=name,policy=info['policy'],reopened=info['reopened'],
                       result=detail['state'],check=detail['checks'][0])


if __name__=='__main__':
    for row in experiment():
        print(json.dumps(dict(row,utc=datetime.now(timezone.utc).isoformat()),sort_keys=True))
