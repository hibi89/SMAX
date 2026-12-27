"""Browser acceptance on the real loopback app. Outputs only to an explicit test directory."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit
import argparse
import json

from playwright.sync_api import expect, sync_playwright

import policy
import studio


def act(p, key):
    return p.locator('[data-do="'+key+'"]').first


def check_shape(p):
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),p.viewport_size
    spills=p.evaluate("""() => [...document.querySelectorAll('button,a,h1,h2,input,small,dd,summary,form')]
        .filter(e=>e.clientWidth>0 && e.scrollWidth>e.clientWidth+2)
        .map(e=>[e.tagName,e.className,e.scrollWidth,e.clientWidth])""")
    assert not spills,spills[:4]


def navigate(p,route):
    el=p.locator('nav a[href="#/'+route+'"]')
    if not el.is_visible():
        p.locator('#menu').click()
    el.click()
    expect(el).to_have_attribute('aria-current','page')


def capture(p,out,name):
    check_shape(p)
    p.screenshot(path=str(out/(name+'.png')),full_page=not p.locator('#modal').is_visible(),animations='disabled')


def core(p,out):
    act(p,'draft').wait_for()
    for key in ('draft','simulate:1','request:1','review:1','approve:1','sample:base'):
        act(p,key).click()
    expect(p.locator('#detail')).to_contain_text('+120,000원')
    expect(p.locator('#detail')).to_contain_text('RT1')
    with p.expect_download() as d:
        act(p,'export').click()
    assert json.loads(d.value.path().read_bytes())['lines'][0]['difference']==120000
    p.keyboard.press('Escape')
    navigate(p,'home')
    expect(p.locator('h1')).to_contain_text('1건')
    capture(p,out,'home')
    p.keyboard.press('Control+k')
    p.locator('#find').fill('P100')
    p.keyboard.press('Enter')
    p.locator('#hits button').first.click()
    expect(p.locator('#detail')).to_contain_text('I11')
    act(p,'follow:1:1').click()
    expect(p.locator('.stat.teal')).to_contain_text('전체 사건 1건')
    expect(p.locator('.stat').nth(2).locator('strong')).to_have_text('1건')
    expect(p.locator('.orange strong')).to_have_text('0건')
    navigate(p,'work')
    p.locator('#capacity summary').click()
    expect(p.locator('#capacity')).to_contain_text('용량 부족 · 로컬 유지')
    expect(p.locator('#capacity')).to_contain_text('외부 전송 0건 · 전송 대기 0건')
    check_shape(p)
    capture(p,out,'capacity')
    act(p,'sample:credit').click()
    expect(p.locator('#modal h2')).to_have_text('0원')
    p.keyboard.press('Escape')
    act(p,'trace:2').click()
    expect(p.locator('#detail')).to_contain_text('VERIFIED')
    capture(p,out,'timeline')
    p.keyboard.press('Escape')
    expect(act(p,'trace:2')).to_be_focused()
    act(p,'sample:base').click()
    expect(p.locator('#modal h2')).to_contain_text('120,000원')
    p.keyboard.press('Escape')
    navigate(p,'decisions')
    act(p,'case:1').click()
    expect(p.locator('#detail')).to_contain_text('사건 재개')
    capture(p,out,'reopened')
    p.keyboard.press('Escape')
    navigate(p,'people')
    act(p,'pause:1').click()
    expect(act(p,'resume:1')).to_be_enabled()
    expect(act(p,'sample:base')).to_be_disabled()
    act(p,'resume:1').click()
    expect(act(p,'sample:base')).to_be_enabled()


def industry_checks(p,out):
    navigate(p,'work')
    p.locator('.rail a[href="#/work/industry"]').click()
    for key,label in [('short','96,000원'),('budget','120,000원'),('no_stock','실사표'),
                      ('unproven','홍보 문구를 보류'),('double','R1 ↔ R2'),
                      ('missing','수신한 지점'),('conflict','거래처가 다릅니다'),
                      ('unknown','F2'),('field','I2 · unit')]:
        act(p,'checkTrade:'+key).click()
        expect(p.locator('#detail')).to_contain_text(label)
        expect(p.locator('#detail')).to_contain_text('외부 실행 0건')
        p.locator('#detail summary').click()
        expect(p.locator('#detail pre')).to_contain_text('"id"')
        check_shape(p)
        if key=='budget':
            capture(p,out,'stock-budget')
        p.keyboard.press('Escape')
        expect(act(p,'checkTrade:'+key)).to_be_focused()
    act(p,'checkTrade:short').click()
    expect(p.locator('#notice')).to_contain_text('같은 합성 입력')
    p.keyboard.press('Escape')
    expect(p.locator('[data-do^="readTrade:"]')).to_have_count(9)
    capture(p,out,'industry')


def team_checks(p,out):
    navigate(p,'lab/practice')
    p.locator('.rail a[href="#/lab/teams"]').click()
    act(p,'teamStart:OVER').click()
    detail=p.locator('#teamDetail')
    expect(detail).to_contain_text('120,000원')
    expect(detail).to_contain_text('1개 부족')
    act(p,'teamReview').click()
    expect(detail).to_contain_text('근거 확인 완료')
    act(p,'teamChange:NEW_RECEIPT').click()
    expect(detail).to_contain_text('확인 무효')
    expect(detail).to_contain_text('실행 4 · 재사용 1')
    expect(detail).to_contain_text('96,000원')
    act(p,'teamPool:CONFLICT').click()
    expect(p.locator('#app')).to_contain_text('168,000원 / 100,000원')
    capture(p,out,'team')
    act(p,'teamHistory:1:1').click()
    expect(detail).to_contain_text('과거 기록')
    expect(act(p,'teamReview')).to_have_count(0)
    act(p,'teamHistory:1:2').click()
    act(p,'teamChange:PRICE').click()
    expect(detail).to_contain_text('다음 변경은 재계산 없이')
    act(p,'teamChange:ONE_MORE').click()
    expect(detail).to_contain_text('미반영된 변경')
    p.reload()
    expect(detail).to_contain_text('미반영된 변경')
    act(p,'teamStart:PAUSED').click()
    expect(detail).to_contain_text('루키 · 대체 권한 없음')
    act(p,'teamStart:UNKNOWN').click()
    expect(detail).to_contain_text('자료가 없어')
    for w in (360,390,768,1366,1920):
        p.set_viewport_size(dict(width=w,height=900))
        check_shape(p)
    p.set_viewport_size(dict(width=1440,height=1000))


def market_checks(p,out):
    navigate(p,'market/workers')
    act(p,'tryPreview:il.matchdesk.reconcile').click()
    expect(p.locator('#detail')).to_contain_text('LOST_RETURN')
    expect(p.locator('#detail .datum')).to_have_count(6)
    p.keyboard.press('Escape')
    p.locator('.rail a[href="#/market/proof"]').click()
    act(p,'inspect:il.matchdesk.reconcile').click()
    expect(p.locator('#detail')).to_contain_text('미부여')
    p.keyboard.press('Escape')
    p.locator('.rail a[href="#/market/parts"]').click()
    expect(p.locator('#app')).to_contain_text('검산 구성 요소')
    p.locator('.rail a[href="#/market/updates"]').click()
    act(p,'marketRefresh:valid').click()
    expect(p.locator('#app')).to_contain_text('명세 검사 완료')
    act(p,'marketRefresh:paid').click()
    expect(p.locator('#app')).to_contain_text('COST_OR_LIMIT')
    p.go_back()
    expect(p.locator('#app')).to_contain_text('lab.normalize@1')
    p.locator('.rail a[href="#/market/workers"]').click()
    expect(act(p,'adopt:lab.settlement@1')).to_be_disabled()
    capture(p,out,'market')


def improvement(p,out):
    p.goto(p.url.split('#')[0]+'#/lab/improve')
    act(p,'discover').click()
    act(p,'evaluate:1').click()
    expect(p.locator('.compare')).to_contain_text('140 / 180')
    capture(p,out,'candidate')
    act(p,'adoptRule:1').click()
    act(p,'monitor:1').click()
    expect(p.locator('#detail')).to_contain_text('후속 시험')
    act(p,'drill:1').click()
    expect(p.locator('#detail')).to_contain_text('직전 정책으로 복귀')
    capture(p,out,'restored')
    p.keyboard.press('Escape')
    expect(p.locator('.tiles')).to_contain_text('25건')


def reports_and_practice(p,out):
    navigate(p,'reports')
    act(p,'source:missing').click()
    expect(p.locator('#app')).to_contain_text('자료 미수신 · 합계 미확인')
    act(p,'closeView').click()
    for key,value in [('manual','40'),('prepare','10'),('review','15'),('repair','20')]:
        p.locator('#time-'+key).fill(value)
    act(p,'makeClose').click()
    expect(p.locator('#detail')).to_contain_text('-5분')
    expect(p.locator('#detail')).to_contain_text('일부 누락')
    with p.expect_download() as data:
        act(p,'downloadClose:1').click()
    stored=json.loads(data.value.path().read_bytes())
    assert data.value.suggested_filename=='SMAX-close-1.json'
    assert stored.pop('id')==1
    assert stored.pop('digest')==policy.digest(stored)
    assert stored['partial'] is True and stored['minutes']['net']==-5
    assert stored['branch']['total_krw'] is None
    p.keyboard.press('Escape')
    capture(p,out,'weekly')
    navigate(p,'lab/practice')
    expect(p.locator('#app')).not_to_contain_text('감액 C1이 원청구')
    act(p,'submitLesson').click()
    expect(p.locator('#detail')).to_contain_text('감액 C1')
    p.keyboard.press('Escape')
    act(p,'lesson:2').click()
    expect(p.locator('[data-do="lesson:2"]')).to_have_class('primary')
    p.locator('#reason').select_option('lost')
    act(p,'submitLesson').click()
    expect(p.locator('#heading')).to_have_text('정답입니다')
    p.locator('#modal [data-do="copyLesson:2"]').click()
    expect(p.locator('#create input[name=title]')).to_have_value('정산 검토 담당자')
    assert not p.locator('#create input[type=checkbox]').is_checked()
    expect(p.locator('#context')).to_contain_text('업무 가능')
    # Exercise the actual form and leave the 48-character name on screen for
    # the complete viewport and zoom sweep. No automatic approval follows.
    long_title='정산담당자합성실험용직원'*2+'123456789012345678901234'
    assert len(long_title)==48
    p.locator('#create input[name=title]').fill(long_title)
    box=p.locator('#create input[name=confirmation]')
    box.focus()
    p.keyboard.press('Space')
    p.keyboard.press('Tab')
    expect(p.locator('#create button')).to_be_focused()
    p.keyboard.press('Enter')
    expect(p.get_by_role('heading',name=long_title)).to_have_count(1)


def full_widths(p,out):
    for w in (360,390,768,1366,1920):
        p.set_viewport_size(dict(width=w,height=900))
        for route in ('people','work','decisions','market/workers','lab/practice','reports','home'):
            navigate(p,route)
            check_shape(p)
            if route=='work':
                p.locator('.rail a[href="#/work/industry"]').click()
                expect(act(p,'checkTrade:budget')).to_be_visible()
                check_shape(p)
        if w in (390,768):
            capture(p,out,'home-'+str(w))
    p.set_viewport_size(dict(width=1366,height=900))
    # DOM zoom and a second, constrained CSS viewport. Not a physical OS magnifier.
    p.evaluate("document.documentElement.style.zoom='2'")
    for route in ('people','work','decisions','market/workers','lab/practice','reports','home'):
        navigate(p,route)
        check_shape(p)
    p.evaluate("document.documentElement.style.zoom=''")
    p.set_viewport_size(dict(width=683,height=450))
    for route in ('people','work','decisions','market/workers','lab/practice','reports','home'):
        navigate(p,route)
        check_shape(p)


def switch(p,folder):
    p.locator('[data-action=company]').click()
    act(p,'switch:south').click()
    expect(p.locator('#context')).to_contain_text('여름 문구')
    expect(p.locator('.stat').first.locator('strong')).to_have_text('0건')
    for word in ('P100','RT1','I11','한빛 공방'):
        assert word not in p.locator('body').inner_text()
    p.reload()
    expect(p.locator('#context')).to_contain_text('여름 문구')
    path=folder.parent/'practice-demo.sqlite3'
    assert not path.exists()
    with path.open('xb') as f:
        f.write(b'SYNTHETIC BROKEN PRACTICE')
    navigate(p,'lab/practice')
    expect(p.locator('#app h1')).to_have_text('화면을 열지 못했어요')
    expect(p.locator('#notice')).to_be_visible()
    assert 'P100' not in p.locator('body').inner_text()
    navigate(p,'home')
    expect(p.locator('.stat').first.locator('strong')).to_have_text('0건')
    expect(p.locator('#notice')).to_be_hidden()
    assert path.read_bytes()==b'SYNTHETIC BROKEN PRACTICE'
    p.locator('[data-action=company]').click()
    act(p,'switch:north').click()
    expect(p.locator('#context')).to_contain_text('한빛 공방')
    expect(p.locator('.stat').first.locator('strong')).to_have_text('3건')


def check(out):
    out.mkdir(exist_ok=True,parents=True)
    errors=[]
    external=[]
    with TemporaryDirectory() as tmp,sync_playwright() as pw:
        portal,http,url=studio.start(Path(tmp))
        origin=urlsplit(url).netloc
        thread=Thread(target=http.serve_forever,daemon=True)
        thread.start()
        try:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            try:
                p=browser.new_page(viewport=dict(width=1440,height=1000),locale='ko-KR')
                p.set_default_timeout(6000)
                p.on('pageerror',lambda e:errors.append(type(e).__name__))
                def guard(route):
                    if urlsplit(route.request.url).netloc!=origin:
                        external.append(route.request.resource_type)
                        route.abort()
                    else:
                        route.continue_()
                p.route('**/*',guard)
                p.goto(url)
                p.locator('h1').wait_for()
                navigate(p,'people')
                core(p,out)
                industry_checks(p,out)
                switch(p,portal.folders['south'])
                improvement(p,out)
                market_checks(p,out)
                team_checks(p,out)
                reports_and_practice(p,out)
                full_widths(p,out)
                assert not errors and not external,(errors,external)
                print(json.dumps(dict(edge=browser.version,widths=[360,390,768,1366,1920],
                         pages=7,errors=len(errors),external=len(external),exports_verified=2)))
            finally:
                browser.close()
        finally:
            http.shutdown()
            http.server_close()
            thread.join(timeout=5)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    check(parser.parse_args().output)
