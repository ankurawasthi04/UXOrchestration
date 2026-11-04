"""Restricted Playwright actions, isolated storage and local preview network."""
import asyncio
import re
import time
import math
from pathlib import Path
from urllib.parse import urlsplit,urlencode
from fastapi import HTTPException
from playwright.async_api import async_playwright, expect


def observed_route(url,pages,fallback):
    current=urlsplit(url)
    for route,path in pages.items():
        planned=urlsplit(path)
        if current.path.endswith('/'+planned.path) and current.fragment.split('?',1)[0]==planned.fragment.split('?',1)[0]:
            return route
    return fallback


async def run_journeys(payload):
    key = payload.get('preview_key', '')
    if not re.fullmatch(r'[A-Za-z0-9-]{1,150}', key) or not (Path('/previews') / key).is_dir():
        raise HTTPException(400, 'Invalid preview directory')
    pages = {p['route']: p['preview_path'] for p in payload.get('pages', [])}
    cases = payload.get('journeys', [])
    if not isinstance(cases, list) or len(cases) > 100:
        raise HTTPException(400, 'Require at most 100 journeys')
    for path in pages.values():
        if path.startswith('/') or '..' in path.split('/') or urlsplit(path).scheme or '\\' in path:
            raise HTTPException(400, 'Unsafe preview path')
    allowed = {'click','fill','select','check','reload','open_record','expect_visible','expect_notice','expect_hidden','expect_text','expect_value','expect_checked','expect_valid','expect_url','expect_invalid','expect_validation_error','expect_mock_state','expect_state_text'}
    for case in cases:
        query=case.get('query',{})
        if not isinstance(query,dict) or len(query)>16 or any(not isinstance(k,str) or not k or len(k)>80 or not isinstance(v,str) or len(v)>512 for k,v in query.items()):
            raise HTTPException(400,'Unsafe journey query parameters')
        if case.get('route') not in pages or case.get('status') not in {'MANUAL', 'AUTOMATED'}:
            raise HTTPException(400, 'Invalid journey route/status')
        if case['status'] == 'MANUAL':
            continue
        steps = case.get('steps', [])
        if not 1 <= len(steps) <= 30 or not any(s.get('action', '').startswith('expect_') for s in steps):
            raise HTTPException(400, 'Journey needs bounded steps and an assertion')
        if any(s.get('action') not in allowed for s in steps):
            raise HTTPException(400, 'Unsupported action')
        for step in steps:
            if step['action']=='open_record':
                bindings=step.get('record_query')
                if step.get('route') not in pages or not isinstance(bindings,dict) or not 1<=len(bindings)<=16:
                    raise HTTPException(400,'Invalid selected-record destination')
                for name,path in bindings.items():
                    if not isinstance(name,str) or not name or len(name)>80 or not isinstance(path,list) or not 1<=len(path)<=12 or any(isinstance(p,bool) or not isinstance(p,(str,int)) or isinstance(p,int) and p<0 or isinstance(p,str) and (not p or p in ('__proto__','prototype','constructor')) for p in path):
                        raise HTTPException(400,'Unsafe selected-record binding')
            if step['action'] in ('expect_mock_state','expect_state_text'):
                path=step.get('path')
                if not isinstance(path,list) or not 0<=len(path)<=12 or any(not isinstance(p,(str,int)) or isinstance(p,bool) or isinstance(p,int) and p<0 or isinstance(p,str) and (not p or p in ('__proto__','prototype','constructor')) for p in path):raise HTTPException(400,'Unsafe mock property path')
                if step['action']=='expect_mock_state' and 'value' not in step:raise HTTPException(400,'Mock expectation needs a value')
                if step['action']=='expect_state_text' and (not path or not isinstance(step.get('selector'),str)):raise HTTPException(400,'State text needs a property path and selector')
    prefix = 'http://127.0.0.1:9000/site/' + key + '/'
    results = []; started = time.monotonic()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=['--disable-dev-shm-usage'])
        try:
            for case in cases:
                result = {'obligation_id':case['obligation_id'],'case_id':case.get('case_id',case['obligation_id']),'scenario':case.get('scenario'),'route':case['route'],'start_route':case['route'],'steps':[],'planned_steps':case.get('steps',[]),'source_quote':case.get('source_quote')}
                if case['status'] == 'MANUAL':
                    results.append({**result, 'status': 'MANUAL', 'reason': case.get('reason', 'Review required')}); continue
                if time.monotonic() - started > 300:
                    results.append({**result, 'status': 'NOT_TESTED', 'reason': 'Journey batch time budget exceeded'}); continue
                context = await browser.new_context(service_workers='block', accept_downloads=False)
                async def restrict(route):
                    if route.request.url.startswith(prefix) and route.request.method == 'GET':
                        await route.continue_()
                    else:
                        await route.abort()
                await context.route('**/*', restrict)
                await context.route_web_socket('**/*', lambda ws: ws.close())
                page = await context.new_page(); errors = []
                page.on('pageerror', lambda e: errors.append(str(e)[:300]))
                try:
                    async def execute():
                        path=pages[case['route']]
                        if query:=case.get('query'):
                            # React record parameters belong inside the hash;
                            # HTML parameters belong to the document URL.
                            path+=('&' if '?' in path else '?')+urlencode(query)
                        await page.goto(prefix + path, wait_until='networkidle', timeout=15000)
                        for step in case['steps']:
                            action = step['action']; value = step.get('value', '')
                            locator = page.locator(step.get('selector', 'body'))
                            if action == 'click': await locator.click(timeout=4000)
                            elif action == 'fill': await locator.fill(value, timeout=4000)
                            elif action == 'select': await locator.select_option(value, timeout=4000)
                            elif action == 'check': await locator.check(timeout=4000)
                            elif action == 'reload': await page.reload(wait_until='networkidle',timeout=15000)
                            elif action == 'open_record':
                                record_query={}
                                for name,path in step['record_query'].items():
                                    actual=await page.evaluate('''path=>{let value=window.PortalMock?.read();for(const key of path){if(value===null||typeof value!=="object"||!Object.prototype.hasOwnProperty.call(value,key))return null;value=value[key]}return value}''',path)
                                    if isinstance(actual,bool) or not isinstance(actual,(str,int,float)) or isinstance(actual,float) and not math.isfinite(actual) or not str(actual).strip() or len(str(actual))>512:
                                        raise ValueError('Selected-record prerequisite is missing at '+str(path))
                                    record_query[name]=str(actual)
                                target=pages[step['route']]
                                target+=('&' if '?' in target else '?')+urlencode(record_query)
                                await page.goto(prefix+target,wait_until='networkidle',timeout=15000)
                            elif action == 'expect_visible': await expect(locator).to_be_visible(timeout=4000)
                            elif action == 'expect_notice':
                                await expect(locator).to_be_visible(timeout=4000)
                                await expect(locator).to_have_text(re.compile(r'\S'),timeout=4000)
                            elif action == 'expect_hidden': await expect(locator).to_be_hidden(timeout=4000)
                            elif action == 'expect_text': await expect(locator).to_contain_text(value, timeout=4000)
                            elif action == 'expect_state_text':
                                await expect(locator).to_be_visible(timeout=4000)
                                await page.wait_for_function('''({path,selector})=>{let value=window.PortalMock?.read();for(const key of path){if(value==null)return false;value=value[key]}if(!['string','number'].includes(typeof value)||!String(value).trim())return false;const node=document.querySelector(selector);return !!node&&typeof node.innerText==='string'&&node.innerText.includes(String(value))}''',arg={'path':step['path'],'selector':step['selector']},timeout=4000)
                            elif action == 'expect_value': await expect(locator).to_have_value(value,timeout=4000)
                            elif action == 'expect_checked': await expect(locator).to_be_checked(checked=bool(value),timeout=4000)
                            elif action == 'expect_valid':
                                await page.wait_for_function('(selector)=>{const e=document.querySelector(selector);return !!e && (!e.validity || e.validity.valid) && e.getAttribute("aria-invalid")!=="true"}',arg=step['selector'],timeout=4000)
                            elif action == 'expect_mock_state':
                                # Only this fixed predicate runs. Agent input supplies JSON data, never executable code.
                                await page.wait_for_function('''(x)=>{
                                    if(!window.PortalMock||typeof window.PortalMock.read!=="function")return false;
                                    let actual=window.PortalMock.read();
                                    for(const key of x.path){if(actual===null||typeof actual!=="object"||!Object.prototype.hasOwnProperty.call(actual,key))return false;actual=actual[key];}
                                    const subset=(a,b)=>{if(b&&typeof b==="object"&&!Array.isArray(b)&&Object.keys(b).length===1&&b.$generated_scalar===true)return typeof a==="number"?Number.isFinite(a):typeof a==="string"&&a.trim().length>0;if(b===null||typeof b!=="object")return a===b;if(Array.isArray(b))return Array.isArray(a)&&(b.length===0?a.length===0:b.every(item=>a.some(v=>subset(v,item))));if(Array.isArray(a))return a.some(item=>subset(item,b));return a!==null&&typeof a==="object"&&Object.keys(b).every(k=>Object.prototype.hasOwnProperty.call(a,k)&&subset(a[k],b[k]));};
                                    return subset(actual,x.value);
                                }''',arg={'path':step['path'],'value':value},timeout=4000)
                            elif action == 'expect_url': await expect(page).to_have_url(prefix + value, timeout=4000)
                            elif action == 'expect_invalid':
                                await page.wait_for_function('(selector)=>{const e=document.querySelector(selector);return !!e && !!e.validity && !e.validity.valid}', arg=step['selector'], timeout=4000)
                            elif action == 'expect_validation_error':
                                await page.wait_for_function('''(x)=>{const e=document.querySelector(x.selector);if(!e)return false;
                                    const inline=!!x.error_selector&&[...document.querySelectorAll(x.error_selector)].some(n=>n.getClientRects().length&&getComputedStyle(n).visibility!=="hidden"&&n.textContent.trim());
                                    const native=!!e.validity&&!e.validity.valid&&!!e.validationMessage&&document.activeElement===e&&e.matches(':user-invalid');
                                    return inline||native;
                                }''', arg={'selector':step['selector'],'error_selector':step.get('error_selector')}, timeout=4000)
                            result['steps'].append({**step, 'status': 'PASSED'})
                        if errors: raise ValueError('Browser error: ' + '; '.join(errors))
                    await asyncio.wait_for(execute(), timeout=40)
                    result['status'] = 'PASSED'
                except Exception as error:
                    failed=case['steps'][len(result['steps'])] if len(result['steps'])<len(case['steps']) else {}
                    failure_kind='UI_DEFECT'
                    if failed.get('action')=='open_record':failure_kind='TEST_PRECONDITION'
                    elif failed.get('action') in {'click','fill','select','check'} and not failed.get('binding_id') and 'locator' in str(error).lower():failure_kind='TEST_BINDING_ERROR'
                    result.update(status='FAILED', reason=str(error)[:800], failed_step=len(result['steps']) + 1,
                                  route=observed_route(page.url,pages,case['route']),failure_kind=failure_kind)
                finally:
                    result['console_errors']=errors
                    await context.close()
                results.append(result)
        finally:
            await browser.close()
    return {'checker_revision': '2026-10-10.layout-v2.validation-v2', 'executed': True, 'status': 'COMPLETED', 'results': results, 'elapsed_seconds': round(time.monotonic()-started, 1), 'scope': 'Declared frontend mock journeys only; external services and manual evidence excluded.'}

