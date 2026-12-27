"""Verify clock rollback and recovery through Studio. The PC clock never changes."""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from playwright.sync_api import expect, sync_playwright
import local
import night
from check_due_recovery import browser_session, require
from check_studio_ui import act, navigate
from check_week_ui import approve


def check(root):
    now=datetime(2026,12,28,9,tzinfo=night.KST)
    problems=[]
    with sync_playwright() as pw, browser_session(pw,root,problems,lambda:now) as (portal,p,version):
        navigate(p,'people')
        act(p,'draft').click()
        approve(p,1)
        now+=timedelta(minutes=15)
        act(p,'sample:base').click()
        expect(p.locator('#modal h2')).to_have_text('+120,000원')
        p.keyboard.press('Escape')
        navigate(p,'decisions')
        act(p,'case:1').click()
        act(p,'follow:1:1').click()
        expect(p.locator('#decisionRows button')).to_have_count(0)
        navigate(p,'home')
        now-=timedelta(minutes=2)
        p.reload()
        expect(p.locator('h1')).to_contain_text('PC 시각')
        navigate(p,'work')
        for key in ('sample:credit','tick','schedule'):
            expect(act(p,key)).to_be_disabled()
        navigate(p,'reports')
        expect(act(p,'closeView')).to_be_disabled()
        expect(act(p,'source:empty')).to_be_disabled()
        with closing(local.connect(portal.folders['north'])) as db:
            require(db.execute('SELECT count(*) FROM run_output').fetchone()[0]==1,'Extra output')
            require(db.execute('SELECT phase FROM cases').fetchone()[0]=='TRACKING','Old review lost')
        now+=timedelta(minutes=3)
        navigate(p,'home')
        p.reload()
        expect(p.locator('h1')).to_be_visible()
        expect(p.locator('h1')).not_to_contain_text('PC 시각')
        navigate(p,'work')
        act(p,'sample:credit').click()
        expect(p.locator('#modal h2')).to_have_text('0원')
        p.keyboard.press('Escape')
        with closing(local.connect(portal.folders['north'])) as db:
            require(db.execute('SELECT count(*) FROM run_output').fetchone()[0]==2,'Missing credit')
            require(db.execute('SELECT phase FROM cases').fetchone()[0]=='CLOSED','Still tracking')
    require(not problems,'Page errors or external calls')
    return dict(status='PASS',browser=version,rewind_seconds=120,disabled=5,
                held_outputs=1,after_outputs=2,phase='CLOSED',errors=len(problems))


if __name__=='__main__':
    with TemporaryDirectory(prefix='smax-clock-') as tmp:
        print(json.dumps(check(Path(tmp))))
