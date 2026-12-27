"""A11–17, A28–30. Restore a fresh synthetic Studio after a scoped policy change.

No system session or installed application is accessed. The two source trees
come from the named, committed SMAX revisions. Run only on a trusted checkout.
"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import argparse
import json
import subprocess
import sys

BEFORE='0888591871fa858e5ab52cf1821cd34d21d3b7aa'
HERE=Path(__file__).resolve().parent
SCENARIOS=('same','office','market','receipt')
CHILD="""from datetime import datetime
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path.cwd()))
import night
import policy
import studio
from test_office import Client

step,case=sys.argv[1:]
now=datetime(2026,12,28,9 if step=='open' else 11,tzinfo=night.KST)
portal=studio.Studio(Path.cwd().parent/'demo',lambda:now)
if step=='open':
    a=Client(portal,portal.initial)
    if case=='market':
        s=a.call('market.refresh',1,scenario='valid')
        a.call('market.adopt',s['revision'],ref='lab.settlement@1')
        for op in ('simulate','request','approve'):
            a.transition(op)
    else:
        a.activate()
    a.call('schedule',due='2026-12-28T10:00',consent=True)
    if a.refresh()['counts']['queued']!=1:
        raise RuntimeError('Expected one booking')
    if case=='receipt':
        from contextlib import closing
        import local
        with closing(local.connect(portal.folders['north'])) as db,db:
            db.execute("UPDATE simulation SET input_digest='torn'")
else:
    # A foreground claim must be safe before the first dashboard refresh.
    portal.tick('north')
    a=Client(portal,portal.initial)
    a.n=100
    g=a.grant()
    admitted=g['state']=='ACTIVE'
    counts=a.state['counts']
    q=dict(case=case,grant=g['state'],reason=g['reason'],outputs=counts['outputs'],
           open_decisions=counts['pending'],queued=counts['queued'],incidents=counts['incidents'])
    if not admitted:
        a.activate()
        a.run()
        q['recovered']=a.refresh()['counts']['outputs']
    print(json.dumps(q,sort_keys=True))
"""


def process(folder,*args):
    output=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','-c',CHILD,*args],
                          cwd=folder,check=True,capture_output=True,timeout=25)
    return output.stdout


def materialize(sha,root):
    data=subprocess.check_output(['git','archive','--format=zip',sha,'--','autonomy',
                                  'docs/autonomy/examples'],cwd=HERE.parent,timeout=25)
    with ZipFile(BytesIO(data)) as z:
        for name in z.namelist():
            if not name.endswith(('.py','.json')):
                continue
            target=root/name
            if root not in target.resolve().parents:
                raise ValueError('Invalid input')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(z.read(name))
    return root/'autonomy'


def probe(sha):
    for case in SCENARIOS:
        with TemporaryDirectory(prefix='smax-grants-') as directory:
            folder=materialize(sha,Path(directory).resolve())
            process(folder,'open',case)
            if case in ('office','market'):
                # A compatible schema, a distinct policy module, an unchanged ledger.
                with (folder/(case+'.py')).open('ab') as f:
                    f.write(b'\nSYNTHETIC_POLICY_RELEASE=2\n')
            info=json.loads(process(folder,'restart',case))
            active=case=='same'
            ok=(info['grant']==('ACTIVE' if active else 'BLOCKED')
                and info['queued']==0 and info['outputs']==info['open_decisions']==int(active)
                and info['incidents']==int(not active)
                and (active or info.get('recovered')==1))
            yield dict(sha=sha,observed='PASS' if ok else 'FAIL',**info)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--include-original',action='store_true')
    args=cli.parse_args()
    current=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip()
    revisions=[current]
    if args.include_original and current!=BEFORE:
        revisions.insert(0,BEFORE)
    passed=True
    for sha in revisions:
        for row in probe(sha):
            print(json.dumps(row,sort_keys=True),flush=True)
            if sha==current and row['observed']!='PASS':
                passed=False
    return 0 if passed else 1


if __name__=='__main__':
    sys.exit(main())
