"""Launch a loopback-only, opt-in synthetic SMAX² studio. No real accounts."""
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from threading import RLock
import argparse
import json
import os
import secrets
import tempfile
import webbrowser

import bora
import industry
import closings
import market
import local
import moa
import night
import policy
import runtime

WORKSPACES={'north':'한빛 공방','south':'여름 문구'}
SYNTHETIC='office-demo'
SCRIPTS=('studio.js','lab.js','market.js','closings.js','practice.js','industry.js','teams.js')
STYLES=('square.css','studio.css','features.css')


def open_partition(folder,workspace,space):
    if folder.absolute()!=folder.resolve() or workspace not in WORKSPACES:
        raise policy.Problem(403,'SCOPE_DENIED')
    new=not (folder/'company.sqlite3').exists()
    with closing(local.connect(folder)) as db:
        if new:
            db.executescript('BEGIN IMMEDIATE;'+policy.SCHEMA+'COMMIT;')
            with db:
                db.execute("UPDATE runtime_binding SET workspace=?,space=?,delegation='none'",
                           (workspace,space))
        binding=db.execute('SELECT workspace,space FROM runtime_binding').fetchone()
        if tuple(binding)!=(workspace,space):
            raise policy.Problem(403,'SCOPE_DENIED')
        bora.install(db,workspace)
        industry.install(db)
        closings.install(db)
        market.install(db)
    return folder


class Studio:
    def __init__(self,root,clock=runtime.utc):
        self.root=Path(root).absolute()
        if self.root!=self.root.resolve():
            raise ValueError('합성 저장 위치를 확인하세요.')
        self.root.mkdir(parents=True,exist_ok=True)
        marker=self.root/'.synthetic-smax'
        if not marker.exists() and not any(self.root.iterdir()):
            marker.write_text('SMAX-DEMO-1',encoding='ascii')
        if not marker.is_file() or marker.is_symlink() or marker.read_text(encoding='ascii')!='SMAX-DEMO-1':
            raise ValueError('비어 있는 별도 합성 폴더가 필요합니다.')
        policy.studio_revision()
        self.clock=clock
        self.lock=RLock()
        self.sessions={}
        self.folders={w:open_partition(self.root/w/SYNTHETIC,w,SYNTHETIC) for w in WORKSPACES}
        self.initial=self.issue('north','owner','owner-north',('north','south'))

    def issue(self,work,role,actor,granted=None):
        # Hosts create synthetic principals here. There is no HTTP role picker.
        choices=tuple(granted) if granted is not None else (work,)
        if work not in choices or not set(choices)<=set(WORKSPACES) or role not in policy.ROLES:
            raise policy.Problem(403,'SCOPE_DENIED')
        token=secrets.token_urlsafe(32)
        identity=policy.Session(work,SYNTHETIC,policy.identifier(actor),role,
                                runtime.iso(self.clock()+timedelta(hours=8)),secrets.token_hex(12))
        with self.lock:
            self.sessions[token]=(identity,choices)
        return token

    def drop(self,token):
        with self.lock:
            prior=self.sessions.pop(token,None)
            if prior:
                prior[0].closed.set()

    def accepts(self,token):
        with self.lock:
            entry=self.sessions.get(token)
            return bool(entry and not entry[0].closed.is_set()
                        and entry[0].expires_at>runtime.iso(self.clock()))

    def invoke(self,token,req):
        if not isinstance(req,dict):
            raise policy.Problem(400,'INVALID_OBJECT')
        with self.lock:
            if not self.accepts(token):
                raise policy.Problem(403,'SCOPE_DENIED')
            s,choices=self.sessions[token]
            if req.get('action')=='select':
                choice=req.get('choice')
                if (set(req)!={'action','choice','scope_ref'} or choice not in choices
                        or req.get('scope_ref')!=s.scope_ref or choice==s.workspace):
                    raise policy.Problem(403,'SCOPE_DENIED')
                new=self.issue(choice,s.role,s.actor,choices)
                self.drop(token)
                return dict(key=new)
        response=local.transact(self.folders[s.workspace],req,session=s,clock=self.clock)
        if req.get('action')=='overview':
            response['companies']={w:WORKSPACES[w] for w in choices}
        if not self.accepts(token):
            raise policy.Problem(403,'SCOPE_DENIED')
        return response

    def tick(self,work):
        return night.tick(local,self.folders[work],clock=self.clock)

    def page(self,template):
        styles='\n'.join((moa.HERE/name).read_text(encoding='utf8') for name in STYLES)
        scripts='\n;\n'.join((moa.HERE/name).read_text(encoding='utf8') for name in SCRIPTS)
        return (template.replace('/*STYLE*/',styles).replace('/*PAYLOAD*/','{synthetic:true};')
                .replace('/*APP*/',scripts).encode('utf-8'))


def start(root, clock=runtime.utc):
    portal=Studio(root,clock)
    http,url=local.server(root,portal=portal)
    return portal,http,url


def main():
    parser=argparse.ArgumentParser(description='SMAX² 합성 업무 실험실')
    parser.add_argument('--folder',type=Path,help='비어 있는 합성 전용 폴더 또는 기존 실험실')
    parser.add_argument('--no-open',action='store_true')
    args=parser.parse_args()
    root=args.folder or Path(tempfile.mkdtemp(prefix='SMAX-Lab-'))
    portal,http,url=start(root)
    print('합성 전용 · 창을 닫을 때까지 이 PC에서 실행합니다.',flush=True)
    if args.no_open or not webbrowser.open(url):
        print(url,flush=True)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()


if __name__=='__main__':
    main()
