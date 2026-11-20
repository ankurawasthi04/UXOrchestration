"""Local UI generator and a requirements-driven page plan."""
import html
import json
import re
from urllib.parse import urlsplit, urlunsplit


_NON_NAV_ROLE = re.compile(r"(?:^|[ /_-])(?:loading|empty|error|success|failure|retry|status|confirmation|receipt|checkout|payment|processing|result|detail|details|showtime|showtimes|seat|seats|selection|select|verification|verify|edit|create|new|submit|cancel|refund|recovery|reset|step|wizard)(?:$|[ /_-])", re.I)
_SUPPORT_ROLE = re.compile(r"help|support|contact|feedback|accessibility", re.I)
_INFORMATION_ROLE = re.compile(r"policy|privacy|terms|about|legal|sitemap|related", re.I)


def _portal_logo_url(plan: dict, mode: str) -> str | None:
    """Use the inspected portal's same-origin logo in Standard extensions."""
    if str(mode).upper() != 'STANDARD':
        return None
    extension = plan.get('portal_extension')
    if not isinstance(extension, dict) or not extension.get('enabled'):
        return None
    profile = extension.get('profile') if isinstance(extension.get('profile'), dict) else {}
    origin = urlsplit(str(profile.get('origin') or ''))
    if origin.scheme != 'https' or not origin.hostname:
        return None
    for asset in profile.get('assets', []):
        if not isinstance(asset, dict) or asset.get('kind') != 'image':
            continue
        value = str(asset.get('url') or '')
        if not re.search(r'(?i)(?:^|[/_-])(?:logo|wordmark|brand)(?:[/_.-]|$)', value):
            continue
        parsed = urlsplit(value if value.startswith('https://') else urlunsplit((origin.scheme, origin.netloc, value, '', '')))
        if (parsed.scheme != 'https' or parsed.hostname != origin.hostname or parsed.port != origin.port
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or not re.search(r'(?i)\.(?:svg|png|jpe?g|webp)$', parsed.path)):
            continue
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, '', ''))
    return None


def _page_is_public(page: dict) -> bool:
    return str(page.get('audience', 'public')).casefold() != 'staff'


def _page_is_flow_state(page: dict) -> bool:
    return bool(_NON_NAV_ROLE.search(str(page.get('route', ''))) or
                _NON_NAV_ROLE.search(str(page.get('title', ''))))


def _primary_navigation_pages(pages: list[dict], navigation_plan: dict | None = None) -> tuple[list[dict], list[dict]]:
    """Keep global navigation focused on planned product destinations."""
    by_route = {p.get('route'): p for p in pages}
    if isinstance(navigation_plan, dict) and isinstance(navigation_plan.get('primary_navigation'), list):
        selected = [by_route[item['route']] for item in navigation_plan['primary_navigation']
                    if isinstance(item, dict) and item.get('route') in by_route]
        overflow = [by_route[item['route']] for item in navigation_plan.get('secondary_navigation', [])
                    if isinstance(item, dict) and item.get('route') in by_route]
        return selected, overflow
    public_pages = [p for p in pages if _page_is_public(p) and not _page_is_flow_state(p)]
    candidates = [p for p in public_pages if p.get('route') == '/' or
                  str(p.get('route', '')).strip('/').count('/') == 0]
    overflow = [p for p in public_pages if p not in candidates]
    candidates.extend(overflow)
    primary, overflow = candidates[:6], candidates[6:]
    return primary, overflow


def _footer_groups(pages: list[dict]) -> list[tuple[str, list[dict]]]:
    """Use compact, public-facing footer groups; deep flow screens stay in their task journey."""
    public_pages = [p for p in pages if _page_is_public(p) and not _page_is_flow_state(p)]
    explore = [p for p in public_pages if p.get('route') != '/' and
               not _SUPPORT_ROLE.search(str(p.get('title', ''))) and
               not _INFORMATION_ROLE.search(str(p.get('title', ''))) and
               str(p.get('route', '')).strip('/').count('/') == 0]
    support = [p for p in public_pages if _SUPPORT_ROLE.search(str(p.get('title', '')))]
    info = [p for p in public_pages if _INFORMATION_ROLE.search(str(p.get('title', '')))]
    return [(name, items) for name, items in (
        ('Explore', explore), ('Help and support', support),
        ('Information', info)) if items]


def plan_pages(requirements: str) -> list[dict]:
    pages = [{"title": "Home", "path": "index.html", "route": "/"}]
    matches = re.findall(r"(?:pages?|screens?)\s*:\s*([^\n.]+)", requirements, re.I)
    names = [name.strip(" -•") for match in matches for name in re.split(r",|;|\band\b", match)]
    if not names:
        names = [name for name in ("Services", "Dashboard", "Application", "Profile", "Contact", "About", "Login") if re.search(r"\b" + name + r"\b", requirements, re.I)]
    seen = {"home", "index"}
    for name in names[:15]:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if not slug or slug in seen:
            continue
        seen.add(slug)
        pages.append({"title": name[:80], "path": slug + ".html", "route": "/" + slug})
    return pages


def generate_project(requirements: str, mode: str, plan: dict) -> dict[str, str]:
    if mode == "DBIM" and plan.get("identity"):
        plan = dict(plan, project_name=plan["identity"].get("department") or plan["identity"].get("ministry") or plan.get("project_name"))
    title = html.escape(plan.get("project_name") or "Generated site", quote=True)
    pages = [dict(p) for p in (plan.get("page_manifest") or plan_pages(requirements))]
    available_routes = set(plan.get('version_scope', {}).get('available_routes', []))
    if plan.get('version_scope'):
        available_routes.update(plan.get('version_scope', {}).get('routes', []))
    shell_pages = [page for page in pages if not plan.get('version_scope') or page.get('route') in available_routes]
    support = ["Website Policies", "Privacy Policy", "Terms of Use", "Hyperlink Policy", "Copyright Policy", "Sitemap", "Related Links", "Help", "Feedback", "Contact"] if mode == "DBIM" else []
    for name in support:
        slug = name.lower().replace(" ", "-")
        if not any(p["title"].lower() == name.lower() or p['route']=='/'+slug for p in pages):
            pages.append({"title": name, "path": slug + ".html", "route": "/" + slug})
    nav_pages, nav_overflow = _primary_navigation_pages(shell_pages, plan.get('navigation_plan'))
    primary_routes = ({p.get('route') for p in nav_pages + nav_overflow}
                      if isinstance(plan.get('navigation_plan'), dict)
                      else {p.get('route') for p in pages})
    public = plan.get("public_content", {})
    technology = plan.get("ui_technology", "HTML")
    tokens = plan.get("design_tokens", {}) if mode == "DBIM" else {}
    primary = tokens.get("primary_palettes", {}).get("Blue", ["#245b49"])[0]
    standard_theme = plan.get('agent_prompts',{}).get('global_brief',{}).get('visual_system',{}).get('theme_tokens',{}) if mode == 'STANDARD' else {}
    design = plan.get('agent_prompts',{}).get('global_brief',{}).get('visual_system',{}).get('design_system',{}) if mode == 'STANDARD' else {}
    radius = design.get('radius') or {'sm': 10, 'md': 16, 'lg': 24}
    space = design.get('spacing_px') or [4, 8, 12, 16, 24, 32, 48]
    font_stack = design.get('font_stack') or 'ProjectFont,Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif'
    portal_font = standard_theme.get('portal_font_family')
    if isinstance(portal_font, str) and re.fullmatch(r"[A-Za-z0-9 ,_'\"-]{1,120}", portal_font):
        font_stack = portal_font + ',Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif'
    primary = standard_theme.get('primary', primary)
    logo = next((a for a in plan.get("assets", []) if a.get("category") == "logo"), None)
    portal_logo = None if logo else _portal_logo_url(plan, mode)
    brand_words=str(plan.get('project_name') or 'Generated site').strip().split()
    brand_initials=''.join(word[0] for word in brand_words[:2] if word)[:2].upper() or 'UI'
    font = next((a for a in plan.get("assets", []) if a.get("category") == "font"), None)
    font_css = "@font-face{font-family:ProjectFont;src:url('./" + font["path"] + "')}" if font else ""
    css = font_css + """*{box-sizing:border-box}body{margin:0;font-family:ProjectFont,Arial,sans-serif;color:#202b35;background:#f5f7fa;font-size:16px;line-height:1.5}a{color:var(--primary)}header,footer{background:white;padding:24px max(24px,calc((100% - 1120px)/2));border-bottom:1px solid #ddd}header{border-top:6px solid var(--primary)}header img{max-width:180px;max-height:72px}nav{display:flex;flex-wrap:wrap;gap:20px;margin-top:16px}main{max-width:1120px;margin:40px auto;padding:0 24px;min-height:55vh}h1{font-size:clamp(28px,4vw,44px);line-height:1.2}h2{font-size:24px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:20px}.card,form{padding:24px;background:white;border:1px solid #ddd;border-radius:8px}label{display:block;margin:16px 0}input,textarea,button{font:inherit;padding:12px;width:100%;border:1px solid #777;border-radius:4px}button{background:var(--primary);color:white;cursor:pointer}a:focus-visible,button:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid #c67b00;outline-offset:3px}.skip{position:absolute;left:-9999px}.skip:focus{left:16px;top:16px;background:white;padding:12px}footer{margin-top:40px;border-top:1px solid #ddd}small{display:block}.mock{background:#fff4d5;padding:12px;border-left:4px solid #a46600}"""
    css += ":root{--primary:" + primary + "}"
    if mode=='STANDARD':
        css += ':root{--surface:#FFFFFF;--ink:#202b35;--soft:#e2e8f0;--muted:#64748b}main :is(input,select,textarea){background:var(--surface);color:var(--ink);border:1px solid var(--muted);min-height:44px}main :is(input[type=checkbox],input[type=radio]){width:auto;min-height:0}'
        css += ':root{--primary:'+primary+';--surface:#FFFFFF;--ink:#17212B;--soft:#F2F5F8;--muted:#596878;--line:#D8E0E8}body{font-family:ProjectFont,Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:#F7F9FC;line-height:1.6}header,footer{padding:0;border:0}main{width:min(1200px,100%);max-width:1200px;margin:0 auto;padding:clamp(28px,5vw,64px) 28px;min-height:55vh}main h1{font-size:clamp(2rem,4vw,3.25rem);letter-spacing:-.035em;line-height:1.12;margin:0 0 18px}main h2{font-size:clamp(1.25rem,2vw,1.7rem);letter-spacing:-.02em;margin:0 0 14px}main p{max-width:72ch}main section{margin:0 0 32px}main :is(input,select,textarea){background:var(--surface);color:var(--ink);border:1px solid #B8C3CF;border-radius:8px;min-height:46px;padding:10px 13px;box-shadow:0 1px 2px rgba(20,35,50,.04)}main textarea{min-height:120px}main button{width:auto;min-height:46px;padding:11px 18px;border:1px solid transparent;border-radius:8px;background:var(--primary);color:white;font:inherit;font-weight:650;cursor:pointer;transition:transform .16s ease,box-shadow .16s ease}main button:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 7px 18px rgba(20,35,50,.16)}main button:disabled{opacity:.55;cursor:not-allowed}main :is(a,button,input,select,textarea,summary):focus-visible{outline:3px solid var(--primary);outline-offset:3px}.standard-site-header{position:relative;z-index:10}.standard-site-footer{box-shadow:0 -8px 32px rgba(20,35,50,.04)}.footer-group{min-width:0}.footer-group nav a{width:fit-content}.footer-more{margin-top:10px}.footer-more summary{cursor:pointer;font-weight:600}.navigation-band{position:relative;z-index:11}.navigation-band .primary-nav>details>div{left:0;right:auto;background:var(--surface)}.primary-nav>details>summary{display:inline-flex;align-items:center;min-height:52px;padding:12px 14px;color:var(--ink);font-weight:600;cursor:pointer}.ux-selection-hint{grid-column:1/-1;margin:0;padding:10px 14px;border-left:3px solid var(--primary);background:var(--soft);border-radius:0 6px 6px 0;color:var(--ink)}@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto!important;transition:none!important;animation:none!important}}@media(max-width:700px){main{padding:28px 18px}}'
        css += '.standard-site-header{padding:0;background:var(--surface);border:0;border-bottom:1px solid var(--soft);box-shadow:0 6px 22px #172b3a0b}.brand-row{max-width:1200px;margin:auto;padding:20px 28px}.brand-home{display:inline-flex;align-items:center;gap:14px;color:var(--ink);font-size:1.2rem;font-weight:700;text-decoration:none}.brand-home img{display:block;width:auto;max-width:180px;max-height:64px;object-fit:contain}.navigation-band{border-top:1px solid var(--soft);background:var(--surface)}.primary-nav{max-width:1200px;margin:0 auto;padding:0 28px;display:flex;align-items:center;gap:6px}.primary-nav a{display:inline-flex;align-items:center;min-height:52px;padding:12px 14px;color:var(--ink);font-weight:600;text-decoration:none;border-bottom:3px solid transparent}.primary-nav a:hover,.primary-nav a[aria-current="page"]{color:var(--primary);border-bottom-color:var(--primary);background:var(--soft)}.menu-toggle{display:none;max-width:1200px;width:calc(100% - 32px);margin:8px 16px;padding:12px 16px;text-align:left;background:var(--surface);color:var(--ink);border:1px solid var(--soft);border-radius:8px}.standard-site-footer{margin-top:64px;background:#172b3a;color:#f8fafc;border:0;padding:40px max(24px,calc((100% - 1144px)/2)) 28px}.standard-site-footer a{color:#f8fafc}.footer-top{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:28px}.footer-group h2{margin:0 0 12px;font-size:1rem}.footer-group nav{display:grid;gap:8px;margin:0}.footer-bottom{border-top:1px solid #ffffff38;margin-top:28px;padding-top:18px}.standard-home-hero{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(220px,.8fr);align-items:center;gap:clamp(24px,5vw,64px);padding:clamp(28px,6vw,72px);margin:0 0 40px;border-radius:20px;background:linear-gradient(120deg,#eef5f2,#f6f8fb);overflow:hidden}.standard-home-hero h1{font-size:clamp(2rem,4vw,3.25rem);line-height:1.1;max-width:18ch}.standard-home-hero p{max-width:62ch;color:var(--muted);font-size:1.1rem;line-height:1.65}.standard-home-art img{display:block;width:100%;height:auto;max-height:360px;object-fit:contain;border-radius:14px}.external-asset-credit{display:block;margin-top:6px;color:var(--muted);font-size:.75rem;line-height:1.4}.external-asset-credit a{color:inherit;text-decoration:underline}@media(max-width:700px){.brand-row{padding:16px}.navigation-band.menu-ready .menu-toggle{display:block}.navigation-band.menu-ready .primary-nav{display:none;padding:4px 16px 14px;flex-direction:column;align-items:stretch}.navigation-band.menu-ready.is-open .primary-nav{display:flex}.primary-nav a{min-height:46px;border-bottom:0;border-left:3px solid transparent}.primary-nav a[aria-current="page"]{border-left-color:var(--primary)}.standard-site-footer{padding:32px 20px}.standard-home-hero{grid-template-columns:1fr;padding:24px;border-radius:12px}.standard-home-art img{max-height:230px}}'
        if standard_theme:
            css += ':root{--primary:'+standard_theme['primary']+';--primary-hover:'+standard_theme['primary_hover']+';--accent:'+standard_theme['accent']+';--page:'+standard_theme['canvas']+';--surface:'+standard_theme['surface']+';--ink:'+standard_theme['ink']+';--muted:'+standard_theme['muted']+';--line:'+standard_theme['border']+';--soft:'+standard_theme['soft']+';--success:'+standard_theme['success']+';--warning:'+standard_theme['warning']+';--error:'+standard_theme['error']+';--radius-sm:'+str(radius['sm'])+'px;--radius-md:'+str(radius['md'])+'px;--radius-lg:'+str(radius['lg'])+'px;--shadow-sm:0 2px 8px rgba(28,33,64,.06);--shadow-md:0 14px 38px rgba(28,33,64,.10);'+''.join('--space-'+str(index+1)+':'+str(value)+'px;' for index,value in enumerate(space[:7]))+'}body{font-family:'+font_stack+';background:var(--page);color:var(--ink)}main :is(input,select,textarea){border-color:var(--line);border-radius:var(--radius-sm);box-shadow:var(--shadow-sm)}main button{border-radius:var(--radius-sm);background:var(--primary);box-shadow:var(--shadow-sm)}main button:hover:not(:disabled){background:var(--primary-hover)}main :is(a,button,input,select,textarea,summary):focus-visible{outline-color:var(--accent)}.brand-row{padding-top:24px;padding-bottom:24px}.primary-nav a{border-radius:10px 10px 0 0}.primary-nav a:hover,.primary-nav a[aria-current="page"]{background:var(--soft)}.standard-site-footer{background:var(--ink);color:var(--surface)}.standard-site-footer a{color:var(--surface)}.footer-bottom{border-color:color-mix(in srgb,var(--surface) 24%,transparent)}.standard-home-hero{background:linear-gradient(128deg,var(--soft),var(--surface));box-shadow:var(--shadow-sm)}main .card{border:1px solid var(--line);border-radius:var(--radius-md);box-shadow:var(--shadow-sm);transition:transform .2s ease,box-shadow .2s ease,border-color .2s ease}main a.card:hover,main .card:hover{transform:translateY(-3px);border-color:var(--primary);box-shadow:var(--shadow-md)}main .card :is(h2,h3){color:var(--ink)}main .card p{color:var(--muted)}@media(prefers-reduced-motion:reduce){main .card,main button{transition:none!important}}'
        portal = plan.get('portal_extension', {}).get('profile', {}) if isinstance(plan.get('portal_extension'), dict) else {}
        desktop_shell = next((item.get('regions', {}) for item in portal.get('shell_patterns', []) if item.get('viewport') == 'desktop'), {})
        def safe_observed_color(value):
            return value if isinstance(value, str) and re.fullmatch(r'(?:#[0-9a-fA-F]{3,8}|rgba?\([\d.,%\s]+\))', value) else None
        header_observed = desktop_shell.get('header', {})
        nav_observed = desktop_shell.get('nav', {})
        footer_observed = desktop_shell.get('footer', {})
        header_bg = safe_observed_color(header_observed.get('background'))
        header_fg = safe_observed_color(header_observed.get('color'))
        nav_bg = safe_observed_color(nav_observed.get('background'))
        nav_fg = safe_observed_color(nav_observed.get('color'))
        footer_bg = safe_observed_color(footer_observed.get('background'))
        footer_fg = safe_observed_color(footer_observed.get('color'))
        shell_css = []
        if header_bg: shell_css.append('header.standard-site-header,.brand-row{background:'+header_bg+'}')
        if header_fg: shell_css.append('.brand-home{color:'+header_fg+'}')
        if nav_bg: shell_css.append('.navigation-band,.primary-nav{background:'+nav_bg+'}')
        if nav_fg: shell_css.append('.primary-nav a{color:'+nav_fg+'}')
        if footer_bg: shell_css.append('.standard-site-footer{background:'+footer_bg+'}')
        if footer_fg: shell_css.append('.standard-site-footer,.standard-site-footer a{color:'+footer_fg+'}')
        if shell_css: css += ''.join(shell_css)
    if mode == 'DBIM':
        # Use the source palette for every colour in this local DBIM template.
        palette = tokens.get('primary_palettes', {}).get('Blue', ['#162F6A', '#214AAB', '#5279D7', '#A3BBF3', '#D2DFFF'])
        for old, new in {'#202b35':'#150202', '#f5f7fa':'#FFFFFF', '#ddd':'#EBEAEA', '#777':palette[0], '#c67b00':palette[1] if len(palette) > 1 else palette[0], '#fff4d5':palette[-1], '#a46600':palette[0]}.items():
            css = css.replace(old, new)
        for platform in ('desktop', 'mobile'):
            scale = {t.get('scale_type'):t.get('size_px') for t in tokens.get('typography', []) if t.get('platform') == platform}
            styles = ''.join(selector + '{font-size:' + str(scale[label]) + 'px}' for selector,label in [('h1','Heading 1'),('h2','Heading 2'),('h3','Heading 3 / Subtitle'),('body','Paragraph 1'),('small','Small Text 1')] if isinstance(scale.get(label), (int,float)))
            css += styles if platform == 'desktop' else '@media(max-width:700px){' + styles + '}'

    js = "document.querySelectorAll('form:not([data-search])').forEach(f=>f.addEventListener('submit',e=>{e.preventDefault();f.querySelector('[role=status]').textContent='This service is currently unavailable. Please try again later.'}));"
    if plan.get('screen_contract'):
        js = ''
    visual = next((a for a in plan.get('assets', []) if a.get('category') in ('banner', 'illustration')), None)
    body_pages = []
    for page in pages:
        heading = html.escape(page["title"])
        summary = html.escape(str(public.get(page["route"], "")))
        cards = ('<section class="primary-tasks" aria-label="Explore main sections"><div class="cards">' + ''.join('<a class="card" href="' + html.escape(p["path"], quote=True) + '"><h2>' + html.escape(p["title"]) + '</h2><p>Explore ' + html.escape(p["title"].lower()) + '</p></a>' for p in pages if p != page and p.get('route') in primary_routes) + '</div></section>') if page.get('route') == '/' else ''
        form = '<form><h2>' + heading + '</h2><label>Name<input name="name" required autocomplete="name"></label><label>Email<input name="email" type="email" required autocomplete="email"></label><label>Details<textarea name="details" required></textarea></label><button type="submit">Continue</button><p role="status" aria-live="polite"></p></form>' if re.search(r'application|contact|login|register|form', page['title'], re.I) else ''
        hero = '<img style="max-width:100%;height:auto" src="' + html.escape(visual['path'], quote=True) + '" alt="">' if visual and page['route'] == '/' else ''
        body_pages.append(hero + '<h1>' + heading + '</h1><p>' + summary + '</p>' + form + cards)
    nav_links = ''.join('<a href="' + html.escape(p['path'],quote=True) + '">' + html.escape(p['title']) + '</a>' for p in nav_pages)
    if nav_overflow:
        nav_links += '<details><summary>More</summary><div>' + ''.join('<a href="' + html.escape(p['path'],quote=True) + '">' + html.escape(p['title']) + '</a>' for p in nav_overflow) + '</div></details>'
    nav = '<div class="navigation-band"><button class="menu-toggle" type="button" aria-expanded="false" aria-controls="primary-navigation" data-menu>Menu</button><nav id="primary-navigation" class="primary-nav" aria-label="Main navigation">' + nav_links + '</nav></div>'
    if logo:
        brand = '<img src="' + html.escape(logo['path'],quote=True) + '" alt="' + title + ' logo"><strong>' + title + '</strong>'
    elif portal_logo:
        brand = '<img src="' + html.escape(portal_logo,quote=True) + '" alt="' + title + ' logo"><strong>' + title + '</strong>'
    else:
        brand = ('<span class="brand-mark" aria-hidden="true">' + html.escape(brand_initials) + '</span>' if mode == 'STANDARD' else '') + '<strong>' + title + '</strong>'
    ownership = '<p>' + html.escape(str(public['ownership'])) + '</p>' if public.get('ownership') else ''
    updated = '<p>Last updated: ' + html.escape(str(public['last_updated'])) + '</p>' if public.get('last_updated') else ''
    if mode=='STANDARD':
        groups=_footer_groups(shell_pages)
        def render_footer_group(label, items):
            visible, overflow=items[:6], items[6:]
            def links(rows):
                return ''.join('<a href="'+html.escape(p['path'],quote=True)+'">'+html.escape(p['title'])+'</a>' for p in rows)
            more='<details class="footer-more"><summary>Show '+str(len(overflow))+' more</summary><nav aria-label="More '+html.escape(label.lower())+'">'+links(overflow)+'</nav></details>' if overflow else ''
            return '<section class="footer-group"><h2>'+html.escape(label)+'</h2><nav aria-label="'+html.escape(label)+'">'+links(visible)+'</nav>'+more+'</section>'
        footer='<footer class="standard-site-footer"><div class="footer-top">'+''.join(render_footer_group(label,items) for label,items in groups)+'</div>'+('<div class="footer-bottom">'+ownership+updated+'</div>' if ownership or updated else '')+'</footer>'
    else:
        footer_links = '<nav aria-label="Footer navigation">' + ''.join('<a href="' + p['path'] + '">' + html.escape(p['title']) + '</a>' for p in shell_pages if p['title'] in support or p['route'] == '/') + '</nav>'
        footer = '<footer>' + footer_links + ownership + updated + '</footer>'
    controls = ''
    if mode == 'DBIM':
        css += 'footer{background:var(--primary);color:#FFFFFF}footer a{color:#FFFFFF}.utility{display:flex;flex-wrap:wrap;align-items:center;gap:12px}.utility button{width:auto}.utility input{width:auto}.utility form{padding:0;border:0}.utility label{margin:0}.search-results{list-style:none;padding:0}a:hover{text-decoration:underline}button:hover{filter:brightness(.9)}button:disabled{opacity:.6;cursor:default}.breadcrumb{margin-bottom:24px}header{position:sticky;top:0;z-index:2}header:has(.utility){padding-top:12px}'
        controls = '<div class="utility"><a href="#main">Skip to content</a><label class="language-control current-language"><span class="language-icon" aria-hidden="true"></span><span class="sr-only">Language / भाषा</span><select data-language aria-label="Language / भाषा"><option value="en" lang="en">English</option><option value="hi" lang="hi">हिन्दी</option></select></label><button type="button" data-text="decrease" aria-label="A− Decrease text size">A−</button><button type="button" data-text="reset" aria-label="A Reset text size">A</button><button type="button" data-text="increase" aria-label="A+ Increase text size">A+</button><form data-search><label>Search<input name="query" type="search" placeholder="Search this portal" required></label><button type="submit">Search</button><ul class="search-results" aria-live="polite"></ul></form></div>'
    interactions = "document.querySelectorAll('[data-text]').forEach(b=>b.onclick=()=>{let z=Number(document.body.dataset.zoom||1);z=b.dataset.text==='reset'?1:Math.max(.8,Math.min(1.5,z+(b.dataset.text==='increase'?.1:-.1)));document.body.dataset.zoom=z;document.body.style.zoom=z});document.querySelectorAll('[data-search]').forEach(f=>f.onsubmit=e=>{e.preventDefault();const q=f.elements.query.value.toLowerCase();const results=f.querySelector('ul');results.replaceChildren();const seen=new Set();document.querySelectorAll('nav[aria-label=\"Main navigation\"] a,footer nav a').forEach(a=>{if(!seen.has(a.getAttribute('href'))&&a.textContent.toLowerCase().includes(q)){seen.add(a.getAttribute('href'));const li=document.createElement('li');li.append(a.cloneNode(true));results.append(li)}});if(!results.children.length)results.textContent='No pages found.'});"
    if mode == 'DBIM':
        interactions += "document.querySelectorAll('[data-menu]').forEach(b=>{const band=b.closest('.navigation-band');band.classList.add('menu-ready');const close=()=>{band.classList.remove('is-open');b.setAttribute('aria-expanded','false')};b.onclick=()=>{const open=b.getAttribute('aria-expanded')!=='true';band.classList.toggle('is-open',open);b.setAttribute('aria-expanded',String(open))};band.onkeydown=e=>{if(e.key==='Escape'&&b.getAttribute('aria-expanded')==='true'){close();b.focus()}};band.querySelectorAll('a').forEach(a=>a.addEventListener('click',close))});document.querySelectorAll('a[href=\"#main\"]').forEach(a=>a.onclick=e=>{e.preventDefault();const main=document.getElementById('main');main.focus();main.scrollIntoView()});"
    elif mode=='STANDARD':
        interactions += "document.querySelectorAll('[data-menu]').forEach(b=>{const band=b.closest('.navigation-band');band.classList.add('menu-ready');const close=()=>{band.classList.remove('is-open');b.setAttribute('aria-expanded','false')};b.onclick=()=>{const open=b.getAttribute('aria-expanded')!=='true';band.classList.toggle('is-open',open);b.setAttribute('aria-expanded',String(open))};band.onkeydown=e=>{if(e.key==='Escape'&&b.getAttribute('aria-expanded')==='true'){close();b.focus()}};band.querySelectorAll('a').forEach(a=>a.addEventListener('click',close))});"
    if mode == 'DBIM':
        from app.services.ui_language import language_script
        interactions += language_script()
    js += interactions
    for i, page in enumerate(pages):
        if mode == 'DBIM':
            body_pages[i] = '<nav class="breadcrumb" aria-label="Breadcrumb"><a href="index.html">Home</a>' + ('<span aria-current="page">' + html.escape(page['title']) + '</span>' if page['route'] != '/' else '') + '</nav>' + body_pages[i]
        if page['title'] == 'Website Policies':
            body_pages[i] = '<h1>Website Policies</h1><ul>' + ''.join('<li><a href="' + p['path'] + '">' + html.escape(p['title']) + '</a></li>' for p in pages if p['title'] in ('Privacy Policy', 'Terms of Use', 'Hyperlink Policy', 'Copyright Policy')) + '</ul>'
        if page['title'] == 'Help' and not public.get(page['route']):
            body_pages[i] = '<h1>Help</h1><h2>Finding information</h2><p>Use the navigation or search to find a page. The sitemap lists all pages.</p><h2>Accessibility</h2><p>Use the text-size controls to adjust the display. Use the Tab key to move between links and controls, and the skip link to reach the main content.</p>'
        if page['title'] == 'Sitemap':
            body_pages[i] = '<h1>Sitemap</h1><ul><li><a href="index.html">Home</a><ul>' + ''.join('<li><a href="' + p['path'] + '">' + html.escape(p['title']) + '</a></li>' for p in pages if p['route'] != '/') + '</ul></li></ul>'
    header_markup = controls + ('<div class="brand-row"><a class="brand-home" href="index.html" aria-label="'+title+' home">'+brand+'</a></div>' if mode=='STANDARD' else brand) + nav
    if mode == 'DBIM':
        from app.services.dbim_layout import render_dbim
        layout_css, body_pages, header_markup, footer = render_dbim(pages, support, plan, body_pages, controls, footer)
        css += layout_css
    files = {"styles.css": css, "app.js": js}
    for page, body in zip(pages, body_pages):
        page_header = header_markup
        nav_match=re.search(r'(<nav\b(?=[^>]*(?:id="primary-navigation"|aria-label="Main navigation"))[^>]*>)(.*?)(</nav>)',page_header,re.S|re.I)
        if nav_match:
            nav_content=re.sub(r'(<a\b(?=[^>]*href="'+re.escape(page['path'])+r'")[^>]*)(>)',r'\1 aria-current="page"\2',nav_match[2],count=1)
            page_header=page_header[:nav_match.start(2)]+nav_content+page_header[nav_match.end(2):]
        files[page['path']] = '<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + html.escape(page['title']) + ' | ' + title + '</title><link rel="stylesheet" href="styles.css"></head><body><a class="skip" href="#main">Skip to content</a><header'+(' class="standard-site-header"' if mode=='STANDARD' else '')+'>' + page_header + '</header>' + ('<p class="language-note" data-language-note hidden role="status" lang="hi">कुछ सामग्री केवल अंग्रेज़ी में उपलब्ध है।</p>' if mode == 'DBIM' else '') + '<main id="main" tabindex="-1">' + body + '</main>' + footer + '<script src="app.js"></script></body></html>'
    if technology == 'REACT':
        content = [files[p['path']].split('<body>')[1].split('</body>')[0].replace('<script src="app.js"></script>', '') for p in pages]
        routes_by_path={p['path']:p['route'] for p in pages}
        content = [re.sub(r'href="([^"?#]+\.html)(\?[^"#]*)?"',
                         lambda m:'href="#'+routes_by_path[m[1]]+(m[2] or '')+'"' if m[1] in routes_by_path else m[0],c) for c in content]
        files = {"styles.css": css, "src/main.jsx": "import React, {useEffect,useState} from 'react';import {createRoot} from 'react-dom/client';import '../styles.css';\nconst pages=" + json.dumps([{**p, 'content': c} for p,c in zip(pages,content)]) + ";\nfunction App(){const [route,setRoute]=useState(location.hash.slice(1)||'/');useEffect(()=>{const update=()=>{const next=location.hash.slice(1);if(next.startsWith('/'))setRoute(next)};addEventListener('hashchange',update);return()=>removeEventListener('hashchange',update)},[]);useEffect(()=>{document.querySelectorAll('form:not([data-search])').forEach(f=>f.onsubmit=e=>{e.preventDefault();f.querySelector('[role=status]').textContent='This service is currently unavailable. Please try again later.'});" + interactions + "},[route]);const page=pages.find(p=>p.route===route)||pages[0];useEffect(()=>{document.title=page.title+' | '+" + json.dumps(html.unescape(title)) + "},[route]);return <div dangerouslySetInnerHTML={{__html:page.content}}/>}createRoot(document.getElementById('root')).render(<App/>);",
                 "index.html": '<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + title + '</title></head><body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body></html>',
                 "package.json": json.dumps({"name":"generated-ui","version":"1.0.0","type":"module","scripts":{"dev":"vite","build":"vite build"},"dependencies":{"react":"^19.0.0","react-dom":"^19.0.0"},"devDependencies":{"vite":"^6.4.3"}})}
    if plan.get('screen_contract') and technology == 'REACT':
        files['src/main.jsx'] = re.sub(r"document\.querySelectorAll\('form:not\(\[data-search\]\)'\)\.forEach\(f=>f\.onsubmit=e=>\{.*?\}\);", '', files['src/main.jsx'])
    if mode == 'DBIM':
        from app.services.ui_language import language_report
        files['language-report.json'] = json.dumps(language_report(), ensure_ascii=False, indent=2)
    files['pages.json'] = json.dumps({"technology":technology,"pages":pages}, indent=2)
    files['README.md'] = ('Run npm install, then npm run dev. Build with npm run build.\n' if technology == 'REACT' else 'Serve this directory with a static HTTP server and open index.html.\n') + 'Mock data only. Review requirements and standards before production use.\n'
    return files


def reject_instruction_leaks(files: dict[str, str], requirements: str, approved_content: list[str] | None = None) -> None:
    """Reject identifiable copied instructions before publishing a preview."""
    sources = '\n'.join(value for name, value in files.items() if name.endswith(('.html', '.jsx', '.tsx', '.js', '.ts')))
    sources = html.unescape(sources).lower()
    forbidden = ('interactive prototype using mock data', 'backend services are not connected', 'dbim-guided prototype', 'system prompt:', 'agent instructions:', 'execution_plan', 'hidden reasoning:', 'owner-supplied clarifications', 'owner-supplied answer:', 'approved project asset references:')
    approved_lines={line.strip().lower() for content in (approved_content or []) for line in content.splitlines()}
    copied = [line.strip().lower() for line in requirements.splitlines() if len(line.strip()) >= 80 and line.strip().lower() not in approved_lines]
    if any(text in sources for text in (*forbidden, *copied)):
        raise ValueError('Generated UI contains copied requirements or internal instructions; regenerate before preview/export')
