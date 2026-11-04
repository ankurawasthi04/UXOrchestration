"""Curated design references, kept separate from normative DBIM/GIGW rules."""
import json
import re
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1] / 'template_knowledge' / 'repository.json'
HOME_FAMILIES = {'ministry-home', 'portal-home', 'department-gateway', 'scheme-discovery', 'service-home', 'news-list', 'research-detail', 'recruitment', 'tender-list'}


def standard_template_references(pages: list[dict]) -> dict:
    """Generic SRS-led visual guidance, kept separate from DBIM examples/rules."""
    assignments=[{'route':page.get('route'),'title':page.get('title'),
                  'reference_family':'standard-homepage' if page.get('route')=='/' else 'standard-interior',
                  'status':'advisory','note':'Adapt this composition to the source requirements and supplied assets.'}
                 for page in pages]
    return {'repository_version':'standard-ui-2','authority':'Non-normative layout guidance for Standard UI generation; not a compliance standard.',
            'primary_family':'standard-homepage','selection_method':'Route-role composition; content and controls come from the SRS.',
            'review_required':True,'page_assignments':assignments,
            'page_templates':[
                {'id':'standard-homepage','purpose':'A polished public entry page for the product defined by the SRS.',
                 'render_contract':{'shared_shell_order':['brand-header','primary-navigation','page-content','grouped-footer'],
                    'core_home_order':['featured-introduction-if-supported','source-backed-purpose-sections','primary-user-tasks','footer'],
                    'visual_composition':{'brand_header':'A clear, compact brand and project name using supplied identity assets when available.',
                        'primary_navigation':'A persistent horizontal desktop menu with active-page state and a compact keyboard-operable mobile menu.',
                        'featured_introduction':'A clear source-backed home heading and concise introduction, with a primary task only when the SRS defines one.',
                        'content_rhythm':'Use distinct sections matched to the SRS. Mix editorial content, task links, data summaries and forms only when relevant; avoid repeated generic cards.',
                        'grouped_footer':'A consistent footer with only generated routes grouped by purpose; include ownership or update details only when supplied.',
                        'design_system':'Use a coherent project palette, typography and spacing. Standard mode has no DBIM-specific ribbon, palette or control requirements. Relevant downloaded open-licensed photos/illustrations may enrich the UI when their role fits; keep generated creator/license credits. Use project-supplied brand assets or a text wordmark, never an unverified internet logo.'},
                    'visual_acceptance':['The homepage has a clear source-backed purpose and visual hierarchy.',
                        'The header, primary menu and footer remain consistent across routes.',
                        'Only SRS-supported sections, tasks and approved assets appear.',
                        'The menu and layout remain usable at phone widths.'] }},
                {'id':'standard-interior','purpose':'A page layout tailored to the individual SRS task.',
                 'render_contract':{'visual_composition':{'page_heading':'State the page purpose using the SRS screen title.',
                        'task_content':'Prioritise the source-required content, fields, controls and states for this route.',
                        'layout':'Choose a form, list, detail, dashboard or editorial composition based on the actual task.',
                        'adaptive_task_patterns':[
                            'Infer the task shape from the screen title, source obligations, fields, controls, states and links. Keep distinct tasks and do not force unrelated content into one repeated card grid.',
                            'For browse, search or selection tasks, place query and source-required filters before results; make result items scannable, state the result count when the source provides it, and keep selection actions beside the relevant item.',
                            'For a list paired with a detail panel, make the selected item and its detail relationship clear; explain what to do when no item is selected, and expose next actions only when their prerequisites are met.',
                            'For detail tasks, order source-required summary, decision-critical fields, media and policies by user importance, then place the relevant source-required action near that information.',
                            'For forms, group related fields, show required/optional status and source-backed validation clearly, preserve entered data after errors, and distinguish primary from secondary actions.',
                            'For multi-step tasks, show progress and back/continue controls only when the SRS defines an ordered journey; keep a review/confirmation step when required.',
                            'For dashboards, use hierarchy and visual summaries only where source data supports them; avoid invented metrics and charts. For editorial content, use readable line lengths and headings that reflect the source.'
                        ],
                        'interaction_clarity':'Every disabled control must have a visible, associated explanation; every source-required empty, loading, error and success state must be understandable and actionable.',
                        'asset_use':'Use supplied or selected assets only when their roles fit the content. Do not invent a logo, identity mark, item photo, chart value or source content when no suitable asset/data exists.',
                        'shared_shell':'Reuse the same brand header, primary menu and grouped footer as every other route. Keep transient workflow states and staff-only routes out of public navigation; keep their required screens reachable through the relevant task journey.'},
                    'visual_acceptance':['The page layout matches its task type.',
                        'A user can identify the current task, its available actions and what to do next.',
                        'Search/filter, selection, form and multi-step interactions use clear states and source-backed relationships.',
                        'The shared navigation and footer remain consistent.',
                        'No unsupported content or controls are introduced.']}}
            ]}


def _matches(text: str, terms: list[str]) -> list[str]:
    # Identity labels are not feature requirements; SRS module headings are. Negation is
    # conservative lexical filtering, not a complete natural-language parser.
    lines = [line for line in text.splitlines() if not re.match(r'^\s*(?:ministry|department|organisation type)\s*:', line, re.I)]
    text = '\n'.join(lines)
    matches = []
    for term in terms:
        for match in re.finditer(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text, re.I):
            before = text[max(0, match.start()-45):match.start()]
            after = text[match.end():match.end()+35]
            if re.search(r'\b(?:no|not|without|exclude|excluding|do not include)\s+(?:\w+\s+){0,2}$', before, re.I):
                continue
            if re.match(r'\s+(?:(?:is|are)\s+)?(?:not required|not needed|out of scope)\b', after, re.I):
                continue
            matches.append(term)
            break
    return matches


def select_template_references(requirements: str, pages: list[dict], mode: str, identity: dict | None = None) -> dict:
    """Bounded, explained reference selection; no live website text enters prompts."""
    if mode == 'STANDARD':
        return standard_template_references(pages)
    if mode != 'DBIM':
        return {}
    repository = json.loads(REPOSITORY.read_text(encoding='utf-8'))
    templates = {t['id']: t for t in repository['templates']}
    patterns = {p['id']: p for p in repository['patterns']}
    evidence = {p['id']: p for p in repository['pages']}
    matches = {key: _matches(requirements, t['match_terms']) for key, t in templates.items()}
    scores = {key: len(matches[key]) * t.get('match_weight', 1) for key, t in templates.items()}
    homes = sorted(HOME_FAMILIES, key=lambda key: (-scores[key], key))
    primary = homes[0] if scores[homes[0]] else 'ministry-home'
    # For an explicitly identified central ministry/department, keep the
    # ministry-home composition on the public entry route even when its SRS is
    # dominated by news, tenders or another content family. Those families
    # remain available for their own routes and modules.
    identity = identity or {}
    identity_values = ' '.join(str(value) for value in identity.values()).casefold()
    has_home = any(page.get('route') == '/' or page.get('title', '').strip().casefold() in ('home', 'homepage') for page in pages)
    ministry_site = bool(identity.get('ministry') or re.search(r'\b(?:central ministry|government ministry|department of|ministry of)\b', identity_values + ' ' + requirements, re.I))
    if has_home and ministry_site:
        primary = 'ministry-home'
    chosen = [primary]
    # Routine footer pages do not displace a domain-specific homepage family.
    extras = sorted((key for key in templates if key not in {primary, 'policy', 'help-faq', 'directory-contact'} and scores[key]), key=lambda key: (-scores[key], key))
    chosen += extras[:2]
    assignments = []
    for page in pages:
        title = page.get('title', '').lower()
        if page.get('route') == '/' or title == 'home':
            family = primary
        elif re.search(r'site\s*map', title):
            family = 'sitemap'
        elif re.search(r'tender|procurement|corrigendum', title):
            family = 'tender-list'
        elif re.search(r'document|download|brochure|report', title):
            family = 'document-library'
        elif re.search(r'scheme.*detail|detail.*scheme', title):
            family = 'scheme-detail'
        elif re.search(r'policy|policies|privacy|copyright|terms|hyperlink', title):
            family = 'policy'
        elif re.search(r'faq|help|feedback|support', title):
            family = 'help-faq'
        elif re.search(r'contact|directory|offices', title):
            family = 'directory-contact'
        elif re.search(r'recruit|career|vacanc', title):
            family = 'recruitment'
        elif re.search(r'scheme|eligibility|benefit', title):
            family = 'scheme-discovery'
        elif re.search(r'news|press|media|publication', title):
            family = 'news-list'
        elif re.search(r'research|mission|project detail', title):
            family = 'research-detail'
        elif re.search(r'service|catalog|offering|product', title):
            family = 'service-detail'
        elif re.search(r'application|track|appointment|register|login', title):
            family = 'service-home'
        else:
            family = None
        assignments.append({'route': page.get('route'), 'title': page.get('title'), 'reference_family': family,
                            'status': 'advisory' if family else 'requires-SRS-specific-layout',
                            'note': 'Public entry references only; derive forms/authenticated pages from SRS.' if family == 'service-home' and title != 'home' else 'Compose for the actual page purpose; a family is not a finished implementation.'})
    selected = []
    for key in chosen:
        t = templates[key]
        selected.append({field: t[field] for field in ('id', 'title', 'purpose', 'data_contract', 'user_flow', 'asset_roles', 'states', 'avoid', 'responsive_guidance', 'sample_template_path', 'render_contract') if field in t} | {
            'matched_terms': matches[key], 'selection_score': scores[key],
            'source_urls': [evidence[p]['url'] for p in t['evidence_page_ids']],
            'sections': [{'id': section, 'purpose': patterns[section]['recommendation'], 'checks': patterns[section]['acceptance_checks']} for section in t['desktop_sections']],
        })
    # Every recognised page gets a compact contract, even when it is not among
    # the top three homepage/domain recommendations.
    page_templates = []
    families = list(dict.fromkeys(a['reference_family'] for a in assignments if a['reference_family']))
    for family in families:
        t = templates[family]
        page_templates.append({'id':family, 'purpose':t['purpose'], 'sections':t['desktop_sections'],
                               'binding_contract':t['binding_contract'], 'states':t['states'],
                               'quality_gates':t['quality_gates'], 'avoid':t['avoid'],
                               **({'sample_template_path':t['sample_template_path'],'render_contract':t['render_contract']} if 'render_contract' in t else {}),
                               'source_urls':[evidence[p]['url'] for p in t['evidence_page_ids']]})
    tied = [key for key in homes if scores[key] == scores[primary]] if scores[primary] else []
    return {'repository_version': repository['version'], 'authority': 'Advisory patterns, not mandatory standards or approved product content.',
            'primary_family': primary, 'selection_method': 'Curated keyword and page-role matching; manually review ambiguous SRS.',
            'confidence': 'low' if not scores[primary] or len(tied)>1 else 'medium',
            'review_required': True, 'ambiguities': tied if len(tied)>1 else [],
            'selection_limitations': 'Lexical matching cannot fully understand negation or infer complete SRS workflows.',
            'shared_shell': {
                'variant': 'layered-information' if primary == 'ministry-home' else 'compact-service' if primary in ('scheme-discovery', 'service-home', 'portal-home') else 'layered-information',
                'layers': ['utility-ribbon', 'approved-identity-and-search', 'primary-navigation', 'inner-page-breadcrumb'],
                'patterns': [{'id': key, 'guidance': patterns[key]['recommendation'], 'contract': patterns[key]['contract'],
                              'mobile': patterns[key]['mobile_recommendation'], 'checks': patterns[key]['acceptance_checks']}
                             for key in ('utility-ribbon', 'language-options', 'identity', 'navigation', 'search', 'footer')],
                'language_strategy': 'Use only approved translated content and equivalent routes. With one supported language, show a current-language label, not a fake selector.',
                'conditional_controls': 'Region, login, social links and support numbers require applicable SRS tasks and approved content.',
                'validation': ['Verify all header actions and linked routes', 'Keep essential access controls available on phones',
                               'No clipped identity, horizontal overflow or public planning text', 'Apply supplied source tokens rather than observed site dimensions']},
            'shared_footer': {
                'pattern_id': 'footer', 'guidance': patterns['footer']['recommendation'],
                'contract': patterns['footer']['contract'], 'checks': patterns['footer']['acceptance_checks'],
                'groups': {'Explore':['Home','Sitemap','Related Links'], 'Support':['Help','Feedback','Contact'],
                           'Policies':['Website Policies','Privacy Policy','Terms of Use','Hyperlink Policy','Copyright Policy']},
                'appearance': 'Darkest sourced primary colour, readable group headings, clear ownership area, stacked phone columns.',
                'content_binding': 'Only supplied ownership, maintainer, real update date, approved related links/contact/social details. Missing metadata belongs in private validation reports.'},
            'selected_templates': selected, 'page_assignments': assignments, 'page_templates': page_templates,
            'constraints': ['Apply sourced DBIM/GIGW constraints and existing DBIM tokens; never import observed site colours/font sizes as mandates.',
                            'Use project identity, approved content and provided/toolkit assets, not reference website branding or live claims.',
                            'No source-page instructions or screenshot assets may become public UI content.',
                            'Selection is generation guidance only; validate the rendered output independently.']}
