"""Run against an isolated office 2 provisioned for QA, never the owner."""
from playwright.sync_api import sync_playwright
import issue
import requests
url="https://smax-square.pages.dev/"
api='https://smax-square-moa.godls5898.workers.dev/local'
assert requests.post(api,json={'action':'state'},timeout=15).status_code==401
key=issue.issue(2)
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='msedge')
 p=b.new_page(viewport={'width':1366,'height':900})
 p.set_default_timeout(9000)
 errors=[]
 p.on("pageerror",lambda err:errors.append(str(err)))
 p.on('response',lambda r:print('status',r.status) if r.status>=400 else None)
 assert p.goto(url).status==200
 p.locator("#owner").fill(key)
 p.locator('#login button').click()
 try:p.locator('.dawn').first.wait_for()
 except Exception:
  print(errors,p.locator('body').inner_text()[:240])
  raise
 assert requests.post(api,json={},headers={'X-Smax':key},timeout=10).status_code==401
 print('PASS login and rejected reuse')
 p.locator('[data-local="plan"]').first.click()
 p.locator('#kind').select_option('daily')
 assert p.locator('#dailyHelp').is_visible()
 p.locator('dialog [data-action="close"]').click()
 p.locator('a[href="#/work"]').first.click()
 p.get_by_text('예약 일정 · 한국 시간').wait_for()
 print(p.locator('#app').inner_text()[:280])
 p.set_viewport_size({'width':360,'height':800})
 assert p.locator('body').evaluate('(e)=>e.scrollWidth')<=360
 p.locator('[data-action="company"]').first.click()
 p.locator('[data-local="logout"]').click()
 p.locator('#login').wait_for()
 assert not errors,errors
 print("PASS mobile, plan, logout")
 b.close()
