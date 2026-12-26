import tempfile, subprocess, json, sys
from contextlib import closing
from pathlib import Path
from playwright.sync_api import sync_playwright
from concurrent.futures import ThreadPoolExecutor
import local

def start(folder):
    process=subprocess.Popen([sys.executable,'-B','-X','utf8','-u','-c',
        'import local,sys; http,url=local.server(local.Path(sys.argv[1])); print(url); http.serve_forever()',
        str(folder)],cwd=local.moa.HERE,stdout=subprocess.PIPE,text=True)
    return process,process.stdout.readline().strip()

def stop(process):
    process.terminate()
    process.wait(timeout=6)
    process.stdout.close()

def test(folder,out):
    def call(action,**kwargs):
        return local.transact(folder,dict(action=action,version=local.VERSION,**kwargs))
    def reject(fn):
        try:fn()
        except ValueError:return
        raise AssertionError('unexpected success')
    run=lambda rev:call('run',rev=rev,mode='sample',period='2026-12')
    reject(lambda:run(0))
    with sync_playwright() as pw:
        http,url=start(folder)
        def open_page(width):
            b=pw.chromium.launch(channel='msedge')
            p=b.new_page(viewport=dict(width=width,height=900))
            p.set_default_timeout(3000)
            p.on('pageerror',lambda e: print('pageerror',e))
            p.goto(url)
            p.locator('#app h1').wait_for()
            assert p.evaluate('document.body.scrollWidth<=innerWidth')
            return b,p
        b,p=open_page(1440)
        def click(k):
            p.locator('[data-local="'+k+'"]').first.click()
        p.locator('nav a[href="#/market/workers"]').click()
        for k in ('hire','test','request','scope','approve'):
            click(k)
        p.locator('#ledger').wait_for()
        p.screenshot(path=str(out/'office.png'),full_page=True)
        p.reload()
        p.locator('#ledger').wait_for()
        click('sample')
        p.locator('dialog .blue').wait_for()
        assert '+120,000원' in p.locator('dialog').inner_text()
        p.keyboard.press('Escape')
        f=folder/'input.csv'
        text=local.SAMPLE.replace('24000','17200').replace('RT1,P100,1,부품A,EA,5','RT1,P100,1,부품A,EA,3')
        f.write_text(text,encoding='utf8')
        p.locator('#ledger').set_input_files(f)
        click('file')
        p.locator('dialog .blue').wait_for()
        assert '+51,600원' in p.locator('dialog').inner_text()
        assert f.read_text(encoding='utf8')==text
        p.keyboard.press('Escape')
        click('pause')
        p.locator('[data-local=resume]').wait_for()
        b.close()
        stop(http)
        reject(lambda:run(4))
        reject(lambda:run(5))
        http,url=start(folder)
        b,p=open_page(390)
        click('resume')
        p.locator('#ledger').wait_for()
        p.locator('[data-local^="read:"]').first.click()
        p.locator('dialog .blue').wait_for()
        assert '+51,600원' in p.locator('dialog').inner_text()
        with p.expect_download() as result:
            click('export')
        assert json.loads(result.value.path().read_text(encoding='utf8'))['lines'][0]['difference']==51600
        assert p.evaluate('document.body.scrollWidth<=innerWidth')
        assert p.request.post(url.split('/#')[0]+'/local',data={'action':'state'}).status==403
        b.close()
        stop(http)
    with ThreadPoolExecutor(2) as pool:
        assert len(set(r['selected'] for r in pool.map(run,[6,6])))==1
    for text in ('bad',local.SAMPLE.replace('EA','BOX'),local.SAMPLE.replace('R12\n','NOTFOUND\n')):
        reject(lambda:local.compute(text))
    with closing(local.connect(folder)) as db,db:
        db.execute("UPDATE jobs SET result='{}' WHERE mode='file'")
        db.execute("UPDATE employee SET version='old'")
    v=call('state')
    assert v['state']=='DRAFT'
    assert sum(bool(j.get('damaged')) for j in v['jobs'])==1
    print('PASS hire, test, approve, sample, custom CSV, restart, pause, stale, export, duplicate, corruption, reset')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:
        test(Path(root),Path(sys.argv[1]))
