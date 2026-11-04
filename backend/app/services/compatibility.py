"""Source-linked, explicitly bounded DBIM/GIGW compatibility evidence."""
import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from app.services.website_applicability import website_applicability, requires_external_evidence

ROOT = Path(__file__).resolve().parents[1] / 'standards'
RULES = {r['id']:r for r in json.loads((ROOT/'rules.json').read_text(encoding='utf-8'))['rules'] if r['type'] in ('Rule','RuleBlock')}
TOKENS = json.loads((ROOT/'design-tokens.json').read_text(encoding='utf-8'))
SOURCES = {'DBIM':'https://dbimtoolkit.digifootprint.gov.in/static/uploads/2026/09/405f7c961cef45c6689002aed6f8e08c.pdf', 'GIGW':'https://dbimtoolkit.digifootprint.gov.in/static/uploads/2025/02/e3fecb3f602c50bec70eedc682d9a7d0.pdf'}

class Elements(HTMLParser):
    def __init__(self, source):
        super().__init__(); self.items=[]; self.feed(source)
    def handle_starttag(self,tag,attrs):
        self.items.append((tag,dict(attrs)))
    handle_startendtag=handle_starttag
    def tags(self,tag):return [attrs for name,attrs in self.items if name==tag]

def category(rule):
    ref=rule['reference'];standard=rule.get('standard')
    if standard=='gigw':
        return {'5.1':'Quality and content','5.2':'Accessibility','5.3':'Security','5.4':'Lifecycle and governance'}.get(ref[:3],'General')
    return {'2':'Colors','3':'Icons','4':'Typography','5':'Identity and layout','6':'Imagery','7':'Content and language','8':'Accessibility','9':'Search','10':'Performance'}.get(ref.split('.')[0],'Platform requirements')

def compatibility_report(state,technology,mode):
    files=state.get('generated_files',{}); findings=[]; covered=set()
    manifest=json.loads(files.get('pages.json','{"pages":[]}')).get('pages',[])
    identity=state.get('execution_plan',{}).get('identity',{})
    applicability={rid:website_applicability(rule,identity,len(manifest)) for rid,rule in RULES.items()}
    fingerprint=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    def add(standard,ref,route,title,status,expected,observed,fix,method='Source inspection'):
        rule=RULES.get(standard.lower()+':rule:'+ref)
        if not rule or applicability[rule['id']][0]=='EXCLUDED':return
        covered.add(rule['id']);pages=rule.get('evidence',{}).get('pdf_pages',[])
        findings.append({'id':f'{standard}:{ref}:{route}:{title}','standard':standard,'clause':ref,'page':route,'category':category(rule),'title':title,'status':status,'expected':expected,'observed':observed,'suggestion':fix,'method':method,'source_url':SOURCES[standard]+(f'#page={pages[0]}' if pages else ''),'source_pages':pages,'requirement_text':rule['text'],'scope':'Subcheck only; does not establish full clause conformity','applicability':applicability[rule['id']][0],'applicability_reason':applicability[rule['id']][1]})
    manifest=json.loads(files.get('pages.json','{"pages":[]}')).get('pages',[])
    contents={}
    if technology=='REACT':
        from app.services.refinement import embedded_pages,compose_embedded_page
        for name,source in files.items():
            if name.endswith(('.jsx','.tsx')) and re.search(r'const pages\s*=',source):
                try:contents={p['route']:compose_embedded_page(source,p) for p in embedded_pages(source)[0]}
                except (ValueError,json.JSONDecodeError):pass
                break
    else:
        contents={p['route']:files[p['path']] for p in manifest if p.get('path') in files}
    css='\n'.join(v for k,v in files.items() if k.endswith('.css'))
    for p in manifest:
        route=p['route'];markup=contents.get(route)
        if markup is None:continue
        el=Elements(markup)
        if mode=='DBIM':
            for tag,ref in [('header','5.4'),('footer','5.6')]:
                present=bool(el.tags(tag));add('DBIM',ref,route,tag.title()+' presence','PASSED' if present else 'MISSING',f'A {tag} component is required.','Found in page source.' if present else 'No '+tag+' element in this page source.',f'Add the applicable DBIM {tag} component and review its full specification.')
            footer=re.search(r'<footer\b[^>]*>(.*?)</footer>',markup,re.S|re.I)
            if footer:
                section=Elements(footer[1]);hrefs=[a.get('href','').split('#')[-1].lower() for a in section.tags('a')]
                for label,target in [('Privacy policy','privacy-policy'),('Terms of use','terms-of-use'),('Hyperlink policy','hyperlink-policy'),('Copyright policy','copyright-policy'),('Sitemap','sitemap'),('Related links','related-links'),('Help','help'),('Feedback','feedback'),('Contact','contact')]:
                    present=any(target in h for h in hrefs);add('DBIM','5.6',route,'Footer: '+label,'PASSED' if present else 'MISSING','Footer provides '+label+'.','Matching link found; destination content not verified.' if present else 'No matching footer link detected.','Add the footer link and an approved, meaningful destination.')
                updated=bool(re.search(r'last\s+updated|updated\s+on',footer[1],re.I))
                add('DBIM','5.6',route,'Footer: last updated information','MANUAL_REVIEW' if updated else 'MISSING','Show the respective page content update date.','Update label found; date accuracy needs review.' if updated else 'No last-updated label detected.','Use the actual content update date; do not invent a date.')
            language=bool(re.search(r'<(?:select|button|a)\b[^>]*(?:lang|language)',markup,re.I))
            add('DBIM','7.5.1',route,'Language selection control','PASSED' if language else 'MISSING','Prominent, consistently placed language selection.','Language-labelled control found; placement and translations need review.' if language else 'No language-labelled control detected.','Provide an accessible language selector with supported content.')
            add('DBIM','5.2',route,'Approved organisation identity','MANUAL_REVIEW','Use the applicable approved identity lockup.','Source and selected assets cannot establish identity approval or emblem entitlement.','Review ministry/department names, emblem entitlement, artwork and lockup measurements.','Human approval required')
        imgs=el.tags('img');missing=sum('alt' not in a for a in imgs)
        add('GIGW','5.2.1',route,'Image alternative attributes','NOT_APPLICABLE' if not imgs else 'NON_COMPLIANT' if missing else 'PASSED','Images have appropriate text alternatives, including decorative exceptions.',f'{len(imgs)} images; {missing} missing alt attributes. Meaning and decorative usage are not verified.','Add appropriate alt text and manually review its equivalence.')
        controls=[a for tag,a in el.items if tag in ('input','textarea','select') and a.get('type') not in ('hidden','submit','button','reset')]
        labels={a.get('for') for a in el.tags('label') if a.get('for')}
        unnamed=sum(not(a.get('aria-label') or a.get('aria-labelledby') or a.get('id') in labels) for a in controls)
        add('GIGW','5.2.49',route,'Explicit form control labels','NOT_APPLICABLE' if not controls else 'MANUAL_REVIEW' if unnamed else 'PASSED','Controls expose programmatic names, roles and values.',f'{len(controls)} controls; {unnamed} lack an explicit label association. Implicit labels and ARIA references need runtime review.','Associate labels and verify accessible names in the rendered page.')
        lang=next(iter(el.tags('html')),{}).get('lang')
        if technology=='REACT' and not lang:
            lang=next(iter(Elements(files.get('index.html','')).tags('html')),{}).get('lang')
        add('GIGW','5.2.38',route,'Declared page language','PASSED' if lang else 'MISSING','Default human language is programmatically determinable.','Source declares '+lang+'. Runtime language changes need review.' if lang else 'No lang attribute detected in page markup.','Set the appropriate language and update it when switching content language.')
    if mode=='DBIM':
        primary=re.findall(r'--primary\s*:\s*(#[0-9a-fA-F]{6})',css);chosen=primary[-1].upper() if primary else None
        palettes=TOKENS['primary_palettes'];group=next((name for name,shades in palettes.items() if chosen in shades),None)
        add('DBIM','2.1','*','Declared primary palette','PASSED' if group else 'NON_COMPLIANT' if chosen else 'NOT_CHECKED','Select one DBIM primary palette group.',f'Declared primary: {chosen or "not identifiable"}; group: {group or "not identified"}. Full color usage is not checked.','Choose one approved palette group and review all rendered colors.')
        noto_declared=bool(re.search(r'noto\s*sans',css,re.I)) or any('notosans' in a.get('filename','').replace(' ','').lower() and a.get('path') and any(a['path'] in block for block in re.findall(r'@font-face\s*\{[^}]+\}',css,re.I)) for a in state.get('assets',[]))
        add('DBIM','4.1','*','Noto Sans font declaration','PASSED' if noto_declared else 'MANUAL_REVIEW','Use Noto Sans as the main typeface.','Noto Sans declared directly or via selected font asset alias; actual loading and computed fonts need review.' if noto_declared else 'No identifiable Noto Sans declaration. Font aliases need verification before declaring it missing.','Declare and supply Noto Sans; verify computed fonts across languages.')
        for ref,title,expected in [('4.3.1','Desktop typography sizes','Apply the source desktop type scale.'),('4.3.2','Mobile typography sizes','Apply the source mobile type scale.'),('3.7','Icon dimensions and styling','Use the permitted icon size, style, formats and colors.'),('5.6','Footer colors and ownership lineage','Use the selected darkest shade and required ownership lineage.')]:
            add('DBIM',ref,'*',title,'NOT_CHECKED',expected,'Computed styles and contextual requirements have not been evaluated.','Inspect rendered styles and compare the cited source specification.','Rendered verification not implemented')
        add('DBIM','A.4.1.2','/','Ministry/department homepage applicability','MANUAL_REVIEW','For an applicable ministry/department site, use the prescribed homepage sections and first full-width CCPS banner.','Generic generated content does not establish applicability, approved banners or all required homepage sections.','Confirm the organisation category, then review banner sizes, approved CCPS first banner and all prescribed sections.','Human review required')
    for ref,title in [('5.2.14','Rendered text contrast'),('5.2.18','Control contrast'),('5.2.21','Keyboard operation'),('5.2.33','Visible keyboard focus'),('5.1.13','Multiple browser verification')]:
        add('GIGW',ref,'*',title,'NOT_CHECKED','Meet the full requirement in the cited clause.','No current exhaustive rendered or interaction evidence is available.','Test all generated routes, states, viewports and supported browsers.','Rendered verification not implemented')
    for ref,title in [('5.3.1','Security audit clearance'),('5.3.3','Approved security and privacy policies'),('5.4.3','Approved lifecycle policies'),('5.4.10','Bilingual content completeness')]:
        add('GIGW',ref,'*',title,'MANUAL_REVIEW','Meet the source requirement with approved evidence.','UI source alone cannot verify approval, production security or translation completeness.','Supply approved evidence and review with the responsible organisation.','Human/documentary review required')
    # Make remaining coverage explicit instead of silently treating unimplemented rules as passed.
    for rule in RULES.values():
        standard=rule.get('standard','').upper()
        if standard not in SOURCES or rule['id'] in covered:continue
        if standard=='DBIM' and mode!='DBIM':continue
        evidence=requires_external_evidence(rule)
        add(standard,rule['reference'],'*',rule['label'],'MANUAL_REVIEW' if evidence else 'NOT_CHECKED','Evaluate every website obligation and applicable exception in the cited clause.','Approved documents or operational evidence are required; generated UI cannot establish this requirement.' if evidence else 'Website requirement retained; no executable test is implemented for this clause.','Obtain the approved evidence and review website implementation.' if evidence else 'Test the website against this clause; determine any feature-specific exceptions.','External evidence required' if evidence else 'Website test not implemented')
    rendered=state.get('rendered_validation',{})
    from app.services.render_validation import supports_render_schema
    fresh=rendered.get('source_fingerprint')==fingerprint and supports_render_schema(rendered)
    executed=bool(fresh and rendered.get('executed') and rendered.get('results'))
    if executed:
        from app.services.render_findings import measured_findings
        measured=measured_findings(rendered,RULES,TOKENS,mode)
        # Remove only superseded generic placeholders, never documentary requirements.
        if len(rendered.get('results',[]))==rendered.get('expected_page_viewports'):
            measured_titles={m['base_title'] for m in measured}
            # axe checks text contrast in each initial rendered state. Keep the
            # untested alternate-state obligation explicit instead of claiming
            # that no rendered test exists at all.
            if any(m['clause']=='5.2.14' and m['standard']=='GIGW' for m in measured):
                for f in findings:
                    if f['title']=='Rendered text contrast' and f['status']=='NOT_CHECKED':
                        f.update(status='MANUAL_REVIEW', observed='Initial-state text contrast was tested with axe-core. Review alternate interaction states, images and cases requiring manual contrast judgment.', method='Rendered test plus remaining manual coverage')
            if any(m['base_title']=='Rendered footer background' for m in measured):
                for f in findings:
                    if f['title']=='Footer colors and ownership lineage' and f['status']=='NOT_CHECKED':
                        f.update(status='MANUAL_REVIEW', observed='Computed footer background was measured. Approved ownership lineage and contextual footer requirements still require review.', method='Rendered test plus remaining manual coverage')
            findings[:]=[f for f in findings if not (f['title'] in measured_titles and f['status']=='NOT_CHECKED')]
        for m in measured:
            before=len(findings)
            add(m['standard'],m['clause'],m['page'],m['title'],m['status'],m['expected'],m['observed'],m['suggestion'],m['method'])
            if len(findings)>before:
                findings[-1].update({'viewport':m['viewport'],'elements':m['elements'],'evidence_kind':'rendered'})
    else:
        for f in findings:f['evidence_kind']='source'
    rank={'MISSING':0,'NON_COMPLIANT':1,'MANUAL_REVIEW':2,'NOT_CHECKED':3,'PASSED':4,'NOT_APPLICABLE':5}
    findings.sort(key=lambda f:(rank[f['status']],f['standard'],f['clause'],f['page']))
    # Clause coverage is distinct from repeated per-page subchecks. A static
    # subcheck cannot certify its whole source clause, even when it passes.
    clauses=[]
    for standard,ref in sorted({(f['standard'],f['clause']) for f in findings}):
        checks=[f for f in findings if f['standard']==standard and f['clause']==ref]
        statuses={f['status'] for f in checks}
        status=next((s for s in ('MISSING','NON_COMPLIANT','NOT_CHECKED','MANUAL_REVIEW') if s in statuses),'PARTLY_CHECKED' if 'PASSED' in statuses else 'NOT_APPLICABLE')
        clauses.append({'standard':standard,'clause':ref,'status':status,'subcheck_count':len(checks),'passed_subchecks':sum(f['status']=='PASSED' for f in checks)})
    priority_titles={'Rendered text contrast','Control contrast','Keyboard operation','Visible keyboard focus','Desktop typography sizes','Mobile typography sizes','Ministry/department homepage applicability','Approved organisation identity','Footer colors and ownership lineage','Bilingual content completeness'}
    from app.services.verification_checklist import build_checklist
    checklist=build_checklist(RULES,applicability,findings,mode,SOURCES)
    from app.services.compatibility_actions import build_action_plan
    action_plan=build_action_plan(findings,checklist,state,fingerprint,bool(executed and len(rendered.get('results',[]))==rendered.get('expected_page_viewports')))
    issue_groups={}
    for f in findings:
        if f['status'] not in ('MISSING','NON_COMPLIANT'):continue
        key=(f['standard'],f['clause'],f['title'].split(' · ')[0],f.get('viewport','source'))
        group=issue_groups.setdefault(key,{'standard':f['standard'],'clause':f['clause'],'title':key[2],'viewport':key[3],'pages':[],'example':f['observed'],'suggestion':f['suggestion'],'elements':f.get('elements',[])[:3]})
        if f['page'] not in group['pages']:group['pages'].append(f['page'])
    stale_reason=rendered.get('error')
    if rendered and rendered.get('source_fingerprint')==fingerprint and not supports_render_schema(rendered):
        stale_reason='Rendered evidence schema is unsupported; re-run browser validation with the current validator.'
    return {'action_plan':action_plan,'verification_checklist':checklist,'issue_groups':list(issue_groups.values()),'source_fingerprint':fingerprint,'basis':('Current generated source and rendered browser measurements. ' if executed else 'Current generated source; static checks only. ')+'Passed means the named subcheck passed, not full clause compliance.','catalog_version':'DBIM-GIGW-3.0-source-extracted','summaries':{s:dict(Counter(f['status'] for f in findings if f['standard']==s)) for s in SOURCES},'clause_summaries':{s:dict(Counter(c['status'] for c in clauses if c['standard']==s)) for s in SOURCES},'clauses':clauses,'priority_review':[f for f in findings if f['title'] in priority_titles and (f['page']=='*' or f['page']=='/')],'website_scope':True,'applicability_summary':dict(Counter(f['applicability'] for f in findings)),'excluded_rules':[{'standard':r.get('standard','').upper(),'clause':r['reference'],'title':r['label'],'reason':applicability[rid][1],'source_url':SOURCES[r.get('standard','').upper()]+'#page='+str(r.get('evidence',{}).get('pdf_pages',[1])[0])} for rid,r in RULES.items() if applicability[rid][0]=='EXCLUDED' and (r.get('standard')!='dbim' or mode=='DBIM')],'runtime_validation_executed':executed,'rendered_validation':{'status':rendered.get('status','NOT_RUN') if fresh or rendered.get('status')=='RUNNING' else 'STALE' if rendered else 'NOT_RUN','engine':rendered.get('engine'),'checked_at':rendered.get('checked_at'),'page_viewports_tested':len(rendered.get('results',[])) if fresh else 0,'expected_page_viewports':rendered.get('expected_page_viewports',len(manifest)*4),'error':stale_reason,'scope':rendered.get('scope')},'measurement_issue_count':sum(f.get('evidence_kind')=='rendered' and f['status']=='NON_COMPLIANT' for f in findings),'findings':findings,'page_count':len(manifest),'inspected_page_count':len(contents),'legacy_findings':state.get('findings',[]),'complete_compliance_verified':False}



