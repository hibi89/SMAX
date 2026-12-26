"""Windows end-to-end, isolated LocalAppData. Wait for a real minute boundary."""
import os,sys,tempfile,subprocess,time
from pathlib import Path
from datetime import timedelta
from playwright.sync_api import sync_playwright
import local,night

def launch(root):
    proc=subprocess.Popen([sys.executable,'-B','-u','-c',
       'import local; local.start_worker(local.HOME); http,url=local.server(); print(url);http.serve_forever()'],
       env=dict(os.environ,LOCALAPPDATA=str(root)),cwd=local.moa.HERE,stdout=subprocess.PIPE,text=True)
    return proc,proc.stdout.readline().strip()

def stop(proc):
    proc.terminate()
    proc.wait(timeout=5)
    proc.stdout.close()

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    base=Path(tmp)
    folder=base/'IL-LABS'/'SMAX-Square'
    for i,action in enumerate(('hire','test','request','approve')):
        local.transact(folder,dict(action=action,rev=i,version=local.VERSION))
    proc,url=launch(base)
    def page(url,width):
        browser=pw.chromium.launch(channel='msedge')
        p=browser.new_page(viewport=dict(width=width,height=920))
        p.set_default_timeout(4000)
        p.on('pageerror',lambda e:print('page error',e))
        p.goto(url)
        p.locator('#app h1').wait_for()
        return browser,p
    try:
        browser,p=page(url,1366)
        p.locator('[data-local=plan]').click()
        due=(night.instant()+timedelta(seconds=70)).replace(second=0)
        p.locator('#due').fill(due.strftime('%Y-%m-%dT%H:%M'))
        p.locator('#consent').check()
        p.locator('[data-local=schedule]').click()
        p.locator('[data-local^="cancel:"]').wait_for()
        browser.close()
    finally: stop(proc)
    print('UI offline, waiting for worker',flush=True)
    assert night.instant()<due
    until=time.monotonic()+90
    while time.monotonic()<until:
        result=local.transact(folder,{'action':'state'})
        if result['jobs']:break
        time.sleep(1)
    assert len(result['jobs'])==1 and result['night']['items'][0]['amount']==120000
    print('PASS offline worker',flush=True)
    proc,url=launch(base)
    try:
        browser,p=page(url,1366)
        p.locator('nav a[href="#/decisions"]').click()
        p.locator('[data-local^="ack:"]').wait_for()
        p.screenshot(path=str(Path(sys.argv[1])/'morning.png'),full_page=True)
        p.set_viewport_size(dict(width=360,height=800))
        assert p.evaluate('document.body.scrollWidth<=innerWidth')
        p.locator('[data-local^="ack:"]').click()
        p.get_by_text('결정할 일이 없어요.').wait_for()
        browser.close()
    finally:stop(proc)
    print('PASS restored inbox and acknowledged')
