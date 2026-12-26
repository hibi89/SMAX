from playwright.sync_api import sync_playwright
from pathlib import Path
import sys
with sync_playwright() as pw:
    b=pw.chromium.launch(channel="msedge")
    for width,height in [(1440,940),(390,844),(320,640)]:
        p=b.new_page(viewport=dict(width=width,height=height),offline=True)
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
        p.locator(".choices button").first.click()
        assert p.locator(".amount").inner_text()=="0원"
        p.locator(".hero .buttons button").last.click()
        assert p.locator("dialog").is_visible()
        p.keyboard.press("Escape")
        p.get_by_text("처음으로").click()
        assert p.locator(".amount").inner_text()=="+120,000원"
        assert not errors,errors
        print(width,"OK")
        p.close()
    b.close()
