"""Edge smoke test in the synthetic workspace only."""
import issue,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
url='https://smax-square.pages.dev/'
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='msedge')
 p=b.new_page(viewport=dict(width=1366,height=960))
 errors=[]
 p.on('pageerror',lambda err:errors.append(str(err)))
 if 'preview' in sys.argv:
  p.route(url,lambda r:r.fulfill(path=issue.root/'dist/index.html',content_type='text/html'))
 p.set_default_timeout(7000)
 try:
  p.goto(url)
  assert p.locator('.brief').count()==0
  p.locator('#owner').fill(issue.issue(4))
  p.locator('#login button').click()
  p.locator('.brief').wait_for()
  for width in [1366,390,320]:
   p.set_viewport_size(dict(width=width,height=960))
   p.wait_for_timeout(250)
   assert p.locator('body').evaluate('x=>x.scrollWidth')<=width
   p.screenshot(path=out/f'brief-{width}.png')
  print(p.locator('.brief').inner_text()[:480])
  p.locator('.brief [data-local^="briefRow"]').first.click()
  p.locator('#modal .stockline').wait_for()
  p.locator('#modal [data-action=close]').click()
  p.locator('[data-local=demoBrief]').click()
  assert p.locator('[data-local=demoBrief]').get_attribute('aria-pressed')=='true'
  p.locator('[data-local=liveBrief]').click()
  p.locator('.bruns summary').click()
  p.locator('.bruns button').first.click()
  p.locator('dialog .paper').first.wait_for()
  p.locator('#modal [data-action=close]').click()
  p.goto(url+'#/reports')
  p.locator('.brief').wait_for()
  p.locator('[data-action=company]').click()
  p.locator('[data-local=logout]').click()
  p.locator('#login').wait_for()
  assert not errors,errors
  print('PASS')
 finally:
  print(errors)
  b.close()
