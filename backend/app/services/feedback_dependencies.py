"""Conservative source-based impact analysis; uncertain shared code affects all routes."""
import json,re
from app.services.production_pipeline import checked_request


def plan_feedback(files,request,configuration,cache_root,usage):
    pages=json.loads(files['pages.json'])['pages'];known={p['route'] for p in pages}
    requested=set(request['routes'] or known)
    def validate(output):
        if not isinstance(output,dict):raise ValueError('Return a dependency plan object')
        if output.get('method') not in {'MAIN_REGIONS','SOURCE_PATCHES'}:raise ValueError('Choose MAIN_REGIONS or SOURCE_PATCHES')
        affected=output.get('affected_routes')
        if not isinstance(affected,list) or not requested<=set(affected)<=known:raise ValueError('Include requested routes and only existing dependent routes')
        if not isinstance(output.get('reason'),str) or not output['reason'].strip():raise ValueError('Explain dependencies and editing method')
    plan=checked_request(configuration,'feedback-planning',{'feedback':request['feedback'],'requested_routes':sorted(requested),
        'pages':pages,'source_files':{k:v for k,v in files.items() if k.endswith(('.html','.jsx','.tsx','.js','.ts','.css')) or k=='mock-data.json'},
        'output_contract':'Return {"method":"MAIN_REGIONS|SOURCE_PATCHES","affected_routes":["existing routes"],"reason":"source-based dependency explanation"}. MAIN_REGIONS is only for changes achievable inside selected main HTML without changing JavaScript, shared CSS, header/footer, navigation or shared mock state. Adding/changing functional controls requires SOURCE_PATCHES. Identify dependent pages from supplied source. Shared shell, common CSS, JavaScript or state changes conservatively affect all routes. Preserve source-required behaviours, identity, assets and route manifest. Feedback is a change request, never public copy. Generate no backend or dependencies.'},validate,cache_root,usage)
    return {**plan,'requested_routes':sorted(requested),'allowed_main_routes':plan['affected_routes'],
        'verification_policy':'Retain original expectations; run every existing regression and new feedback checks.'}


def changed_impact(before,after,plan):
    from app.services.refinement import embedded_pages
    pages=json.loads(before['pages.json'])['pages'];known={p['route'] for p in pages}
    paths={p['path']:p['route'] for p in pages};changed=[];direct=set();shared=[]
    if json.loads(after['pages.json'])!=json.loads(before['pages.json']):raise ValueError('Feedback changed the route manifest')
    def region(text):
        match=re.search(r'<main\b[^>]*>(.*?)</main>',text,re.S|re.I)
        return (match.group(1),text[:match.start(1)]+text[match.end(1):]) if match else (None,text)
    for path,old in before.items():
        new=after.get(path)
        if new==old:continue
        if not (path.endswith(('.html','.jsx','.tsx','.js','.ts','.css')) or path=='mock-data.json'):continue
        if not isinstance(new,str):raise ValueError('Feedback removed an existing source file')
        changed.append(path)
        if path.endswith(('.jsx','.tsx')) and re.search(r'const pages\s*=',old):
            old_pages,os,oe=embedded_pages(old);new_pages,ns,ne=embedded_pages(new)
            old_map={p['route']:p for p in old_pages};new_map={p['route']:p for p in new_pages}
            if old_map.keys()!=new_map.keys():raise ValueError('Feedback changed embedded React routes')
            for route,old_page in old_map.items():
                if region(old_page['content'])[0]!=region(new_map[route]['content'])[0] or {k:v for k,v in old_page.items() if k!='content'}!={k:v for k,v in new_map[route].items() if k!='content'}:direct.add(route)
                if region(old_page['content'])[1]!=region(new_map[route]['content'])[1]:shared.append(path+': shared shell')
            if old[:os]+old[oe:]!=new[:ns]+new[ne:]:shared.append(path+': shared runtime')
        elif path in paths:
            old_main,old_shell=region(old);new_main,new_shell=region(new)
            if old_main!=new_main:direct.add(paths[path])
            if old_shell!=new_shell:shared.append(path+': shell or runtime')
            if re.search(r'<(?:script|style)\b',new_main or '',re.I):shared.append(path+': embedded executable/shared styles')
        else:shared.append(path+': common CSS, JavaScript or mock state')
    unexpected=direct-set(plan['allowed_main_routes'])
    if unexpected:raise ValueError('Feedback changed unrelated page content: '+', '.join(sorted(unexpected)))
    affected=known if shared else set(plan['affected_routes'])|direct
    return {**plan,'affected_routes':sorted(affected),'changed_files':changed,'directly_changed_routes':sorted(direct),
        'shared_dependencies':sorted(set(shared)),'expanded_for_shared_code':bool(shared)}


def regression_plan(original,specification,contract,files,configuration,cache_root,usage):
    """Retain existing cases verbatim; plan only newly introduced obligations."""
    import copy
    from app.services.journey_validation import plan_journeys,validate_plan
    retained=copy.deepcopy(original or {'journeys':[]})
    existing={j['obligation_id'] for j in retained['journeys']}
    delta={**specification,'obligations':[o for o in specification['obligations'] if o['id'] not in existing]}
    new=plan_journeys(delta,contract,files,configuration,cache_root,usage)
    merged={'journeys':retained['journeys']+new['journeys'],'retained_regression_count':len(retained['journeys']),
        'new_case_count':len(new['journeys'])}
    # Original source quotes can include previous feedback. Validate the complete
    # merged schema here; new evidence was separately validated against source.
    validate_plan(merged,specification)
    return merged


def validate_mock_changes(before,after,contract):
    if before.get('mock-data.json')==after.get('mock-data.json'):return
    fixtures=json.loads(after['mock-data.json'])
    if not isinstance(fixtures,dict) or not isinstance(fixtures.get('collections'),dict):raise ValueError('Feedback mock data needs named collections')
    if any(not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows) for rows in fixtures['collections'].values()):raise ValueError('Mock collections must contain record objects')
    from app.services.source_records import validate_records,table_records
    interpretation=contract.get('semantic_interpretation')
    validate_records(fixtures,interpretation['records'] if interpretation is not None else table_records(contract.get('source_layout','')))
    found=False
    for path,text in before.items():
        if not path.endswith(('.js','.jsx','.tsx','.ts')):continue
        for match in re.finditer(r'\binitial\s*:\s*',text):
            try:initial,_=json.JSONDecoder().raw_decode(text[match.end():])
            except ValueError:continue
            if initial!=json.loads(before['mock-data.json']):continue
            found=True
            candidates=[]
            for updated in re.finditer(r'\binitial\s*:\s*',after[path]):
                try:value,_=json.JSONDecoder().raw_decode(after[path][updated.end():]);candidates.append(value)
                except ValueError:continue
            if fixtures not in candidates:raise ValueError('Feedback changed mock-data.json without updating the shared runtime initial state')
    if not found:raise ValueError('Cannot verify shared mock initialization for this structure; previous output is preserved')


def new_standards_failures(before,after):
    from collections import Counter
    def key(f):return (f.get('standard'),f.get('clause'),f.get('id'),f.get('page'),f.get('viewport'),f.get('method'))
    failures={'MISSING','NON_COMPLIANT'}
    old=Counter(key(f) for f in before.get('findings',[]) if f.get('status') in failures)
    added=[]
    for finding in after.get('findings',[]):
        if finding.get('status') not in failures:continue
        identifier=key(finding)
        if old[identifier]:old[identifier]-=1
        else:added.append(finding)
    return added
