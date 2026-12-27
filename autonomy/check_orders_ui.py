"""Offline smoke check using a disposable SMAX workspace and synthetic amounts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import orderdesk,orders
from playwright.sync_api import sync_playwright,expect

with TemporaryDirectory() as tmp, sync_playwright() as pw:
    root=Path(tmp)
    box=orders.folders(root)[1]
    server,url,close=orderdesk.start(root,0.25)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    browser=pw.chromium.launch(channel='msedge',headless=True)
    try:
        expect.set_options(timeout=11000)
        page=browser.new_page()
        page.set_default_timeout(11000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:errors.append('external') if not r.url.startswith('http://127.0.0.1:') else None)
        page.goto(url)
        panel=page.locator('#order-inbox')
        expect(panel).to_contain_text('첫 주문 자료')
        assert page.request.post(url.split('#')[0]+'local',data={'action':'orders.status'}).status==403
        def drop(name,x):
            p=box/'temp'
            p.write_text(orders.encode(x),'utf8')
            p.replace(box/(name+'.ready.json'))
        drop('one',dict(orders.EXAMPLE,orders=orders.EXAMPLE['orders'][:1]))
        expect(panel).to_contain_text('-9,000원')
        for w in [1280,390,320]:
            page.set_viewport_size(dict(width=w,height=850))
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),w
            panel.locator('[data-order]').first.click()
            expect(page.locator('#detail')).to_contain_text('0003')
            page.keyboard.press('Escape')
        drop('two',dict(orders.EXAMPLE,revision=2,retry_key='demo-02'))
        expect(panel).to_contain_text('보류 0건')
        expect(panel).to_contain_text('24,000원')
        page.evaluate("location.hash='#/decisions'")
        expect(panel).to_contain_text('24,000원')
        for i in range(14):
            orders.execute(root,dict(orders.EXAMPLE,batch=f'hold{i}',retry_key=f'test{i}',orders=orders.EXAMPLE['orders'][:1]))
        expect(panel.locator('[data-pending-all]')).to_contain_text('14건')
        panel.locator('[data-pending-all]').click()
        expect(page.locator('#order-position')).to_contain_text('1–10 / 14')
        orders.execute(root,dict(orders.EXAMPLE,batch='hold12',revision=2,retry_key='fix12'))
        page.click('#order-next')
        expect(page.locator('#order-position')).to_contain_text('11–14 / 14')
        expect(page.locator('#detail details')).to_have_count(4)
        expect(page.locator('#detail')).to_contain_text('hold12')
        page.click('#order-prev')
        expect(page.locator('#order-position')).to_contain_text('1–10 / 14')
        page.keyboard.press('Escape')
        panel.locator('[data-pending-all]').click()
        expect(page.locator('#order-position')).to_contain_text('1–10 / 13')
        assert not errors,errors
        print('PASS auto intake, evidence, correction, 3 widths, decisions, no outbound requests, unauthenticated POST denied')
    finally:
        browser.close()
        server.shutdown()
        close()
