import asyncio
import base64
import ipaddress
import re
import socket
import time
from pathlib import Path
from urllib.parse import parse_qsl, unquote_plus, urlsplit
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from playwright.async_api import async_playwright
from runtime_limits import bounded_probe
from network_policy import external_asset_request

app=FastAPI()
app.mount('/site',StaticFiles(directory='/previews'),name='site')
lock=asyncio.Lock()

async def _clean_portal_url(value):
 parsed=urlsplit(str(value or '').strip())
 if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
  raise HTTPException(422,'Use an HTTPS portal URL without embedded credentials, query parameters, or a fragment')
 try:port=parsed.port
 except ValueError as error:raise HTTPException(422,'Portal URL contains an invalid port') from error
 host=parsed.hostname.rstrip('.').lower()
 if host in ('localhost','host.docker.internal') or '.' not in host:
  raise HTTPException(422,'Portal host must be a fully qualified HTTPS hostname')
 try:
  ipaddress.ip_address(host)
  raise HTTPException(422,'Literal-IP portal addresses are not allowed; use the portal hostname')
 except ValueError:
  try:
   rows=await asyncio.wait_for(asyncio.to_thread(socket.getaddrinfo,host,port or 443,0,socket.SOCK_STREAM),timeout=5)
   addresses={row[4][0] for row in rows}
  except Exception as error:raise HTTPException(422,'Portal hostname could not be resolved safely') from error
  def safe_address(value):
   address=ipaddress.ip_address(value)
   return (address.is_global or address.is_private) and not (address.is_loopback or address.is_link_local or address.is_multicast or address.is_reserved or address.is_unspecified)
  if not addresses or any(not safe_address(address) for address in addresses):
   raise HTTPException(422,'Portal hostname resolves to a loopback, link-local, multicast, or reserved address')
 origin=f'https://{host}'+(f':{port}' if port and port!=443 else '')
 return origin,parsed.path or '/',host,sorted(addresses)[0]

PORTAL_SNAPSHOT=r"""() => {
 const safeRoute=value=>{const parts=value.split('/');return parts.map((part,index)=>{if(!part)return part;const prior=(parts[index-1]||'').toLowerCase();if(/^[0-9]+$/.test(part)||/^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(part)||/^[a-z0-9_-]{20,}$/i.test(part)||['user','users','profile','account','case','ticket','booking','application','customer','record','order'].includes(prior))return ':id';return part}).join('/')};
 const nodes=[...document.querySelectorAll('header,nav,main,footer,aside,section,form,button,input,select,textarea,h1,h2,h3')];
 const count={};for(const e of nodes)count[e.tagName.toLowerCase()]=(count[e.tagName.toLowerCase()]||0)+1;
 const colors={};const fonts={};const sizes={};
 for(const e of nodes.slice(0,500)){const c=getComputedStyle(e);for(const v of [c.color,c.backgroundColor,c.borderColor])if(v&&v!=='rgba(0, 0, 0, 0)')colors[v]=(colors[v]||0)+1;if(c.fontFamily)fonts[c.fontFamily]=(fonts[c.fontFamily]||0)+1;if(c.fontSize)sizes[c.fontSize]=(sizes[c.fontSize]||0)+1;}
 const clean=u=>{try{const x=new URL(u,location.href);const path=safeRoute(x.pathname);return x.origin===location.origin?path:((x.protocol==='https:')?x.origin+path:null)}catch{return null}};
 const assets=[...document.querySelectorAll('link[rel=stylesheet],script[src],img[src],source[src],link[rel=icon],link[rel=preload]')].map(e=>({kind:e.tagName==='SCRIPT'?'script':e.tagName==='IMG'||e.tagName==='SOURCE'?'image':(e.rel==='icon'?'icon':e.rel==='preload'?'preload':'stylesheet'),url:clean(e.href||e.src)})).filter(x=>x.url).slice(0,100);
 for(const r of performance.getEntriesByType('resource')){const kind=r.initiatorType==='script'?'script':r.initiatorType==='css'?'stylesheet':r.initiatorType==='img'?'image':null;const url=clean(r.name);if(kind&&url&&assets.length<100)assets.push({kind,url})}
 const links=[...document.querySelectorAll('header a[href],nav a[href],main a[href]')].map(a=>{try{const u=new URL(a.href,location.href);if(u.origin!==location.origin)return null;const hash=u.hash.startsWith('#/')?u.hash.slice(1):'';return safeRoute(hash||u.pathname)}catch{return null}}).filter(Boolean);
 const regions={};for(const name of ['header','nav','main','footer']){const e=document.querySelector(name);if(!e)continue;const c=getComputedStyle(e),r=e.getBoundingClientRect();regions[name]={width:Math.round(r.width),height:Math.round(r.height),display:c.display,position:c.position,background:c.backgroundColor,color:c.color,font_family:c.fontFamily,font_size:c.fontSize,padding:c.padding,gap:c.gap,max_width:c.maxWidth,border_bottom:c.borderBottom,link_count:e.querySelectorAll('a[href]').length,child_count:e.children.length}}
 const hash=location.hash.startsWith('#/')?safeRoute(location.hash.slice(1)):'';
 return {route:safeRoute(hash||location.pathname),structure:count,colors,fonts,sizes,assets,links,regions};
}"""

def _safe_portal_error(error,username,password):
 message=str(error)
 for secret in sorted((username,password),key=len,reverse=True):
  if secret:message=message.replace(secret,'[redacted]')
 def strip_query(match):
  try:return urlsplit(match.group(0))._replace(query='',fragment='').geturl()
  except Exception:return '[URL]'
 message=re.sub(r"https?://[^\s\"'<>]+",strip_query,message)
 return re.sub(r'\s+',' ',message).strip()[:240]

@app.post('/inspect-portal')
async def inspect_portal(payload:dict):
 origin,start_path,host,pinned_address=await _clean_portal_url(payload.get('url'))
 username=str(payload.get('username') or '')[:500]
 password=str(payload.get('password') or '')
 if not username or not password:raise HTTPException(422,'Portal username and password are required')
 max_pages=max(1,min(int(payload.get('max_pages',8)),8))
 pages=[];inspection_failures=[];asset_map={};colors={};fonts={};sizes={};structure={};shell_patterns=[];visited=set();discovered=set();pending=[start_path]
 async with lock:
  async with async_playwright() as pw:
    browser=await pw.chromium.launch(headless=True,args=['--disable-dev-shm-usage',f'--host-resolver-rules=MAP {host} {pinned_address}','--disable-features=IsolateOrigins,site-per-process'])
    try:
     context=await browser.new_context(viewport={'width':1365,'height':900},service_workers='block',accept_downloads=False,ignore_https_errors=False)
     context.set_default_timeout(6000)
     allowed_login_post=None;login_submission_active=False;login_post_used=False;login_get_blocked=False
     sensitive_query_names={'user','username','login','email','password','passwd','pwd','pass'}
     def leaks_login_data(request_url):
      parsed=urlsplit(request_url)
      for key,value in parse_qsl(parsed.query,keep_blank_values=True):
       if key.strip().lower() in sensitive_query_names:return True
       decoded=unquote_plus(value)
       if (username and username.casefold() in decoded.casefold()) or (password and password in decoded):return True
      decoded_url=unquote_plus(request_url)
      return bool((username and username.casefold() in decoded_url.casefold()) or (password and password in decoded_url))
     async def route_request(route):
      nonlocal login_post_used,login_get_blocked
      req=route.request;u=urlsplit(req.url);same=(u.scheme=='https' and u.hostname and u.hostname.rstrip('.').lower()==host and (u.port or 443)==(urlsplit(origin).port or 443))
      if same and req.method=='GET':
       if login_submission_active and leaks_login_data(req.url):
        login_get_blocked=True;await route.abort();return
       await route.continue_();return
      # Permit exactly one same-origin POST caused by the user's explicit
      # submit action. This supports JS login forms whose HTML method defaults
      # to GET but whose submit handler sends credentials through fetch/XHR.
      # The request body is never logged or retained; third-party requests and
      # additional POSTs remain blocked.
      if same and req.method=='POST' and login_submission_active and not login_post_used and (not allowed_login_post or req.url.split('#')[0]==allowed_login_post or req.resource_type in ('xhr','fetch')):
       login_post_used=True;await route.continue_();return
      # The scan may load static visual styling, but not third-party scripts or
      # images which could exfiltrate authenticated page data through a URL.
      if not same and not u.query and req.resource_type in ('stylesheet','font') and await public_https_asset(req.url,req.resource_type,req.method,{}):await route.continue_();return
      await route.abort()
     await context.route('**/*',route_request);await context.route_web_socket('**/*',lambda ws:ws.close())
     page=await context.new_page();page.set_default_navigation_timeout(15000)
     try:
      await page.goto(origin+start_path,wait_until='domcontentloaded')
      password_input=page.locator('input[type=password]').first
      if await password_input.count() and await password_input.is_visible():
       form=password_input.locator('xpath=ancestor::form[1]')
       if not await form.count():raise HTTPException(422,'Login form could not be submitted safely; no same-origin form was found')
       # A missing method attribute is common on JS-driven login forms. Do not
       # reject it up front; the network guard below allows one same-origin
       # POST and aborts any credential-bearing GET before it reaches the site.
       action=await form.get_attribute('action') or page.url
       action_url=await page.evaluate('(x)=>new URL(x,location.href).href',action)
       action_url=action_url.split('#')[0]
       if not action_url.startswith(origin+'/') and action_url!=origin:raise HTTPException(422,'Portal uses an external identity provider; external login submission is blocked')
       fields=form.locator('input[autocomplete=username],input[type=email],input[type=text],input[type=tel]')
       if not await fields.count():raise HTTPException(422,'Could not identify the username field safely')
       await fields.first.fill(username)
       await password_input.fill(password)
       allowed_login_post=action_url
       submit=form.locator('button[type=submit],input[type=submit]').first
       login_submission_active=True
       try:
        if await submit.count():await submit.click()
        else:await password_input.press('Enter')
       except Exception:
        if not login_get_blocked:raise
       try:await page.wait_for_load_state('domcontentloaded',timeout=10000)
       except Exception:pass
       await page.wait_for_timeout(750)
       login_submission_active=False
       if login_get_blocked:
        raise HTTPException(422,'This portal tried to send login details in a GET URL. The request was blocked before it was sent. Configure a POST-based or JavaScript POST login to scan this portal safely.')
       if not page.url.startswith(origin) or (await page.locator('input[type=password]').count() and await page.locator('input[type=password]').first.is_visible()):
        raise HTTPException(422,'Login was not completed. Check credentials or complete MFA/CAPTCHA outside this automated scan.')
      elif page.locator('input[type=password]').count():
       raise HTTPException(422,'The portal login form is not available for automated inspection')
     except HTTPException:raise
     except Exception as error:raise HTTPException(422,'Could not open the portal safely. Check that the HTTPS UAT URL is reachable from the application.') from error
     while pending and len(pages)<max_pages:
      route=pending.pop(0)
      if route in visited:continue
      visited.add(route)
      inspection_stage='navigation'
      try:
       page_before_navigation=page.url
       try:
        await page.goto(origin+route,wait_until='domcontentloaded',timeout=15000)
       except Exception:
        # Some authenticated portals immediately redirect their landing route
        # with client-side navigation. Playwright reports the original goto as
        # interrupted even though the same-origin destination is ready.
        current=urlsplit(page.url)
        current_origin=f'{current.scheme}://{current.hostname}'+(f':{current.port}' if current.port and current.port!=443 else '')
        if page.url==page_before_navigation or current_origin!=origin:raise
        try:await page.wait_for_load_state('domcontentloaded',timeout=10000)
        except Exception:pass
       inspection_stage='page readiness'
       try:await page.wait_for_load_state('networkidle',timeout=4000)
       except Exception:pass
       await page.wait_for_timeout(150)
       inspection_stage='desktop snapshot'
       snapshot=await page.evaluate(PORTAL_SNAPSHOT)
       pages.append({'route':snapshot['route'],'structure':snapshot['structure']})
       discovered.add(snapshot['route'])
       shell_patterns.append({'route':snapshot['route'],'viewport':'desktop','regions':snapshot.get('regions',{})})
       await page.set_viewport_size({'width':390,'height':844})
       await page.wait_for_timeout(100)
       inspection_stage='mobile snapshot'
       mobile_snapshot=await page.evaluate(PORTAL_SNAPSHOT)
       shell_patterns.append({'route':snapshot['route'],'viewport':'mobile','regions':mobile_snapshot.get('regions',{})})
       await page.set_viewport_size({'width':1365,'height':900})
       for key,destination in [('colors',colors),('fonts',fonts),('sizes',sizes),('structure',structure)]:
        for value,count in snapshot.get(key,{}).items():destination[value]=destination.get(value,0)+count
       for item in snapshot.get('assets',[]):asset_map[(item['kind'],item['url'])]=item
       for link in snapshot.get('links',[]):
        if link not in visited and not any(x in link.lower() for x in ('logout','signout','delete','payment','checkout')):
         discovered.add(link)
         if link not in pending and len(visited)+len(pending)<max_pages:pending.append(link)
      except Exception as error:
       inspection_failures.append({'stage':inspection_stage,'type':type(error).__name__,'detail':_safe_portal_error(error,username,password)})
       continue
     await context.close()
    finally:await browser.close()
 if not pages:
  failure=inspection_failures[0] if inspection_failures else {'stage':'unknown stage','type':'UnknownError','detail':''}
  detail=f": {failure['detail']}" if failure.get('detail') else ''
  return {'status':'FAILED','message':f"No portal pages could be inspected after login during {failure['stage']} ({failure['type']}){detail}. Check that the supplied URL opens a page available to the signed-in account."}
 def top(items,n=16):return sorted(items.items(),key=lambda x:(-x[1],x[0]))[:n]
 return {'status':'INSPECTED','origin':origin,'routes':sorted(discovered)[:500],'pages':pages,'assets':list(asset_map.values())[:100],
  'design_profile':{'colors':[{'value':k,'samples':v} for k,v in top(colors)],'font_families':[{'value':k,'samples':v} for k,v in top(fonts,8)],'font_sizes':[{'value':k,'samples':v} for k,v in top(sizes,16)],'structure_frequency':dict(top(structure,20))},
  'shell_patterns':shell_patterns[:8],
  'scope_note':'Structural theme and asset inventory only. Page body text, form values, cookies, and customer records are not retained. Existing routes are reference-only.'}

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
