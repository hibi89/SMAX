"""A22 and A37. Test native Edge tab zoom in a disposable, synthetic profile.

The temporary local extension has no host, storage or network permissions.
It supplies only chrome.tabs.getZoom and setZoom on its single active tab.
"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit
from zipfile import ZipFile
import argparse
import json
import subprocess
import sys

from playwright.sync_api import sync_playwright

HERE=Path(__file__).resolve().parent
PREVIOUS='c1d93d9ae702de2b5e7e352f155b5daeda901f71'
PAGES=('home','decisions','people','work','market/workers','lab/practice','reports')
WIDTHS=(360,390,768,1366,1920)
TO_ZOOM="""async level=>{
 const tabs=await chrome.tabs.query({active:true});
 if(tabs.length!==1) throw Error('Expected one tab');
 await chrome.tabs.setZoom(tabs[0].id,level);
 return chrome.tabs.getZoom(tabs[0].id)
}"""
GEOMETRY="""() => {
 const issue=new Set();
 const name=e=>e.id||e.classList[0]||e.tagName;
 const boxes=(selector)=>[...document.querySelectorAll(selector)].filter(e=>e.getClientRects().length);
 const modal=document.querySelector('dialog[open]');
 if(document.documentElement.scrollWidth>innerWidth+1)issue.add('window')
 const targets=modal?'dialog[open],dialog[open] *':
  '.brand,.tools,.bar,nav.open,nav.open a,.row,.actions,.stat,.box,.context,.cover,button,a,h1,h2,input,small,dd,summary,form';
 for(const e of boxes(targets)){
  if(['INPUT','TEXTAREA','SVG','PATH'].includes(e.tagName))continue;
  if(e.clientWidth&&e.scrollWidth>e.clientWidth+2)issue.add('scroll '+name(e))
  const b=e.getBoundingClientRect()
  if(b.left<-1||b.right>innerWidth+1)issue.add('clip '+name(e))
 }
 for(const group of boxes('.bar,.row,.actions,.tools,.tiles,.cols,nav.open')){
  const rects=[...group.children].filter(x=>x.getClientRects().length).map(x=>x.getBoundingClientRect())
  for(let i=0;i<rects.length;i++) for(const r of rects.slice(i+1)){
   if(Math.min(r.right,rects[i].right)-Math.max(r.left,rects[i].left)>1&&
      Math.min(r.bottom,rects[i].bottom)-Math.max(r.top,rects[i].top)>1)
       issue.add('overlap '+name(group))
  }
 }
 return {px:innerWidth,dpr:devicePixelRatio,issues:[...issue].sort()}
}"""


def open_source(prior,tmp):
    if not prior:
        sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip()
        if subprocess.check_output(['git','diff','HEAD','--name-only','--','.'],cwd=HERE):
            raise ValueError('Use a committed source tree')
        return sha,HERE
    data=subprocess.check_output(['git','archive','--format=zip',PREVIOUS,'--',
                                  'autonomy','docs/autonomy/examples'],cwd=HERE.parent,timeout=30)
    with ZipFile(BytesIO(data)) as archive:
        for name in archive.namelist():
            if not name.endswith(('.py','.js','.css','.html','.json')):
                continue
            dest=tmp/name
            if tmp not in dest.resolve().parents:
                raise ValueError('Unexpected source path')
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(archive.read(name))
    return PREVIOUS,tmp/'autonomy'


def new_profile(pw,root):
    ext=root/'zoom'
    ext.mkdir()
    (ext/'manifest.json').write_text(json.dumps(dict(manifest_version=3,name='SMAX Zoom Test',
                     version='1.0',background=dict(service_worker='test.js'))),encoding='utf8')
    (ext/'test.js').write_text('chrome.runtime.onInstalled.addListener(()=>{})',encoding='utf8')
    return pw.chromium.launch_persistent_context(str(root/'test-profile'),channel='msedge',
             headless=True,viewport=dict(width=1366,height=900),device_scale_factor=1,
             locale='ko-KR',args=['--disable-extensions-except='+str(ext),'--load-extension='+str(ext),
                                   '--no-first-run','--disable-background-networking'])


def view(p,route):
    href='#/'+route
    if p.evaluate('location.hash')!=href:
        p.evaluate('url=>{location.hash=url}',href)
    p.wait_for_function("""href=>location.hash===href &&
        document.querySelector('nav [aria-current=page]')?.getAttribute('href')===href &&
        document.querySelector('#app')?.getAttribute('aria-busy')==='false' &&
        document.querySelector('h1')""",arg=href)
    if '열지 못' in p.locator('h1').inner_text():
        raise AssertionError('Route unavailable')
    p.evaluate('window.scrollTo(0,0)')


def keyboard(p):
    issues=[]
    menu=p.locator('#menu')
    if menu.is_visible():
        menu.focus()
        p.keyboard.press('Enter')
        p.locator('nav.open').wait_for()
        if not p.evaluate("document.activeElement.matches('nav a')"):
            issues.append('menu-entry')
        p.keyboard.press('Escape')
        if not menu.evaluate('e=>e===document.activeElement'):
            issues.append('menu-return')
    p.locator('.brand').focus()
    p.keyboard.press('Control+k')
    p.locator('#find').wait_for()
    if not p.evaluate("document.activeElement.id==='find'"):
        issues.append('search-entry')
    p.keyboard.type('P100')
    p.keyboard.press('Enter')
    p.locator('#hits button').first.wait_for()
    for _ in range(8):
        p.keyboard.press('Tab')
        if p.evaluate("document.activeElement.matches('#hits button')"):
            break
    else:
        raise AssertionError('Keyboard could not reach the case')
    p.keyboard.press('Enter')
    p.wait_for_function("()=>document.querySelector('#detail').innerText.includes('RT1')")
    issues+=p.evaluate(GEOMETRY)['issues']
    if 'I11' not in p.locator('#detail').inner_text():
        issues.append('invoice')
    p.keyboard.press('Escape')
    p.wait_for_function("()=>!document.querySelector('#modal').open")
    p.evaluate('()=>new Promise(requestAnimationFrame)')
    if not p.evaluate("document.activeElement.matches('.brand')"):
        issues.append('search-return')
    return sorted(set(issues))

def test(pw,root,out,version):
    # Only the selected fixed tree is on the front of sys.path.
    import studio
    from test_office import Client
    portal,http,url=studio.start(root/'lab')
    owner=Client(portal,portal.initial)
    owner.activate()
    owner.run()
    owner.call('draft',0,source='custom',title='합성경리9999'*6,goal='정산 차이 검토',confirmation=True)
    origin=urlsplit(url).netloc
    thread=Thread(target=http.serve_forever,daemon=True)
    thread.start()
    errors=[]
    external=[]
    rows=[]
    def guard(route):
        if urlsplit(route.request.url).netloc!=origin:
            external.append(route.request.resource_type)
            route.abort()
        else:
            route.continue_()
    try:
        with new_profile(pw,root) as context:
            p=context.pages[0]
            p.set_default_timeout(7500)
            p.on('pageerror',lambda exc:errors.append(type(exc).__name__))
            p.route('**/*',guard)
            p.goto(url)
            p.locator('h1').wait_for()
            worker=(context.service_workers[0] if context.service_workers
                    else context.wait_for_event('serviceworker',timeout=6000))
            for factor in (1,2):
                if worker.evaluate(TO_ZOOM,factor)!=factor:
                    raise AssertionError('Native zoom mismatch')
                p.wait_for_function('x=>devicePixelRatio===x',arg=factor)
                for width in WIDTHS:
                    p.set_viewport_size(dict(width=width,height=900))
                    p.wait_for_function('w=>innerWidth===w',arg=width//factor)
                    for route in PAGES:
                        view(p,route)
                        shape=p.evaluate(GEOMETRY)
                        if shape['px']*factor!=width or shape['dpr']!=factor:
                            raise AssertionError('Unexpected viewport')
                        if route=='people' and '합성경리9999'*6 not in p.locator('#app').inner_text():
                            raise AssertionError('Long label missing')
                        rows.append(dict(width=width,zoom=factor,view=route,**shape))
                        if (width==360 and route in ('home','people','work')) or (width==1366 and route=='home'):
                            p.screenshot(path=str(out/(route+'-'+str(width)+'-'+str(factor)+'.png')))
                    view(p,'home')
                    rows.append(dict(width=width,zoom=factor,view='keys',px=width//factor,
                                     dpr=factor,issues=keyboard(p)))
            meta=dict(sha=version,edge=context.browser.version,external=len(external),
                      script_errors=len(errors),views=len(rows),issues=sum(bool(r['issues']) for r in rows))
    finally:
        http.shutdown()
        http.server_close()
        thread.join(timeout=5)
    with (out/'metrics.jsonl').open('x',encoding='utf8',newline='\n') as dest:
        for row in (meta,*rows):
            print(json.dumps(row,ensure_ascii=True,sort_keys=True),file=dest)
    print(json.dumps(meta,sort_keys=True))
    return int(bool(meta['issues'] or external or errors))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('new_directory',type=Path)
    cli.add_argument('--prior',action='store_true')
    args=cli.parse_args()
    with TemporaryDirectory(prefix='smax-zoom-') as tmp,sync_playwright() as pw:
        root=Path(tmp).resolve()
        version,source=open_source(args.prior,root/'source')
        sys.path.insert(0,str(source))
        args.new_directory.mkdir(parents=True,exist_ok=False)
        return test(pw,root,args.new_directory,version)


if __name__=='__main__':
    sys.exit(main())
