"""Reusable presentation layer preserving source content and DOM interactions."""
import json
import re


CSS = '''
#main.ux-composed{max-width:1200px;margin:auto;padding:36px 24px 56px}
#main.ux-composed :is(input,select,textarea){font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--muted);border-radius:6px;width:100%;min-height:44px;padding:10px 12px;box-sizing:border-box}
#main.ux-composed input:is([type=checkbox],[type=radio]){width:20px;min-height:20px;margin:0 8px 0 0;vertical-align:middle}
#main.ux-composed .ux-field{display:flex;flex-direction:column;gap:8px;min-width:0;margin:0}
#main.ux-composed .ux-field>label{margin:0;line-height:1.5;font-weight:600}
#main.ux-composed .ux-filter-panel{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;padding:24px;margin:24px 0;background:var(--soft);border:1px solid var(--muted);border-radius:12px}
#main.ux-composed .ux-actions{display:flex;flex-wrap:wrap;gap:12px;grid-column:1/-1;align-items:center}
#main.ux-composed button{width:auto;min-height:44px;padding:10px 18px;border-radius:6px;font:inherit;cursor:pointer}
#main.ux-composed .ux-form{max-width:820px;margin:24px auto;padding:28px;background:var(--surface);border:1px solid var(--muted);border-radius:12px;box-shadow:0 8px 24px color-mix(in srgb,var(--ink) 6%,transparent)}
#main.ux-composed .ux-form fieldset{border:0;border-bottom:1px solid var(--muted);padding:0 0 24px;margin:0 0 24px;display:grid;gap:20px}
#main.ux-composed .ux-form legend{font-weight:600;padding:0 0 16px}
#main.ux-composed .ux-card{padding:24px!important;border:1px solid var(--muted);border-radius:12px;background:var(--surface);height:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:12px;box-shadow:0 4px 16px color-mix(in srgb,var(--ink) 4%,transparent)}
#main.ux-composed .ux-card :is(h2,h3,p){margin:0;overflow-wrap:anywhere}
#main.ux-composed .ux-card p{color:var(--ink)!important;line-height:1.6}
#main.ux-composed .ux-card>:is(a,button){margin-top:auto;align-self:flex-start}
#main.ux-composed .ux-card-icon{height:28px;width:28px;object-fit:contain;flex-shrink:0}
#main.ux-composed .ux-card-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;margin:20px 0 28px}
#main.ux-composed .ux-hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(180px,.4fr);align-items:center;gap:32px;padding:32px;background:var(--soft);border-radius:16px;margin-bottom:36px}
#main.ux-composed .ux-hero-content{min-width:0}
#main.ux-composed .ux-hero-art{width:100%;max-height:300px;object-fit:contain}
#main.ux-composed .ux-hero h1{text-align:left}
#main.ux-composed .ux-hero form{display:flex;align-items:center;gap:12px;padding:0;margin:24px 0;max-width:100%;background:transparent;border:0;box-shadow:none}
#main.ux-composed .ux-hero form input{flex:1;min-width:0;height:48px}
#main.ux-composed .ux-hero form button{height:48px;min-height:48px;flex-shrink:0;padding:12px 16px;display:inline-flex;align-items:center;justify-content:center}
#main.ux-composed button img{height:22px;width:22px;object-fit:contain}
#main.ux-composed .ux-hero form button img{filter:brightness(0) invert(1)}
#main.ux-composed :is(button,a,input,select,textarea):focus-visible,.primary-nav summary:focus-visible{outline:2px solid var(--primary);outline-offset:3px}
.primary-nav{flex-wrap:nowrap!important;gap:8px!important;align-items:center;justify-content:flex-start}
.primary-nav>a,.primary-nav>details>summary{white-space:nowrap;padding:14px 12px!important;cursor:pointer}
.primary-nav>details{position:relative}.primary-nav>details>div{position:absolute;z-index:20;top:100%;right:0;min-width:240px;max-height:65vh;overflow:auto;padding:12px;background:var(--surface);border:1px solid var(--muted);border-radius:8px;box-shadow:0 8px 24px color-mix(in srgb,var(--ink) 12%,transparent)}
.primary-nav>details>div>a{display:block;padding:10px 12px!important;color:var(--ink)}
.primary-nav [aria-current=page]{color:var(--primary);font-weight:700;border-bottom:3px solid var(--primary)}
@media(max-width:1000px){#main.ux-composed .ux-card-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.navigation-band{padding:8px 16px}.menu-toggle{display:inline-flex;width:auto;min-height:44px}.primary-nav{flex-direction:column;align-items:stretch;padding:0}.navigation-band.menu-ready .primary-nav{display:none}.navigation-band.menu-ready.is-open .primary-nav{display:flex}.primary-nav>a,.primary-nav>details>summary{padding:12px 8px!important}.primary-nav>details>div{position:static;min-width:0;box-shadow:none}}
@media(max-width:700px){#main.ux-composed{padding:24px 16px 36px}#main.ux-composed :is(.ux-filter-panel,.ux-card-grid,.ux-hero){grid-template-columns:1fr}#main.ux-composed .ux-form{padding:20px}#main.ux-composed .ux-hero{padding:24px;gap:20px}#main.ux-composed .ux-hero-art{max-height:180px}.primary-nav{align-items:stretch}.primary-nav>details>div{position:static;min-width:0;box-shadow:none}.primary-nav>details>summary{list-style:revert}}
'''


STANDARD_CSS = '''
#main.ux-composed{max-width:1200px;margin:0 auto;padding:clamp(28px,5vw,64px) 28px 64px}
#main.ux-composed :is(input,select,textarea){font:inherit;color:var(--ink);background:var(--surface);border:1px solid #b8c3cf;border-radius:8px;width:100%;min-height:46px;padding:10px 13px;box-sizing:border-box}
#main.ux-composed input:is([type=checkbox],[type=radio]){width:20px;min-height:20px;margin:0 8px 0 0;vertical-align:middle}
#main.ux-composed .ux-field{display:flex;flex-direction:column;gap:7px;min-width:0;margin:0}
#main.ux-composed .ux-field>label{margin:0;line-height:1.5;font-weight:600}
#main.ux-composed .ux-filter-panel{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));align-items:end;gap:16px;padding:22px;margin:20px 0 28px;background:var(--surface);border:1px solid var(--line);border-radius:14px;box-shadow:0 8px 28px rgba(20,35,50,.05)}
#main.ux-composed .ux-actions{display:flex;flex-wrap:wrap;gap:12px;grid-column:1/-1;align-items:center}
#main.ux-composed button{width:auto;min-height:46px;padding:11px 18px;border-radius:8px;font:inherit;font-weight:650;cursor:pointer}
#main.ux-composed .ux-form{max-width:820px;margin:24px auto;padding:clamp(20px,4vw,32px);background:var(--surface);border:1px solid var(--line);border-radius:16px;box-shadow:0 12px 36px rgba(20,35,50,.07)}
#main.ux-composed .ux-form fieldset{border:0;border-bottom:1px solid var(--line);padding:0 0 24px;margin:0 0 24px;display:grid;gap:18px}
#main.ux-composed .ux-form legend{font-weight:700;padding:0 0 14px}
#main.ux-composed .ux-results{list-style:none;padding:0;margin:20px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:16px}
#main.ux-composed .ux-result-card{min-width:0;padding:18px!important;border:1px solid var(--line);border-radius:14px;background:var(--surface);box-shadow:0 6px 20px rgba(20,35,50,.05);overflow-wrap:anywhere;transition:transform .16s ease,box-shadow .16s ease}
#main.ux-composed .ux-result-card:hover{transform:translateY(-2px);box-shadow:0 12px 28px rgba(20,35,50,.1)}
#main.ux-composed .ux-result-card :is(img, picture video){max-width:100%;border-radius:10px;object-fit:cover}
#main.ux-composed .ux-result-card :is(h2,h3,p){margin-top:0}
#main.ux-composed .ux-discovery-layout{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(260px,.7fr);align-items:start;gap:24px}
#main.ux-composed .ux-discovery-layout>section{min-width:0;padding:22px;background:var(--surface);border:1px solid var(--line);border-radius:16px;box-shadow:0 8px 28px rgba(20,35,50,.05)}
#main.ux-composed .ux-discovery-layout>section:first-child{grid-row:span 2}
#main.ux-composed :is(button,a,input,select,textarea,summary):focus-visible{outline:3px solid var(--primary);outline-offset:3px}
@media(max-width:850px){#main.ux-composed .ux-discovery-layout{grid-template-columns:1fr}#main.ux-composed .ux-discovery-layout>section:first-child{grid-row:auto}}
@media(max-width:700px){#main.ux-composed{padding:26px 18px 40px}#main.ux-composed .ux-form{padding:20px}#main.ux-composed .ux-filter-panel{padding:18px}#main.ux-composed .ux-results{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){#main.ux-composed *{scroll-behavior:auto!important;transition:none!important;animation:none!important}}
#main.ux-composed .ux-icon{display:inline-block;flex:0 0 auto;vertical-align:middle;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#main.ux-composed .ux-icon-action{display:inline-flex;align-items:center;justify-content:center;gap:9px}
#main.ux-composed .ux-card-mark{width:36px;height:36px;padding:8px;border-radius:10px;background:var(--soft);color:var(--primary)}
#main.ux-composed .ux-field>label .ux-icon{margin-right:7px;color:var(--primary)}
.standard-site-header .ux-brand{display:inline-flex;align-items:center;gap:12px;color:var(--ink);text-decoration:none}
.standard-site-header .ux-brand-logo{display:block;width:auto;max-width:180px;max-height:64px;object-fit:contain}
.standard-site-header .ux-brand-mark{display:inline-grid;place-items:center;width:46px;height:46px;flex:0 0 46px;border-radius:14px;background:var(--primary);color:var(--surface);font-size:1rem;font-weight:800;letter-spacing:.02em}
.standard-home-placeholder{width:100%;max-width:420px;margin:auto;padding:12px;color:var(--primary);border-radius:24px;background:var(--soft)}
.standard-home-placeholder svg{display:block;width:100%;height:auto}
'''


def group_navigation(markup):
    def rewrite(match):
        links = re.findall(r'<a\b[^>]*>.*?</a>', match[2], re.S)
        if len(links) <= 7 or '<details' in match[2]:
            return match[0]
        core, more, support = [], [], []
        for link in links:
            text = re.sub('<[^>]+>', '', link).strip()
            if re.search(r'contact|feedback|FAQ|help', text, re.I):
                support.append(link)
            elif re.search(r'polic|disclaimer', text, re.I):
                more.append(link)
            elif len(core) < 6:
                core.append(link)
            else:
                more.append(link)
        groups = ''.join('<details><summary>'+label+'</summary><div>'+''.join(items)+'</div></details>'
                         for label,items in [('Explore',more),('Help & contact',support)] if items)
        return match[1]+''.join(core)+groups+match[3]
    return re.sub(r'(<nav\b[^>]*id="primary-navigation"[^>]*>)(.*?)(</nav>)',rewrite,markup,flags=re.S)


def composition_script(assets):
    selected = {a['role']:a['path'] for a in assets if a.get('role') and a.get('path')}
    art = next((a['path'] for a in assets if a.get('role') in ('hero','banner')), None)
    return r'''(()=>{
window.__uiCompositionObserver?.disconnect();
const root=document.getElementById('main');if(!root)return;root.classList.add('ux-composed');
const icons=ICONS,art=ART;const route=location.hash.slice(1).split('?')[0]||'/';
document.querySelectorAll('#primary-navigation a').forEach(a=>{if(a.hash===('#'+route))a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
const decorate=()=>{
 root.querySelectorAll('form').forEach(f=>{const search=f.matches('[role=search],[data-search]')||f.querySelector('input[type=search]');f.classList.toggle('ux-form',!search);});
 root.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=hidden]),select,textarea').forEach(e=>{
  const label=e.labels?.[0];if(!label||e.closest('.ux-field')||label.contains(e))return;
  const wrap=document.createElement('div');wrap.className='ux-field';label.before(wrap);wrap.append(label,e);
 });
 root.querySelectorAll('div,section,form').forEach(p=>{
  const fields=[...p.children].filter(e=>e.classList.contains('ux-field')&&e.querySelector('select'));
  if(fields.length>=2){p.classList.add('ux-filter-panel');const buttons=[...p.children].filter(e=>e.tagName==='BUTTON');if(buttons.length){const row=document.createElement('div');row.className='ux-actions';p.append(row);buttons.forEach(b=>row.append(b));}}
 });
 root.querySelectorAll('[data-ui-role=cards],.card-container,.card-grid').forEach(grid=>{
  const cards=[...grid.children].filter(e=>e.querySelector('h2,h3')&&!e.matches('ul,ol'));
  if(cards.length<2)return;grid.classList.add('ux-card-grid');
  cards.forEach(card=>{card.classList.add('ux-card');if(card.querySelector('.ux-card-icon'))return;
   const role=card.dataset.assetRole||grid.dataset.assetRole;
   if(icons[role]){const image=document.createElement('img');image.src=icons[role];image.alt='';image.className='ux-card-icon';image.setAttribute('aria-hidden','true');card.prepend(image);}
  });
 });
 if(route==='/'&&art){const hero=root.querySelector('[data-ui-role=hero]');if(hero&&!hero.classList.contains('ux-hero')){
  const content=document.createElement('div');content.className='ux-hero-content';while(hero.firstChild)content.append(hero.firstChild);hero.append(content);
  const image=document.createElement('img');image.src=art;image.alt='';image.className='ux-hero-art';hero.append(image);hero.classList.add('ux-hero');}}
};decorate();window.__uiCompositionObserver=new MutationObserver(decorate);window.__uiCompositionObserver.observe(root,{childList:true,subtree:true});
})();'''.replace('ICONS', json.dumps(selected)).replace('ART', json.dumps(art))


def standard_composition_script(assets=None):
    """Polish Standard UI using supplied identity assets and accessible inline iconography."""
    assets=assets or []
    logo=next((a for a in assets if a.get('category')=='logo' and a.get('path')),None)
    logo_json=json.dumps({'path':logo.get('path'),'name':logo.get('name')} if logo else None)
    hero=next((a for a in assets if a.get('category') in ('banner','illustration','photograph') and a.get('path')),None)
    hero_json=json.dumps({'path':hero.get('path'),'alt':hero.get('suggested_alt') or hero.get('name') or '',
        'creator':hero.get('creator') or '', 'license':hero.get('license_version') or hero.get('license') or '',
        'source_url':hero.get('source_url') or ''} if hero else None)
    return r'''(()=>{
window.__uiCompositionObserver?.disconnect();
const root=document.getElementById('main');if(!root)return;root.classList.add('ux-composed');
const logo=LOGO;
const heroAsset=HERO;
const paths={search:'<circle cx="11" cy="11" r="7"></circle><path d="m16 16 4 4"></path>',filter:'<path d="M4 5h16M7 12h10m-7 7h4"></path>',add:'<path d="M12 5v14M5 12h14"></path>',edit:'<path d="m4 16-.8 4.8L8 20l11-11-4-4L4 16Z"></path><path d="m13.5 6.5 4 4"></path>',save:'<path d="M5 4h12l3 3v13H4V4h1Z"></path><path d="M8 4v6h8V4M8 20v-7h8v7"></path>',back:'<path d="M19 12H5m6 6-6-6 6-6"></path>',download:'<path d="M12 3v12m-5-5 5 5 5-5M4 20h16"></path>',delete:'<path d="M4 7h16M10 11v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3"></path>',user:'<circle cx="12" cy="8" r="4"></circle><path d="M4 21a8 8 0 0 1 16 0"></path>',calendar:'<rect x="3" y="5" width="18" height="16" rx="2"></rect><path d="M16 3v4M8 3v4M3 10h18"></path>',location:'<path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"></path><circle cx="12" cy="10" r="2"></circle>',mail:'<rect x="3" y="5" width="18" height="14" rx="2"></rect><path d="m4 7 8 6 8-6"></path>',phone:'<path d="M6 3h4l2 5-3 2a15 15 0 0 0 5 5l2-3 5 2v4c0 1-1 2-2 2C10 19 5 14 4 5c0-1 1-2 2-2Z"></path>',help:'<circle cx="12" cy="12" r="9"></circle><path d="M9.5 9a2.6 2.6 0 1 1 4.4 1.9c-1.3 1.1-1.9 1.5-1.9 3.1M12 17.5v.1"></path>',home:'<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-6v-7h-4v7H4a1 1 0 0 1-1-1Z"></path>',arrow:'<path d="M5 12h14m-6-6 6 6-6 6"></path>'};
const icon=name=>{const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width','18');svg.setAttribute('height','18');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');svg.classList.add('ux-icon');svg.innerHTML=paths[name]||paths.arrow;return svg;};
const classify=text=>{const s=(text||'').toLowerCase();if(/search|find|lookup/.test(s))return'search';if(/filter|refine/.test(s))return'filter';if(/add|create|new|apply|submit|continue|proceed|book|register|sign up/.test(s))return'add';if(/edit|update|change|modify/.test(s))return'edit';if(/save|publish|confirm|done/.test(s))return'save';if(/back|previous|return/.test(s))return'back';if(/download|export/.test(s))return'download';if(/delete|remove|clear/.test(s))return'delete';if(/profile|account|user|member/.test(s))return'user';if(/date|calendar|depart|arrival|check.?in|check.?out/.test(s))return'calendar';if(/location|address|destination|place|city/.test(s))return'location';if(/email|mail/.test(s))return'mail';if(/phone|mobile|call/.test(s))return'phone';if(/help|faq|question|support/.test(s))return'help';if(/home/.test(s))return'home';if(/next|view|explore|details|open|more/.test(s))return'arrow';return null;};
const ensureBrand=()=>{const header=document.querySelector('header');if(!header)return;const brand=header.querySelector('.brand-home,a[aria-label*=home i],a[href="#/"],a[href="index.html"]')||header.querySelector('a');if(!brand)return;brand.classList.add('ux-brand');if(!brand.querySelector('img')&&logo){const image=document.createElement('img');image.src=logo.path;image.alt=logo.name||'Organization logo';image.className='ux-brand-logo';brand.prepend(image);}if(!brand.querySelector('img')&&!brand.querySelector('.ux-brand-mark')){const name=(brand.textContent||'Public service').trim();const initials=name.split(/\s+/).slice(0,2).map(word=>word[0]).join('').toUpperCase()||'UI';const mark=document.createElement('span');mark.className='ux-brand-mark';mark.setAttribute('aria-hidden','true');mark.textContent=initials;brand.prepend(mark);}};
const ensureHero=()=>{const hashRoute=location.hash.slice(1).split('?')[0];const isHome=hashRoute?hashRoute==='/':(/\/$/.test(location.pathname)||/\/index\.html?$/i.test(location.pathname));if(!isHome||!heroAsset)return;const feature=root.querySelector('[data-ui-role="hero"],.standard-home-hero,.ux-hero');if(!feature||feature.querySelector('img'))return;feature.classList.add('ux-hero');const figure=document.createElement('figure');figure.className='ux-hero-visual';const image=document.createElement('img');image.src=heroAsset.path;image.alt=heroAsset.alt||'';image.loading='eager';image.decoding='async';image.dataset.assetRole='standard-hero';figure.append(image);if(heroAsset.creator||heroAsset.license){const caption=document.createElement('figcaption');caption.className='ux-image-credit';caption.textContent=[heroAsset.creator,heroAsset.license].filter(Boolean).join(' · ');if(/^https:\/\//i.test(heroAsset.source_url)){const link=document.createElement('a');link.href=heroAsset.source_url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Source';caption.append(document.createTextNode(' · '),link);}figure.append(caption);}feature.append(figure);};
const decorate=()=>{
 ensureBrand();
 ensureHero();
 const content=root.children.length===1?root.firstElementChild:root;
 content.querySelectorAll?.('form').forEach(f=>{const search=f.matches('[role=search],[data-search]')||f.querySelector('input[type=search]');f.classList.toggle('ux-form',!search);});
 content.querySelectorAll?.('input:not([type=checkbox]):not([type=radio]):not([type=hidden]),select,textarea').forEach(e=>{const label=e.labels?.[0];if(!label||e.closest('.ux-field')||label.contains(e))return;const wrap=document.createElement('div');wrap.className='ux-field';label.before(wrap);wrap.append(label,e);});
 content.querySelectorAll?.('div,section,form').forEach(p=>{const fields=[...p.children].filter(e=>e.classList.contains('ux-field')&&e.querySelector('select,input'));if(fields.length>=2){p.classList.add('ux-filter-panel');const buttons=[...p.children].filter(e=>e.tagName==='BUTTON');if(buttons.length&&!p.querySelector('.ux-actions')){const row=document.createElement('div');row.className='ux-actions';p.append(row);buttons.forEach(b=>row.append(b));}}});
 content.querySelectorAll?.('ul,ol').forEach(list=>{if(list.closest('nav,footer,[role=menu]')||list.children.length<2)return;list.classList.add('ux-results');[...list.children].forEach(item=>item.classList.add('ux-result-card'));});
 content.querySelectorAll?.('button,a[href],input,select,textarea').forEach(el=>{if(el.querySelector('.ux-icon')||el.querySelector('svg')||el.querySelector('img')||el.matches('[aria-hidden=true]'))return;const label=el.matches('input,select,textarea')?(el.labels?.[0]?.textContent||el.getAttribute('aria-label')||el.getAttribute('placeholder')||''):el.textContent;const name=classify(label);if(!name)return;if(el.matches('input,select,textarea')){const target=el.labels?.[0];if(target&&!target.querySelector('.ux-icon'))target.prepend(icon(name));}else{el.classList.add('ux-icon-action');el.prepend(icon(name));}});
 content.querySelectorAll?.('.ux-result-card').forEach(card=>{if(card.querySelector('.ux-card-mark'))return;const heading=card.querySelector('h2,h3');const name=classify(heading?.textContent);if(name){const mark=icon(name);mark.classList.add('ux-card-mark');card.prepend(mark);}});
 const sections=[...content.querySelectorAll?.(':scope > section')||[]];const resultSection=sections.find(s=>s.querySelector('ul,ol')&&s.querySelector('input,select,[role=search]'));const detailSection=sections.find(s=>s!==resultSection&&!s.querySelector('ul,ol'));if(resultSection&&detailSection){content.classList.add('ux-discovery-layout');const disabled=[...content.querySelectorAll('button:disabled')];if(disabled.length&&!content.querySelector('.ux-selection-hint')){const hint=document.createElement('p');hint.className='ux-selection-hint';hint.setAttribute('role','status');hint.textContent='Choose an item from the list to enable the available actions.';content.append(hint);}}
};
decorate();window.__uiCompositionObserver=new MutationObserver(decorate);window.__uiCompositionObserver.observe(root,{childList:true,subtree:true});
})();'''.replace('LOGO',logo_json).replace('HERO',hero_json)


def apply_ui_composition(files, assets, technology, mode):
    if mode not in ('DBIM', 'STANDARD'):
        return files
    result = dict(files)
    if technology == 'HTML' and not any(re.search(r'<main\b[^>]*\bid=["\']main["\']', value, re.I)
                                        for name, value in result.items() if name.endswith('.html')):
        return files
    begin,end='/* UI_COMPOSITION_BEGIN */','/* UI_COMPOSITION_END */'
    script = begin+(composition_script(assets) if mode == 'DBIM' else standard_composition_script(assets))+end
    if technology == 'REACT':
        from app.services.refinement import embedded_pages,embedded_shared_shell
        entry = next(k for k,v in result.items() if k.endswith(('.jsx','.tsx')) and 'const pages' in v)
        pages,start,finish=embedded_pages(result[entry])
        source=result[entry][:start]+json.dumps(pages)+result[entry][finish:]
        shared=embedded_shared_shell(source)
        if shared:
            shell,shell_start,shell_end=shared
            shell['before']=group_navigation(shell['before'])
            source=source[:shell_start]+json.dumps(shell)+source[shell_end:]
        else:
            pages,start,finish=embedded_pages(source)
            for page in pages:page['content']=group_navigation(page['content'])
            source=source[:start]+json.dumps(pages)+source[finish:]
        source=re.sub(re.escape(begin)+r'.*?'+re.escape(end),'',source,flags=re.S)
        if '},[route]);const page=' not in source:raise ValueError('Cannot safely attach UI composition to this React structure')
        result[entry]=source.replace('},[route]);const page=',script+'},[route]);const page=',1)
    else:
        for name,source in result.items():
            if name.endswith('.html'):result[name]=group_navigation(source)
        result['app.js']=re.sub(re.escape(begin)+r'.*?'+re.escape(end),'',result.get('app.js',''),flags=re.S)+script
    css_begin,css_end='/* COMPOSITION_CSS_BEGIN */','/* COMPOSITION_CSS_END */'
    css=re.sub(re.escape(css_begin)+r'.*?'+re.escape(css_end),'',result.get('styles.css',''),flags=re.S)
    result['styles.css']=css+css_begin+(CSS if mode == 'DBIM' else STANDARD_CSS)+css_end
    return result
