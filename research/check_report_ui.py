"""Check the local report with optional, already-installed Playwright + Edge.

    python -B -X utf8 research/check_report_ui.py new-output-directory

This creates a new directory, builds the report once, then opens that exact file.
"""
import argparse
import json
import math
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence_report


WIDTHS=(180,320,360,390,768,1366,1920)
PAGES=('control','capacity','recovery','office','decisions','method')


def require(ok,why):
    if not ok:
        raise AssertionError(why)


def layout(page,name,width):
    anomalies=page.evaluate("""() => {
        const errors=[]
        if (document.documentElement.scrollWidth>innerWidth+1)errors.push('overflow')
        if (/NaN|undefined|Infinity|null/.test(document.body.innerText))errors.push('number')
        const nodes=Array.from(document.querySelectorAll(
            'nav a,.box,h1,h2,button,td,summary,.mini,.value,.choices,.hero,code'))
        for (const x of nodes){
            const r=x.getBoundingClientRect()
            if(r.width && (r.left< -1||r.right>innerWidth+1||x.scrollWidth>x.clientWidth+2&&x.clientWidth))
                errors.push(x.tagName+' '+x.className+' '+x.innerText.slice(0,30))
        }
        const all=Array.from(document.querySelectorAll('button,nav a,summary')).map(x=>x.getBoundingClientRect())
        for(const [i,r] of all.entries()){
            if (r.width<24||r.height<24)errors.push('target')
            if (all.slice(i+1).some(v=>r.left<v.right-1&&r.right>v.left+1&&r.top<v.bottom-1&&r.bottom>v.top+1))
                errors.push('overlap')
        }
        return errors
    }""")
    require(not anomalies,(name,width,anomalies))


def select(page,key,option):
    btn=page.locator(f'button[data-pref="{key}"][data-option="{option}"]')
    active=btn.get_attribute('aria-pressed')
    btn.click()
    require(btn.get_attribute('aria-pressed')=='true',key)
    require(page.locator(f'button[data-pref="{key}"][aria-pressed=true]').count()==1,key)
    if active!='true':
        require(btn.evaluate('x=>x===document.activeElement'),key+' focus')
        require('선택' in page.locator('#notice').text_content(),key+' announce')


def show(page,name):
    page.locator(f'nav a[href="#{name}"]').click()
    page.wait_for_selector(f'nav a[href="#{name}"][aria-current=page]')
    require(page.locator('h1').count()==1,name+' title')
    require(page.locator('nav [aria-current]').count()==1,name+' selected')


def main(out):
    out.mkdir(parents=True,exist_ok=False)
    target=out/'review.html'
    meta=evidence_report.publish(target)
    data=evidence_report.brief(evidence_report.check_systems.check())
    url=target.resolve().as_uri()
    problems=[]
    foreign=[]
    counts={'pages':0,'timings':0,'capacity':0,'models':0,'keyboard':0}
    with sync_playwright() as browser:
        edge=browser.chromium.launch(channel='msedge',headless=True)
        context=edge.new_context(offline=True,service_workers='block')
        def local(route):
            if route.request.url.split('#')[0].lower()==url.lower():
                route.continue_()
            else:
                foreign.append(route.request.resource_type)
                route.abort()
        context.route('**/*',local)
        page=context.new_page()
        page.set_default_timeout(4800)
        page.on('pageerror',lambda ex:problems.append(str(ex)))
        page.on('console',lambda msg:problems.append(msg.text) if msg.type=='error' else None)
        page.goto(url)
        page.wait_for_selector('h1')
        page.keyboard.press('Tab')
        require(page.locator('.skip').evaluate('x=>x===document.activeElement'),'skip link')
        page.keyboard.press('Enter')
        page.wait_for_function("()=>document.activeElement.id==='content'")
        page.keyboard.press('Tab')
        page.keyboard.press('Space')
        require(page.locator('[data-option="initial"]').get_attribute('aria-pressed')=='true','keyboard selection')
        counts['keyboard']+=1
        for fragment in ('__proto__','constructor','%3Cimg%3E'):
            page.goto(url+'#'+fragment)
            page.wait_for_selector('nav a[href="#control"][aria-current=page]')
            require(page.locator('img').count()==0,'foreign hash')
        page.reload()
        page.wait_for_selector('h1')
        for width in WIDTHS:
            page.set_viewport_size({'width':width,'height':820})
            for name in PAGES:
                show(page,name)
                layout(page,name,width)
                if width in (360,1366):
                    page.evaluate('()=>window.scrollTo(0,0)')
                    page.screenshot(path=out/f'{name}-{width}.png',full_page=True)
                for node in page.locator('details summary').all():
                    node.focus()
                    page.keyboard.press('Enter')
                    require(node.evaluate('x=>x.parentElement.open'),'detail')
                    counts['keyboard']+=1
                layout(page,name,width)
                counts['pages']+=1
        for width in (360,1366):
            page.set_viewport_size({'width':width,'height':850})
            show(page,'control')
            for cycle,records in data['locks'].items():
                select(page,'cycle',cycle)
                for mode in ('scheduled','manual'):
                    select(page,'method',mode)
                    row=next(r for r in records if r['path']==mode and r['case']=='pause' and r['variant']=='new')
                    for rank in ('p50','p95'):
                        select(page,'percent',rank)
                        actual=float(page.locator('#time').text_content().removesuffix('ms').replace(',',''))
                        require(math.isclose(actual,row[rank],abs_tol=.00501),'lock number')
                        layout(page,mode,width)
                        counts['timings']+=1
            show(page,'capacity')
            for row in data['load']:
                if row['variant']!='new':
                    continue
                select(page,'heads',row['employees'])
                select(page,'slots',row['slots'])
                text=page.locator('.value').first.text_content().split('건')[0]
                require(math.isclose(float(text),row['jobs_per_s'],abs_tol=.00501),'capacity number')
                layout(page,'capacity',width)
                counts['capacity']+=1
            show(page,'decisions')
            for case in ('regression','transfer'):
                select(page,'set',case)
                batch=data['device'][case]
                v=batch['scores']['intent']
                text=page.locator('.mini').first.inner_text().replace(' ','')
                require(text==f"{v['correct']}/{batch['n']}",'score')
                require(str(v['missed'])+'/'+str(batch['risk']) in
                        page.locator('tr.chosen').first.inner_text(),'risk')
                layout(page,case,width)
                counts['models']+=1
        result=dict(browser=edge.version,offline=True,widths=WIDTHS,counts=counts,
                    page_errors=len(problems),other_requests=len(foreign),artifact=meta)
        context.close()
        edge.close()
    require(not problems,problems[:3])
    require(not foreign,foreign)
    require(evidence_report.publish(target,True)==meta,'readback')
    (out/'check.json').write_text(json.dumps(result,sort_keys=True)+'\n',encoding='utf8')
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('new_folder',type=Path)
    main(args.parse_args().new_folder)
