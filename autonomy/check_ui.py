from playwright.sync_api import sync_playwright
from pathlib import Path
import sys
with sync_playwright() as pw:
    b=pw.chromium.launch(channel="msedge")
    for width,height in [(1440,940),(390,844),(320,640)]:
        p=b.new_page(viewport=dict(width=width,height=height),offline=True)
        p.set_default_timeout(2200)
        errors=[]
        p.on("pageerror",lambda error:errors.append(str(error)))
        p.goto(Path(sys.argv[1]).resolve().as_uri())
        assert not errors, errors
        for i,mark in enumerate(["+120,000원","해소","증빙 소실","원청구 변경","수신 대기","단위 확인"]):
            p.locator("#pick").select_option(str(i))
            assert mark in p.locator("#report").inner_text()
            assert p.evaluate('document.body.scrollWidth<=innerWidth')
            if i==0:
                p.screenshot(path=str(Path(sys.argv[1]).parent/f"{width}.png"),full_page=True)
                p.locator(".paper button").first.click()
                assert p.locator(".mark").count()==1
                p.keyboard.press("Escape")
        p.locator(".choices button").first.click()
        assert p.locator(".amount").inner_text()=="0원"
        p.locator(".hero .actions button").last.click()
        assert p.locator("dialog").is_visible()
        p.keyboard.press("Escape")
        p.get_by_text("처음으로").click()
        assert p.locator(".amount").inner_text()=="+120,000원"
        def visit(route):
            if width<=1080: p.locator("#menu").click()
            p.locator("nav a[href="+chr(34)+"#/"+route+chr(34)+"]").click()
            p.wait_for_url("**#/"+route)
            assert p.evaluate("document.body.scrollWidth<=innerWidth")
        visit("market/workers")
        p.screenshot(path=str(Path(sys.argv[1]).parent/f"market{width}.png"),full_page=True)
        p.locator(".filter").fill("zzz")
        assert p.locator("#empty").is_visible()
        p.locator(".filter").fill("모아")
        for i in (1,2,3,0):
            p.locator(".tabs a").nth(i).click()
        assert p.locator(".filter").input_value()=="모아"
        p.locator("[data-action=draft]").click()
        p.locator("[data-action=confirm]").click()
        p.locator("[data-action=discard]").click()
        p.locator("[data-action=demo]").click()
        p.locator(".option").nth(2).click()
        p.get_by_text("증빙 소실 · 보류").wait_for()
        for menu in ("decisions","work","people","lab","reports"): visit(menu)
        with p.expect_download() as download:
            p.locator("[data-action=download]").click()
        assert download.value.suggested_filename=="SMAX-LOST_RETURN.json"
        p.keyboard.press("Control+k")
        p.locator("#find").fill("정산")
        p.locator("#hits a").first.click()
        p.locator("#pick").wait_for()
        assert not errors,errors
        print(width,"OK")
        p.close()
    b.close()
