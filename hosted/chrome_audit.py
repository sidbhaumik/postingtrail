"""Read-only Chrome rehearsal. Keep all screenshots outside version control."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit
import requests
from databricks.sdk import WorkspaceClient
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser()
group=parser.add_mutually_exclusive_group(required=True)
group.add_argument('--profile')
group.add_argument('--local',action='store_true')
parser.add_argument('--staged',type=Path)
parser.add_argument('--label',default='live',choices=['before','after','live'])
args=parser.parse_args()
w=None if args.local else WorkspaceClient(profile=args.profile)
base='http://127.0.0.1:8765' if args.local else w.apps.get('reconiq').url.rstrip('/')
assert args.local or base.startswith('https://reconiq-') and base.endswith('.databricksapps.com')
output=Path('prototype/.knowledge/audit')/args.label
output.mkdir(parents=True,exist_ok=True)
session=requests.Session()
errors=[]


def route(r):
    q=r.request
    path=urlsplit(q.url).path
    if not q.url.startswith(base+'/') or path=='/favicon.ico':
        return r.abort()
    if q.method=='POST':
        op=q.post_data_json.get('op')
        if path not in ['/api/engine','/api/executive','/api/scale','/api/quality','/api/archive','/api/cases'] or op not in (None,'list','detail','summary','rules','lab'):
            return r.abort()
        if path=='/api/quality' and q.post_data_json.get('action') not in (None,'report'):
            return r.abort()
    elif q.method!='GET':
        return r.abort()
    if args.staged and (path=='/' or path.endswith('.js')):
        asset=args.staged/(Path(path).name or 'index.html')
        return r.fulfill(body=asset.read_bytes(),content_type='text/html; charset=utf-8' if path=='/' else 'application/javascript; charset=utf-8')
    res=session.request(q.method,base+path,headers={**w.config.authenticate(),'Content-Type':'application/json'},
                        data=q.post_data_buffer,allow_redirects=False,timeout=180)
    if not res.ok or res.is_redirect:
        errors.append((path,res.status_code))
    r.fulfill(status=res.status_code,body=res.content,content_type=res.headers.get('Content-Type',''))


def capture(name):
    page.wait_for_load_state('networkidle')
    for width,height in ((1440,900),(1024,768),(390,844)):
        page.set_viewport_size(dict(width=width,height=height))
        page.evaluate('window.scrollTo(0,0)')
        issues=page.evaluate("""() => {
          const root=document.documentElement, flags=[]
          if(root.scrollWidth>innerWidth+1)flags.push('overflow '+(root.scrollWidth-innerWidth))
          const h=document.querySelector('article h1')
          if(h&&h.getBoundingClientRect().top>innerHeight*.45)flags.push('heading '+Math.round(h.getBoundingClientRect().top))
          const visible=s=>[...document.querySelectorAll(s)].filter(e=>e.getClientRects().length)
          if(visible('#archiveFilters input').some(e=>e.clientWidth<150))flags.push('narrow history filter')
          const clipped=visible('.stats b,button,input,select').filter(e=>e.scrollWidth>e.clientWidth+3)
          if(clipped.length)flags.push('clipped '+clipped.map(e=>e.tagName+' '+e.className+' '+e.scrollWidth+'/'+e.clientWidth).join(','))
          if(innerWidth>760&&document.querySelector('aside details')?.getBoundingClientRect().bottom>innerHeight)flags.push('navigation below fold')
          const unnamed=visible('input,select,textarea').filter(e=>!e.labels?.length&&!e.getAttribute('aria-label')&&!e.getAttribute('aria-labelledby'))
          if(unnamed.length)flags.push('unnamed '+unnamed.length)
          return flags
        }""")
        if issues:
            print(name,width,issues,flush=True)
        if issues:
            errors.append((name,width,issues))

        page.screenshot(path=output/f'{width}-{name}.jpg',type='jpeg',quality=76)
    page.set_viewport_size(dict(width=1440,height=900))


with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True)
    print('Chrome',browser.version,flush=True)
    page=browser.new_page(viewport=dict(width=1440,height=900),service_workers='block')
    page.set_default_timeout(30000)
    page.on('pageerror',lambda e:errors.append(str(e)[:120]))
    def mobile():
        page.set_viewport_size(dict(width=390,height=844))
        menu=page.locator('#workspaceMenu')
        menu.click()
        page.locator('aside button').first.press('Escape')
        assert not page.locator('aside').is_visible()
        menu.click()
        if not page.locator('aside details[open]').count():
            page.locator('aside summary').click()
        page.locator('aside').get_by_role('button',name='Data health',exact=True).click()
        page.get_by_text('Posting delivery controls',exact=True).wait_for(timeout=180000)
        assert not page.locator('aside').is_visible()
        page.set_viewport_size(dict(width=1440,height=900))
    if args.local:
        page.goto(base+'/#knowledge')
        page.get_by_text('Policy library',exact=True).first.wait_for()
        for label in ['Library','Ingestion','Semantic search','Evaluation']:
            page.locator('article').get_by_role('button',name=label,exact=True).click()
            capture('local-'+label.split()[0])
        page.locator('aside details:not([open]) summary').click() if page.locator('aside details:not([open])').count() else None
        page.locator('aside').get_by_role('button',name='Access & audit').click()
        capture('local-access')
        browser.close()
        print('Local issues',errors)
        raise SystemExit(bool(errors))
    page.route('**/*',route)
    page.goto(base+'/#access',timeout=150000)
    def click(label):
        page.get_by_role('button',name=label,exact=True).first.click()
    def nav(label):
        target=page.locator('aside').get_by_role('button',name=label,exact=True)
        if not target.is_visible():
            page.locator('aside summary').click()
        page.locator('aside').get_by_role('button',name=label,exact=True).click()
    try:
        capture('access')
        for label in ['Overview','Reconciliation','Transactions','Exceptions','Transaction 360°','Copilot','Data health','Fraud intelligence','Investigation agent','Engine 2.0']:
            nav(label)
            capture(label.split()[0])
        click('Settlement intelligence')
        page.get_by_label('Settlement scenario').select_option('stress')
        capture('settlement')
        nav('Cases')
        capture('cases')
        click('Workflow policies')
        capture('policies')
        nav('Cases')
        click('Simulation lab')
        capture('lab')
        nav('Cases')
        page.get_by_label('Case filter').select_option('Closed')
        click('TXN-104831')
        capture('audit')
        for label in ['Executive','Data platform','90-day history']:
            nav(label)
            capture(label.replace(' ','-'))
        click('Executive trends')
        capture('trends')
        nav('AI quality & governance')
        capture('quality')
        for label in ['Benchmark','Calibration','Review queue','Overview']:
            page.locator('article').get_by_role('button',name=label,exact=True).first.click()
            capture('ai-'+label.split()[0])
        click('Response performance & feedback →')
        capture('metrics')
        mobile()
    finally:
        print('Issues',errors,flush=True)
        browser.close()
if errors:
    raise SystemExit(1)
