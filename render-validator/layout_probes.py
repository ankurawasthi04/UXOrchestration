"""Fixed layout stress probes. Measurements support, never close, source clauses."""
MEASURE=r'''() => {
const visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
const nodes=[...document.querySelectorAll('main p,main h1,main h2,main h3,main label,main button,main a,main li')].filter(visible);
const clipped=nodes.filter(e=>{let c=getComputedStyle(e);return ((/hidden|clip/.test(c.overflowY)&&e.scrollHeight>e.clientHeight+2)||(/hidden|clip/.test(c.overflowX)&&e.scrollWidth>e.clientWidth+2));}).map(e=>({selector:e.id?'#'+e.id:e.tagName.toLowerCase(),text:e.textContent.trim().slice(0,80)}));
return {clipped,overflow:document.documentElement.scrollWidth>innerWidth+1,mainText:(document.querySelector('main')?.innerText||'').trim(),visibleControls:[...document.querySelectorAll('main input,main select,main textarea,main button')].filter(visible).length};
}'''

async def probe_layout(page,viewport):
    baseline=await page.evaluate(MEASURE);out=[];original_viewport=page.viewport_size
    # Each variant reloads its original markup first; mutations never enter the ZIP.
    for name,style in [('Text spacing','*{line-height:1.5!important;letter-spacing:.12em!important;word-spacing:.16em!important}p{margin-bottom:2em!important}'),
                       ('Text resize 200 percent',None)]:
        await page.reload(wait_until='networkidle',timeout=15000)
        if style:await page.add_style_tag(content=style)
        else:
            await page.evaluate('''() => {const elements=[...document.querySelectorAll('body *')];const sizes=elements.map(e=>parseFloat(getComputedStyle(e).fontSize));elements.forEach((e,i)=>e.style.setProperty('font-size',(sizes[i]*2)+'px','important'));}''')
        measured=await page.evaluate(MEASURE)
        out.append({'name':name,'baseline_clipped_count':len(baseline['clipped']),'clipped':measured['clipped'],
            'new_horizontal_overflow':measured['overflow'] and not baseline['overflow'],
            'text_preserved':measured['mainText']==baseline['mainText'],
            'visible_controls_preserved':measured['visibleControls']>=baseline['visibleControls'],
            'limitation':'Clipping and text/control counts only; overlap, meaning, essential exceptions and interaction in this state need review.'})
    await page.reload(wait_until='networkidle',timeout=15000)
    await page.evaluate("() => {for(const sheet of document.styleSheets)sheet.disabled=true;document.querySelectorAll('[style]').forEach(e=>e.removeAttribute('style'));}")
    unstyled=await page.evaluate(MEASURE)
    out.append({'name':'Stylesheet disabled','text_preserved':unstyled['mainText']==baseline['mainText'],
        'visible_controls_preserved':unstyled['visibleControls']>=baseline['visibleControls'],
        'limitation':'Visible text/control retention only; readable sequence and meaning require human review.'})
    await page.reload(wait_until='networkidle',timeout=15000)
    if viewport=='desktop':
        await page.emulate_media(media='print');await page.set_viewport_size({'width':794,'height':1123})
        printed=await page.evaluate(MEASURE)
        out.append({'name':'A4 print layout','overflow':printed['overflow'],'clipped':printed['clipped'],
            'text_preserved':printed['mainText']==baseline['mainText'],
            'limitation':'Print media at approximate A4 CSS dimensions; page breaks and complete printed output require PDF/manual review.'})
        await page.emulate_media(media='screen');await page.set_viewport_size(original_viewport)
    await page.reload(wait_until='networkidle',timeout=15000)
    return out
