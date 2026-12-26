import sys,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_local import start,stop
import local

def check(folder,out):
    for i,a in enumerate(('hire','test','request','approve')):
        local.transact(folder,dict(rev=i,version=local.VERSION,action=a))
    with sync_playwright() as pw:
        for width in (1366,360):
            proc,url=start(folder)
            browser=pw.chromium.launch(channel='msedge')
            try:
                p=browser.new_page(viewport=dict(width=width,height=970))
                errors=[]
                p.on('pageerror',lambda e:errors.append(str(e)))
                p.set_default_timeout(3500)
                p.goto(url)
                def click(code):
                    p.locator('[data-local^="'+code+'"]').first.click()
                if width==1366:
                    click('sample')
                    p.locator('dialog .notice a').click()
                    click('follow:')
                    p.get_by_text('추적 중',exact=True).wait_for()
                    click('trial:1_credit')
                    p.get_by_text('증빙 해소',exact=True).wait_for()
                    p.screenshot(path=str(out/'resolved.png'),full_page=True)
                else:
                    assert p.locator('#nav').is_hidden()
                    assert p.evaluate("getComputedStyle(document.body).backgroundColor==='rgb(245, 247, 252)'")
                    p.locator('#menu').click()
                    p.locator('nav a[href="#/decisions"]').click()
                    p.get_by_text('증빙 해소',exact=True).wait_for()
                    click('trial:1_base')
                    p.locator('h3').filter(has_text='사건 재개').wait_for()
                    assert p.evaluate('document.body.scrollWidth<=innerWidth')
                    p.screenshot(path=str(out/'reopened.png'),full_page=True)
                    click('timeline:')
                    p.get_by_text('추가 증빙 확인 요청').wait_for()
                    p.screenshot(path=str(out/'history.png'))
                    p.keyboard.press('Escape')
                    click('trial:1_lost')
                    p.locator('h3').filter(has_text='증빙 소실').wait_for()
                    click('trial:1_rewrite')
                    p.locator('h3').filter(has_text='원전표 변경').wait_for()
                assert not errors,errors
                print(width,'PASS')
            finally:
                browser.close()
                stop(proc)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder),Path(sys.argv[1]))
