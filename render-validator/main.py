import asyncio
import base64
import ipaddress
import re
import socket
import time
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from playwright.async_api import async_playwright
from runtime_limits import bounded_probe
from network_policy import external_asset_request

app=FastAPI()
app.mount('/site',StaticFiles(directory='/previews'),name='site')
lock=asyncio.Lock()
@app.post('/journeys')
async def journeys(payload:dict):
 from journeys import run_journeys
 async with lock:
  return await run_journeys(payload)

VIEWPORTS=[('desktop',1440,1000),('tablet',768,1024),('mobile',390,844),('reflow',320,844),('landscape',844,390)]

async def public_https_asset(url,resource_type,method,cache):
 if not external_asset_request(url,resource_type,method):return False
 parsed=urlsplit(url)
 host=parsed.hostname.rstrip('.').lower()
 if host in cache:return cache[host]
 try:
  address=ipaddress.ip_address(host)
  allowed=address.is_global
 except ValueError:
  try:
   resolved=await asyncio.wait_for(asyncio.to_thread(socket.getaddrinfo,host,443,0, socket.SOCK_STREAM),timeout=5)
   addresses={entry[4][0] for entry in resolved}
   allowed=bool(addresses) and all(ipaddress.ip_address(address).is_global for address in addresses)
  except Exception:allowed=False
 cache[host]=allowed
 return allowed

SNAPSHOT=r"""() => {
 const visible=e=>!!(e.getClientRects().length)&&getComputedStyle(e).visibility!=='hidden';
 const selector=e=>e.id?'#'+CSS.escape(e.id):e.tagName.toLowerCase()+(e.classList.length?'.'+[...e.classList].map(x=>CSS.escape(x)).join('.'):'');
 const describe=e=>({selector:selector(e),text:(e.innerText||e.getAttribute('alt')||'').slice(0,100)});
 const nodes=[...document.querySelectorAll('header *,main *,footer *')].filter(visible);
 const headings=nodes.filter(e=>/^H[123]$/.test(e.tagName)).map(e=>({...describe(e),tag:e.tagName,size:parseFloat(getComputedStyle(e).fontSize)}));
 const paragraphs=nodes.filter(e=>e.tagName==='P'&&e.innerText.trim()).map(e=>({...describe(e),size:parseFloat(getComputedStyle(e).fontSize)}));
 const images=[...document.images].filter(visible).map(e=>({...describe(e),src:e.getAttribute('src'),loaded:e.complete&&e.naturalWidth>0,naturalWidth:e.naturalWidth,naturalHeight:e.naturalHeight,width:e.getBoundingClientRect().width,height:e.getBoundingClientRect().height,fit:getComputedStyle(e).objectFit,identity:!!e.closest('header')}));
 const colors=nodes.slice(0,1500).flatMap(e=>{const c=getComputedStyle(e);return ['color','backgroundColor'].map(k=>({...describe(e),property:k,value:c[k]}))});
 const footer=document.querySelector('footer');
 return {title:document.title,lang:document.documentElement.lang,main:!!document.querySelector('main'),headings,paragraphs,images,colors,footerColor:footer?getComputedStyle(footer).backgroundColor:null,overflow:document.documentElement.scrollWidth>innerWidth+1,documentWidth:document.documentElement.scrollWidth,viewport:innerWidth,links:[...document.querySelectorAll('a[href]')].map(e=>({...describe(e),href:e.getAttribute('href')}))};
}"""
AXE=r"""async () => {const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});let out=[];for(const kind of ['violations','passes','incomplete','inapplicable'])for(const v of r[kind])out.push({kind,id:v.id,tags:v.tags,help:v.help,impact:v.impact,count:v.nodes.length,nodes:v.nodes.slice(0,5).map(n=>({selector:n.target.join(' '),html:n.html.slice(0,500),message:n.failureSummary||'',data:n.any.map(c=>c.data)}))});return out}"""

@app.get('/health')
def health():return {'ready':True}

@app.post('/validate')
async def validate(payload:dict):
 key=payload.get('preview_key','')
 if not re.fullmatch(r'[A-Za-z0-9-]{1,150}',key) or not (Path('/previews')/key).is_dir():raise HTTPException(400,'Invalid preview directory')
 pages=payload.get('pages',[])
 capture_visuals=bool(payload.get('capture_visuals',False))
 allow_external_assets=bool(payload.get('allow_external_assets',False))
 if not pages or len(pages)>500:raise HTTPException(400,'Require 1 to 500 pages')
 for p in pages:
  path=p.get('preview_path','').split('#')[0]
  if not path or path.startswith('/') or '..' in path.split('/') or urlsplit(path).scheme:raise HTTPException(400,'Unsafe preview path')
 async with lock:
  start=time.monotonic();results=[];errors=[]
  async with async_playwright() as pw:
   browser=await pw.chromium.launch(headless=True,args=['--disable-dev-shm-usage','--force-webrtc-ip-handling-policy=disable_non_proxied_udp'])
   try:
    for label,width,height in VIEWPORTS:
     context=await browser.new_context(viewport={'width':width,'height':height},service_workers='block',accept_downloads=False)
     prefix='http://127.0.0.1:9000/site/'+key+'/'
     public_host_cache={}
     async def route_request(route):
      if route.request.url.startswith(prefix) and route.request.method=='GET':await route.continue_()
      elif allow_external_assets and await public_https_asset(route.request.url,route.request.resource_type,route.request.method,public_host_cache):await route.continue_()
      else:await route.abort()
     await context.route('**/*',route_request)
     await context.route_web_socket('**/*',lambda ws:ws.close())
     for item in pages:
      if time.monotonic()-start>480:
       errors.append({'page':item['route'],'viewport':label,'error':'Validation time limit reached'});break
      page=await context.new_page();console=[]
      page.set_default_timeout(5000)
      page.on('pageerror',lambda error:console.append(str(error)[:500]))
      try:
       async with asyncio.timeout(60):
        await page.goto(prefix+item['preview_path'],wait_until='networkidle',timeout=15000)
        await bounded_probe(page.evaluate('() => document.fonts.ready'),'Font readiness',5)
        # Trigger lazy images in visible page content before judging load success.
        await page.evaluate("() => document.querySelectorAll('img[loading=lazy]').forEach(e=>e.loading='eager')")
        await page.wait_for_function('() => [...document.images].every(i=>i.complete)',timeout=5000)
        await page.add_script_tag(path='/opt/axe.min.js')
        snapshot=await bounded_probe(page.evaluate(SNAPSHOT),'Rendered snapshot',10)
        visual_screenshot=None
        if capture_visuals and label in ('desktop','mobile'):
         # Review the rendered page, including content below the initial viewport.
         image=await page.screenshot(type='jpeg',quality=44,full_page=True,animations='disabled')
         visual_screenshot='data:image/jpeg;base64,'+base64.b64encode(image).decode('ascii')
        axe=await bounded_probe(page.evaluate(AXE),'Accessibility engine',30)
        from layout_probes import probe_layout
        probes=await bounded_probe(probe_layout(page,label),'Layout stress probes',45)
        interactions=[]
        if await page.locator('[data-carousel-next]').count():
         root=page.locator('[data-carousel]').first
         before=await root.get_attribute('data-carousel-index') or '0'
         await page.locator('[data-carousel-next]').first.click(timeout=3000)
         after=await root.get_attribute('data-carousel-index')
         await page.locator('[data-carousel-prev]').first.press('Enter',timeout=3000)
         restored=await root.get_attribute('data-carousel-index')
         interactions.append({'control':'Carousel Next and keyboard Previous','passed':after!=before and restored==before,'observed':f'{before} → {after} → {restored}'})
        menu=page.locator('button[aria-controls="primary-navigation"]')
        if await menu.count() and await menu.first.is_visible():
         before=await menu.first.get_attribute('aria-expanded');await menu.first.press('Enter');after=await menu.first.get_attribute('aria-expanded')
         interactions.append({'control':'Mobile navigation keyboard toggle','passed':before!=after,'observed':f'aria-expanded {before} → {after}'})
        language=page.locator('select[data-language]')
        if await language.count():
         options=await language.first.locator('option').evaluate_all('(xs)=>xs.map(x=>x.value)')
         initial=await page.locator('html').get_attribute('lang')
         choice=next((v for v in options if v!=initial),None)
         if choice:
          await language.first.select_option(choice);await page.wait_for_timeout(100)
          actual=await page.locator('html').get_attribute('lang')
          interactions.append({'control':'Language selection changes document language','passed':actual==choice,'observed':f'{initial} → {actual}; target {choice}. Translation quality not checked.'})
        # A bounded traversal establishes focus movement only, never full keyboard compliance.
        focus=[]
        for _ in range(12):
         await page.keyboard.press('Tab')
         focus.append(await page.evaluate("() => {let e=document.activeElement,c=getComputedStyle(e);return {tag:e.tagName,label:(e.getAttribute('aria-label')||e.innerText||'').slice(0,60),outline:c.outlineStyle+' '+c.outlineWidth,shadow:c.boxShadow}}"))
        results.append({'page':item['route'],'viewport':label,'width':width,'snapshot':snapshot,'axe':axe,'interactions':interactions,'focus_samples':focus,'layout_probes':probes,'console_errors':console,**({'visual_screenshot':visual_screenshot} if visual_screenshot else {})})
      except Exception as error:errors.append({'page':item['route'],'viewport':label,'error':str(error)[:600] or 'Page validation exceeded 60 seconds; validation is incomplete'})
      finally:
       try:await bounded_probe(page.close(),'Page cleanup',5)
       except TimeoutError as error:errors.append({'page':item['route'],'viewport':label,'error':str(error)})
     await bounded_probe(context.close(),'Context cleanup',5)
   finally:await bounded_probe(browser.close(),'Browser cleanup',5)
  return {'schema_version':1,'checker_revision':'2026-10-24.visual-v5','executed':True,'engine':'Chromium / Playwright 1.63.0 / axe-core 4.14.0','external_asset_policy':'Standard mode: public HTTPS GET requests for stylesheets, scripts, images and fonts only. API/data requests, websockets, non-HTTPS and private/local hosts are blocked. DBIM: all external requests blocked.','results':results,'errors':errors,'expected_page_viewports':len(pages)*len(VIEWPORTS),'elapsed_seconds':round(time.monotonic()-start,1),'scope':'Initial rendered state, full-page desktop/mobile screenshots for visual review, named controls, 12 Tab samples, stylesheet-disabled, 200 percent text resize and source text-spacing layout probes; desktop includes A4 print-media geometry. Probe candidates require review. Full interactions, page breaks, meaning and unsupported states remain pending.'}
