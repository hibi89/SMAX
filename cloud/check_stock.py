"""Only provisioned QA office 4. No owner operations."""
from playwright.sync_api import sync_playwright
import issue,sys
from pathlib import Path
out=Path(sys.argv[1])
out.mkdir(exist_ok=True,parents=True)
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='msedge')
    p=b.new_page(viewport={'width':1360,'height':960})
    errors=[]
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.set_default_timeout(9000)
    url='https://smax-square.pages.dev/'
    p.goto(url)
    p.locator('#owner').fill(issue.issue(4))
    p.locator('#login button').click()
    def click(key):
        with p.expect_response(lambda r:r.url.endswith('/local')) as resp:
            p.locator('[data-local^="'+key+'"]').first.click()
        assert resp.value.ok,(key,resp.value.status)
        p.wait_for_timeout(350)
    try:
        p.locator('.hero').first.wait_for()
        p.wait_for_timeout(600)
        p.goto(url+'#/market/workers')
        p.locator('.panda').wait_for()
        if p.locator('[data-local="hire"]').count():
            click('hire')
            click('test')
            click('request')
            p.goto(url+'#/decisions')
            p.locator('[data-local="scope"]').first.click()
            click('approve')
        p.goto(url+'#/market/workers')
        p.locator('.panda').wait_for()
        p.screenshot(path=out/'market.png')
        if p.locator('[data-local="pandaHire"]').count():
            p.locator('[data-local="pandaHire"]').click()
            click('pandaOn')
        for scenario,phrase in [('gap','창고 3개'),('budget','남는 부족분 1개'),('ready','남는 부족분 0개'),('excess','상한 초과')]:
            p.goto(url+'#/home')
            click('scenario:'+scenario)
            p.locator('dialog .stockline').first.wait_for()
            p.locator('dialog [data-action="close"]').click()
            p.goto(url+'#/decisions')
            p.locator('#app .stockline').first.wait_for()
            assert phrase in p.locator('#app').inner_text(),phrase
            p.screenshot(path=out/(scenario+'.png'),full_page=True)
            if scenario=='budget':
                click('approveDraft')
                p.goto(url+'#/work')
                p.get_by_text('내부 승인 · 실제 발주 0건').first.wait_for()
                p.set_viewport_size({'width':390,'height':860})
            if scenario=='ready':
                assert p.locator('[data-local^="approveDraft"]').count()==1
                assert p.locator('body').evaluate('e=>e.scrollWidth')<=390
            print('PASS',scenario)
        p.reload()
        p.locator('#app .stockline').first.wait_for()
        p.locator('[data-action="company"]').click()
        click('logout')
        assert not errors,errors
    except Exception:
        print(errors,p.locator('body').inner_text()[:450])
        raise
    finally:b.close()
