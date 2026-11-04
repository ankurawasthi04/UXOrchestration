"""Versioned preview refinements; preserve source and fail rather than regenerate."""
import json
import re
import uuid
from pathlib import Path

from app.services.llm import _provider_request
from app.services.run_control import controlled_execution,checkpoint,checkpoint_root,RunStopped

TOKENS = json.loads((Path(__file__).resolve().parents[1] / 'standards/design-tokens.json').read_text())
PALETTES = TOKENS['primary_palettes']


class FeedbackJourneyFailure(ValueError):
    def __init__(self,message,plan,results):
        super().__init__(message);self.plan=plan;self.results=results


def feedback_coverage_findings(contract, coverage):
    if coverage.get('status') != 'INCOMPLETE':
        return []
    if contract.get('acceptance_policy') != 'POC':
        raise ValueError('Feedback removed a required SRS screen or field; previous output is preserved')
    return [{'page':'*','check':'srs-feedback-coverage','status':'MANUAL_REVIEW_REQUIRED','note':'SRS coverage is incomplete after feedback. Review the coverage report; this POC remains available.'}]


def merge_usage(total, counts):
    """Provider responses include nested metadata alongside numeric counters."""
    for key,value in counts.items():
        if isinstance(value,(int,float)) and not isinstance(value,bool):
            total[key]=total.get(key,0)+value


def contrast(a, b):
    def luminance(value):
        channels = [int(value[i:i+2], 16)/255 for i in (1,3,5)]
        channels = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(v*w for v,w in zip(channels, (.2126,.7152,.0722)))
    x,y = sorted((luminance(a), luminance(b)))
    return (y+.05)/(x+.05)


def validate_feedback(payload, state, mode):
    text = payload.get('feedback', '')
    if not isinstance(text, str) or len(text) > 6000:
        raise ValueError('Feedback must be text of at most 6000 characters')
    if re.search(r'(?:last[ -]?updated|content[ -]?update date)', text, re.I):
        supplied = re.findall(r'(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)', text)
        if not supplied and re.search(r'(?:provide|display|add|show|set|update)', text, re.I) and not re.search(r'(?:remove|delete)', text, re.I):
            raise ValueError('Provide the actual content-update date (YYYY-MM-DD) and the pages it applies to before updating the footer. No date has been supplied; previous output is preserved.')
        from datetime import date
        for value in supplied:
            try:
                date.fromisoformat(value)
            except ValueError:
                raise ValueError('Content-update dates must be valid calendar dates in YYYY-MM-DD format')
    available = {p['route'] for p in state.get('build_result', {}).get('pages', [])}
    routes = payload.get('routes')
    manifest=json.loads(state.get('generated_files',{}).get('pages.json','{\"pages\":[]}')).get('pages',[])
    aliases={p.get('path'):p.get('route') for p in manifest}
    if isinstance(routes,list):
        routes=[aliases.get(route,route) if isinstance(route,str) else route for route in routes]
        available.update(aliases.values())
    if routes is not None and (not isinstance(routes,list) or not routes or any(not isinstance(r,str) or r not in available for r in routes)):
        raise ValueError('Select at least one generated page or all pages')
    colors = payload.get('colors') or {}
    if not isinstance(colors,dict) or any(k not in ('primary','secondary') for k in colors):
        raise ValueError('Invalid theme colors')
    if colors:
        if routes is not None:
            raise ValueError('Theme colors affect the shared site: select all pages')
        if set(colors) != {'primary','secondary'} or any(not isinstance(v,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',v) for v in colors.values()):
            raise ValueError('Provide primary and secondary colors as six-digit hex values')
        colors = {k:v.upper() for k,v in colors.items()}
        if mode == 'DBIM' and not any(colors['primary']==group[0] and colors['secondary'] in group for group in PALETTES.values()):
            raise ValueError('DBIM requires one palette group; choose its darkest primary and a secondary shade from that group')
    if not text.strip() and not colors:
        raise ValueError('Enter feedback or enable a theme change')
    return {'feedback':text.strip(), 'routes':routes, 'colors':colors}


def embedded_pages(source):
    marker = re.search(r'const pages\s*=\s*', source)
    if not marker:
        raise ValueError('This React structure needs all-page feedback to edit shared components safely')
    pages, length = json.JSONDecoder().raw_decode(source[marker.end():])
    if not isinstance(pages,list) or not all(isinstance(p,dict) and 'content' in p and 'route' in p for p in pages):
        raise ValueError('This React structure needs all-page feedback')
    return pages, marker.end(), marker.end()+length


def embedded_shared_shell(source):
    marker=re.search(r'const sharedShell\s*=\s*',source)
    if not marker:return None
    shell,length=json.JSONDecoder().raw_decode(source[marker.end():])
    if not isinstance(shell,dict) or not isinstance(shell.get('before'),str) or not isinstance(shell.get('after'),str):
        raise ValueError('React shared shell must contain before and after HTML strings')
    return shell,marker.end(),marker.end()+length


def compose_embedded_page(source,page):
    shared=embedded_shared_shell(source)
    if not shared:return page['content']
    shell,_,_=shared
    return shell['before']+page['content']+shell['after']


def apply_page_edits(files, routes, technology, feedback, configuration, plan):
    result = dict(files)
    manifest = json.loads(files['pages.json'])['pages']
    if technology == 'REACT':
        entry = next((k for k,v in files.items() if k.endswith(('.jsx','.tsx')) and re.search(r'const pages\s*=',v)), None)
        if not entry:
            raise ValueError('For this React layout select all pages to refine shared components')
        pages,start,end = embedded_pages(files[entry])
        contents = {p['route']:p['content'] for p in pages if p['route'] in routes}
    else:
        paths = {p['route']:p['path'] for p in manifest}
        contents = {route:files[paths[route]] for route in routes}
    # Only the main region can change in a page-scoped revision; shell and other routes are immutable.
    regions = {}
    for route,content in contents.items():
        match = re.search(r'(<main\b[^>]*>)(.*?)(</main>)', content, re.S|re.I)
        if not match:
            raise ValueError('Selected page has no main region; use all-page feedback')
        regions[route] = match.group(2)
    message = {'feedback':feedback, 'selected_main_regions':regions, 'current_stylesheets':{k:v for k,v in files.items() if k.endswith('.css')}, 'design_tokens':plan.get('design_tokens',{}),
               'instruction':'Return JSON mapping the exact selected routes to revised main inner HTML strings. Preserve links, forms, assets, content and interactions except requested changes. Specific element or general visual feedback is a change request, never public page copy. Do not add instructions, invented identity, external assets or script tags. Use inline styles for page-specific styling; do not use style tags or global selectors. Shared header/footer changes require all-page scope.'}
    messages = [{'role':'system','content':'You refine existing UI main regions. Return only the requested JSON map. DBIM/GIGW supplied tokens and identity preservation take precedence over feedback.'}, {'role':'user','content':json.dumps(message)}]
    for attempt in range(2):
        response,usage = _provider_request(configuration,messages,14000,json_output=True,read_timeout=180)
        try:
            changes = json.loads(response)
            # Accept the named envelope from the input schema, but still require exact routes.
            if isinstance(changes,dict) and set(changes)=={'selected_main_regions'}:
                changes = changes['selected_main_regions']
            if not isinstance(changes,dict) or set(changes)!=set(regions):
                raise ValueError('Return only these exact route keys: '+', '.join(regions))
            for route,value in changes.items():
                if not isinstance(value,str):
                    raise ValueError('Route '+route+' must contain an HTML string')
                forbidden = re.findall(r'<(?:script|style|main|header|footer)\b',value,re.I)
                if forbidden:
                    raise ValueError('Route '+route+' contains forbidden tags: '+', '.join(sorted(set(forbidden)))+'. Return main INNER HTML only. Use inline styles for local layout changes.')
        except (ValueError,TypeError) as error:
            if attempt:
                raise ValueError('Feedback could not produce a safe page edit: '+str(error)) from error
            messages += [{'role':'assistant','content':response},{'role':'user','content':'Correct the rejected response: '+str(error)+'. Keep changes inside the selected main region, preserve existing interactions, and do not change other routes or the shared shell.'}]
        else:
            break
    for route,content in contents.items():
        match = re.search(r'(<main\b[^>]*>)(.*?)(</main>)',content,re.S|re.I)
        contents[route] = content[:match.start(2)]+changes[route]+content[match.end(2):]
    if technology == 'REACT':
        for page in pages:
            if page['route'] in contents:
                page['content'] = contents[page['route']]
        result[entry] = files[entry][:start]+json.dumps(pages)+files[entry][end:]
    else:
        for route,content in contents.items():
            result[paths[route]] = content
    return result,usage


def apply_source_patches(files, feedback, configuration, plan, mode, dependency_plan=None):
    editable = {k:v for k,v in files.items() if (k.endswith(('.css','.html','.jsx','.tsx','.js','.ts')) or k=='mock-data.json') and not k.startswith(('assets/','public/'))}
    context = {'feedback':feedback,'source_files':editable,'mode':mode,'identity':plan.get('identity',{}),
               'rules':plan.get('rules',[]),'dependency_plan':dependency_plan,'design_tokens':{k:plan.get('design_tokens',{}).get(k) for k in ('primary_palettes','functional_colours','typography')}}
    instruction = ('Apply only the requested UI changes to existing source. Return JSON {"edits":[{"path":"existing file","old":"exact unique source substring","new":"replacement substring"}]}. '
                   'Return small precise edits, never full rewritten files. Each old fragment must match exactly once, including whitespace and escapes. '
                   'For React, index.html is often only the mounting shell. Locate actual footer markup in the supplied JSX/TSX files; never assume a footer exists in index.html. Embedded page HTML is JSON-escaped: copy the exact escaped source fragment, with enough surrounding context to identify one occurrence. '
                   'Prefer shared stylesheet changes for alignment/spacing. Preserve routes, text, identity, assets, colors, font sizes and interactions except requested changes. '
                   'DBIM/GIGW supplied rules and palette constrain edits. Do not copy feedback into page content. Do not edit dependencies, manifests or private reports.')
    instruction+=' Preserve existing test selectors and source-required outcomes. Implement working controls with existing JavaScript and mock state, not decorative placeholders. Only affected_routes in dependency_plan may receive main-content changes; shared code may change where necessary. Keep embedded PortalMock initial data consistent with mock-data.json and preserve supplied source records.'
    messages = [{'role':'system','content':instruction},{'role':'user','content':json.dumps(context)}]
    for attempt in range(2):
        response,usage = _provider_request(configuration,messages,6000,json_output=True,read_timeout=180)
        try:
            return apply_patch_edits(files,json.loads(response)),usage
        except (ValueError,TypeError) as error:
            if attempt:
                raise
            messages += [{'role':'assistant','content':response},{'role':'user','content':'The edits were rejected: '+str(error)+'. Return corrected exact edits. Copy old directly from the supplied source_files string, preserving whitespace, quotes and backslashes; do not reconstruct HTML extracted from a JavaScript string. Prefer an exact CSS selector block for search alignment. Omit unchanged replacements. No fuzzy matches are accepted.'}]



def apply_patch_edits(files, payload):
    edits = payload.get('edits') if isinstance(payload,dict) else None
    if not isinstance(edits,list) or not 1 <= len(edits) <= 30:
        raise ValueError('Feedback must return between 1 and 30 precise source edits')
    result = dict(files)
    for edit in edits:
        if not isinstance(edit,dict) or set(edit) != {'path','old','new'}:
            raise ValueError('Invalid feedback source edit')
        path,old,new = edit['path'],edit['old'],edit['new']
        if not all(isinstance(v,str) for v in (path,old,new)) or path not in result or not (path.endswith(('.css','.html','.jsx','.tsx','.js','.ts')) or path=='mock-data.json') or path.startswith(('assets/','public/')):
            raise ValueError('Feedback attempted to edit a protected or unknown file')
        count = result[path].count(old)
        if len(old) < 8 or old == new or count != 1:
            raise ValueError(f'Feedback edit in {path} must be a unique changed fragment: found {count} matches; unchanged={old == new}; fragment length={len(old)}')
        result[path] = result[path].replace(old,new,1)
    if sum(len(v.encode('utf-8')) for v in result.values()) > 2_000_000:
        raise ValueError('Feedback exceeded the 2 MB source limit')
    return result


def apply_colors(files, colors, mode):
    if not colors:
        return files
    result = dict(files)
    primary,secondary = colors['primary'],colors['secondary']
    fg = '#FFFFFF' if contrast(primary,'#FFFFFF') >= 4.5 else '#150202'
    secondary_fg = '#FFFFFF' if contrast(secondary,'#FFFFFF') >= 4.5 else '#150202'
    if mode == 'DBIM':
        group = next(g for g in PALETTES.values() if g[0]==primary)
        # Re-map the previous brand palette, leaving functional/identity asset colors intact.
        css = '\n'.join(v for k,v in files.items() if k.endswith('.css'))
        old = re.search(r'--primary\s*:\s*(#[0-9a-fA-F]{6})',css)
        previous = next((g for g in PALETTES.values() if old and g[0].upper()==old[1].upper()),None)
        if previous:
            mapping = dict(zip(previous,group))
            for name,source in result.items():
                if name.endswith(('.css','.html','.jsx','.tsx','.js')):
                    result[name] = re.sub(r'#[0-9a-fA-F]{6}', lambda m:mapping.get(m[0].upper(),m[0]),source)
    override = ':root{--primary:'+primary+';--secondary:'+secondary+';--soft:'+ (group[-1] if mode=='DBIM' else secondary) +';} .button-link,button:not(.icon-button),header .utility{background:var(--primary);color:'+fg+'} .secondary-button,[data-secondary],.hero-actions .text-link{padding:12px 20px;border-radius:6px;background:var(--secondary);color:'+secondary_fg+'} footer{background:var(--primary);color:'+fg+'} footer a{color:'+fg+'}'
    css_names = [k for k in result if k.endswith('.css')]
    if not css_names:
        raise ValueError('Theme update requires a generated stylesheet')
    for name in css_names:
        result[name] += '\n/* Reviewed theme override */\n'+override
    return result


@controlled_execution
def run_refinement(run_id):
    from app.database import SessionLocal
    from app.models import Run, RunStatus, RunEvent, LLMConfiguration
    from app.services.workflow import run_generation
    with SessionLocal() as db:
        run = db.get(Run,uuid.UUID(run_id))
        if not run:
            return
        import copy
        original_state = copy.deepcopy(run.state)
        inplace = bool(original_state.get('feedback_update'))
        try:
            if inplace:
                from app.services.agent_workflow import sync_workflow
                sync_workflow(original_state,'feedback_start',run.status.value,'Applying same-version feedback; original output is preserved until checks pass')
                run.state=copy.deepcopy(original_state)
                db.commit()
            parent = run if inplace else db.get(Run,uuid.UUID(run.state['parent_run_id']))
            request = run.state['refinement']
            files = dict(parent.state['generated_files'])
            from app.services.repair_passes import strip_repair_state
            plan = strip_repair_state(parent.state['execution_plan'])
            usage = {}
            from app.services.feedback_dependencies import plan_feedback,changed_impact
            from app.settings import settings
            known=[p['route'] for p in json.loads(files['pages.json'])['pages']]
            dependency={'method':'MAIN_REGIONS','requested_routes':request['routes'] or known,'affected_routes':request['routes'] or known,
                'allowed_main_routes':request['routes'] or known,'reason':'Deterministic theme or existing carousel update; shared code is checked after editing.'}
            from app.services.carousel import simple_carousel_request, requests_carousel, add_home_carousel
            if simple_carousel_request(request['feedback']):
                files = add_home_carousel(files,parent.state.get('assets',[]),run.ui_technology,request['routes'])
            elif request['feedback']:
                config = db.query(LLMConfiguration).filter_by(name='default').first()
                if not config or not config.api_key_encrypted or not config.model:
                    raise ValueError('Configure a model provider to apply text feedback; color-only revisions work locally')
                run.status = RunStatus.GENERATING
                db.add(RunEvent(run_id=run.id,step_id='refine_ui',status=run.status.value,message='Applying feedback to existing UI',details={}))
                db.commit()
                dependency=plan_feedback(files,request,config,checkpoint_root('agent-checkpoints'),usage)
                if dependency['method']=='MAIN_REGIONS':
                    files,edit_usage = apply_page_edits(files,dependency['affected_routes'],run.ui_technology,request['feedback'],config,plan)
                else:
                    files,edit_usage = apply_source_patches(files,request['feedback'],config,plan,run.ui_mode.value,dependency)
                merge_usage(usage,edit_usage)
                if files == parent.state['generated_files']:
                    raise ValueError('No UI changes were returned for the feedback')
            if requests_carousel(request['feedback']):
                files = add_home_carousel(files,parent.state.get('assets',[]),run.ui_technology,request['routes'])
            if run.ui_mode.value == 'DBIM':
                visible = lambda data:'\n'.join(v for k,v in data.items() if k.endswith(('.css','.html','.jsx','.tsx','.js')))
                existing = {c.upper() for c in re.findall(r'#[0-9a-fA-F]{6}',visible(parent.state['generated_files']))}
                css = visible(parent.state['generated_files'])
                previous = re.findall(r'--primary\s*:\s*(#[0-9a-fA-F]{6})',css)
                group = next((g for g in PALETTES.values() if previous and g[0]==previous[-1].upper()),[])
                functional = {t['hex'].upper() for t in TOKENS.get('functional_colours',[]) if t.get('hex')}
                introduced = {c.upper() for c in re.findall(r'#[0-9a-fA-F]{6}',visible(files))}-existing
                if introduced - set(group) - functional:
                    raise ValueError('Feedback introduced colors outside the current DBIM palette or functional tokens')
            if len(request['feedback']) >= 20:
                normalized = json.dumps(files,ensure_ascii=False).replace('\\','').casefold()
                if request['feedback'].casefold() in normalized:
                    raise ValueError('Feedback was copied into output; revision rejected')
            files = apply_colors(files,request['colors'],run.ui_mode.value)
            dependency=changed_impact(parent.state['generated_files'],files,dependency)
            original_state={**original_state,'feedback_update':{**original_state.get('feedback_update',{}),'dependency_plan':dependency}}
            run.state=original_state
            db.add(RunEvent(run_id=run.id,step_id='feedback_impact',status=run.status.value,message='Feedback dependencies identified; original regressions will be retained',details=dependency))
            db.commit()
            if json.loads(files['pages.json']) != json.loads(parent.state['generated_files']['pages.json']):
                raise ValueError('Feedback must preserve the existing page manifest')
            if inplace:
                try:publish_in_place(db,run,original_state,files,usage)
                except FeedbackJourneyFailure as failure:
                    if not failure.results.get('executed',True) or not failure.results.get('results'):
                        raise
                    config=db.query(LLMConfiguration).filter_by(name='default').first()
                    if not config or not config.api_key_encrypted:raise
                    db.add(RunEvent(run_id=run.id,step_id='feedback_repair',status=run.status.value,message='One bounded repair for failed feedback journeys; original assertions retained',details={}))
                    db.commit()
                    repair_feedback='Fix the implementation failures below while retaining the requested UI change and all original test selectors/outcomes. Do not change tests. Requested change: '+request['feedback']+'\nObserved failures: '+json.dumps(failure.results)
                    files,repair_usage=apply_source_patches(files,repair_feedback,config,plan,run.ui_mode.value,dependency)
                    merge_usage(usage,repair_usage)
                    dependency=changed_impact(parent.state['generated_files'],files,dependency)
                    original_state={**original_state,'feedback_update':{**original_state['feedback_update'],'dependency_plan':dependency,'repair_attempts':1}}
                    publish_in_place(db,run,original_state,files,usage,fixed_journey_plan=failure.plan)
                return
            run.state = {**run.state,'recover_source':files,'recover_metadata':{'provider':'preview-refinement','source_run_id':str(parent.id)},'refinement_usage':usage}
            db.commit()
        except Exception as error:
            if isinstance(error,RunStopped):raise
            if inplace:
                db.rollback()
                run.status = RunStatus(original_state['feedback_update']['restore_status'])
                run.state = {**original_state,'feedback_update':{**original_state['feedback_update'],'status':'FAILED','error':str(error)}}
                from app.services.agent_workflow import sync_workflow
                failed_state=copy.deepcopy(run.state)
                sync_workflow(failed_state,'feedback_failed',run.status.value,'Feedback update failed; previous output preserved')
                run.state=failed_state
                db.add(RunEvent(run_id=run.id,step_id='feedback_failed',status=run.status.value,message='Feedback update failed; existing output preserved',details={'error':str(error)}))
                db.commit()
                return
            run.status = RunStatus.FAILED
            run.errors = [str(error)]
            run.state = {**run.state,'errors':run.errors}
            db.add(RunEvent(run_id=run.id,step_id='refinement_failed',status=run.status.value,message='UI refinement failed; previous revision preserved',details={'error':str(error)}))
            db.commit()
            return
    run_generation(run_id)



def feedback_regressions(parent_files, edited_files, candidate_files, tolerance=0.1):
    """Return paths where a correction removed more than ``tolerance`` of the feedback's additions.

    Additions are the words a feedback edit introduced (edited minus parent). A
    correction may restyle around them, but must not take the requested change away.
    """
    from collections import Counter
    words=lambda value:Counter(re.findall(r"[\w#.-]+",str(value or '').casefold()))
    lost=[]
    for path,edited in edited_files.items():
        if not isinstance(edited,str) or edited==parent_files.get(path) or path not in candidate_files:
            continue
        added=words(edited)-words(parent_files.get(path,''))
        total=sum(added.values())
        if not total:
            continue
        missing=sum((added-words(candidate_files[path])).values())
        if missing>tolerance*total:
            lost.append(path)
    return lost


def _review_and_improve_feedback_ui(db, run, original, files, usage, staged, preview_key, build, rendered):
    """Screenshot QA and route-scoped correction of the feedback version before publishing.

    The feedback-edited files are the baseline: corrections edit their main regions in
    place (never regenerate from pre-feedback checkpoints), are rejected if they would
    remove the requested change, and anything not corrected stays listed as unresolved.
    """
    if run.ui_mode.value not in ('STANDARD', 'DBIM'):
        return files, build, rendered, None
    from app.models import LLMConfiguration, RunEvent
    from app.services.visual_review import review_visual_output, repair_tasks, should_repair, quality_status
    from app.services.render_validation import inspect_preview, ensure_no_runtime_errors
    from app.services.preview import build_preview
    from app.services.ui_composition import apply_ui_composition
    from app.services.form_contract import apply_form_contract
    from app.services.asset_references import reconcile_asset_references, adapt_preview_routes, dbim_visual_gaps, reject_missing_source_assets, repair_unselected_asset_references
    from app.services.generation import reject_instruction_leaks
    from app.services.clarifications import approved_content
    from app.services.repair_passes import strip_repair_state

    configuration = db.query(LLMConfiguration).filter_by(name='default').first()
    if not configuration:
        return files, build, rendered, {'status':'SKIPPED','reason':'No configured visual-review model.','routes':[], 'repair_attempts':0}
    plan = strip_repair_state(original.get('execution_plan', {}))
    parent_files = original.get('generated_files', {})
    report = review_visual_output(rendered, plan, configuration, usage)
    attempts = 0
    improved_routes = set()
    unresolved = []
    previous = None
    stop_reason = None

    def write_staged(source_files):
        for relative,content in source_files.items():
            target=(staged/relative).resolve()
            if staged.resolve() not in target.parents:raise ValueError('Visual correction file escapes workspace')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(content,encoding='utf-8')

    def keep(routes, status, reason, findings_by_route):
        for route in routes:
            unresolved.append({'kind':'visual','route':route,'status':status,'reason':str(reason)[:500],'findings':findings_by_route.get(route,[])})

    while should_repair(report, attempts, previous):
        tasks = repair_tasks(report)
        if previous:
            old_keys={(r.get('route'),f.get('area'),f.get('problem')) for r in previous.get('routes',[]) for f in r.get('findings',[]) if f.get('priority') in ('HIGH','MEDIUM','LOW')}
            new_keys={(r.get('route'),f.get('area'),f.get('problem')) for r in report.get('routes',[]) for f in r.get('findings',[]) if f.get('priority') in ('HIGH','MEDIUM','LOW')}
            improved_routes.update(route for route,_,_ in old_keys-new_keys)
        body_tasks=[item for item in tasks if item.get('scope')!='SHARED_SHELL']
        shell_tasks=[item for item in tasks if item.get('scope')=='SHARED_SHELL']
        findings={item['route']:item.get('findings',[]) for item in body_tasks}
        if shell_tasks:
            keep(['shared-shell'],'NOT_ATTEMPTED','Shared header, navigation and footer are not changed automatically after feedback; the feedback version was kept.',
                 {'shared-shell':[f for item in shell_tasks for f in item.get('findings',[])]})
        if not body_tasks:
            stop_reason='Only shared-shell findings remain; they are listed for review and were not changed automatically after feedback.'
            break
        db.add(RunEvent(run_id=run.id, step_id='feedback_visual_correction', status=run.status.value,
            message=f'Visual review found issues after feedback; correcting the feedback version in place (pass {attempts+1})', details={'routes':list(findings)}))
        db.commit()
        instruction=('Resolve these rendered visual findings in the selected main regions only. Keep every change the user just requested; '
                     'do not restore earlier wording, layout or colours. Findings by route: '+json.dumps(findings,ensure_ascii=False))
        prev_files,prev_build,prev_rendered=files,build,rendered
        try:
            candidate,counts=apply_page_edits(files,list(findings),run.ui_technology,instruction,configuration,plan)
        except Exception as error:
            if isinstance(error,RunStopped):raise
            keep(list(findings),'KEPT_PREVIOUS',error,findings)
            stop_reason='Automatic visual correction could not run; the feedback version was kept and the findings remain open.'
            break
        for name,value in counts.items():
            if isinstance(value,(int,float)): usage[name]=usage.get(name,0)+value
        lost=feedback_regressions(parent_files,files,candidate)
        if lost:
            keep(list(findings),'KEPT_PREVIOUS','The correction would have removed the requested feedback change in: '+', '.join(lost),findings)
            stop_reason='A visual correction was rejected because it removed the requested feedback change; the feedback version was kept.'
            break
        try:
            candidate=apply_form_contract(apply_ui_composition(candidate, original.get('assets',[]), run.ui_technology, run.ui_mode.value), plan.get('screen_contract',{}), run.ui_technology)
            candidate=adapt_preview_routes(reconcile_asset_references(candidate,original.get('assets',[])),run.ui_technology)
            candidate,asset_report=repair_unselected_asset_references(candidate,original.get('assets',[]))
            if asset_report.get('references'):candidate['asset-fallback-report.json']=json.dumps(asset_report,indent=2)
            reject_missing_source_assets(candidate,original.get('assets',[]))
            reject_instruction_leaks(candidate,original.get('requirements',''),approved_content(original.get('owner_answers',{})))
            reject_instruction_leaks(candidate,original.get('refinement',{}).get('feedback',''))
            if run.ui_mode.value=='DBIM':
                gaps=dbim_visual_gaps(candidate,original.get('assets',[]))
                if gaps:raise ValueError('Automatic visual correction violated DBIM structure or assets: '+', '.join(gaps))
                _assert_dbim_palette(parent_files,candidate)
            if json.loads(candidate['pages.json']) != json.loads(original['generated_files']['pages.json']):
                raise ValueError('Automatic visual correction changed the existing page manifest')
            write_staged(candidate)
            candidate_build=build_preview(staged,preview_key,run.ui_technology,run.ui_mode.value)
            candidate_rendered=inspect_preview({**original,'generated_files':candidate,'build_result':candidate_build},preview_key)
            ensure_no_runtime_errors(candidate_rendered)
        except ValueError as error:
            # Restore the feedback version in staging; it already passed these checks.
            write_staged(prev_files)
            build=build_preview(staged,preview_key,run.ui_technology,run.ui_mode.value)
            files,rendered=prev_files,prev_rendered
            keep(list(findings),'KEPT_PREVIOUS',error,findings)
            stop_reason='A visual correction failed its checks and was discarded; the feedback version was kept.'
            break
        files,build,rendered=candidate,candidate_build,candidate_rendered
        previous=report
        attempts+=1
        report=review_visual_output(rendered,plan,configuration,usage)
    if stop_reason:
        report['stop_reason']=stop_reason
    elif repair_tasks(report) and report.get('status')!='COMPLETED':
        report['stop_reason']='Automatic correction paused because visual review could not complete for every route.'
    elif repair_tasks(report) and previous and not should_repair(report,attempts,previous):
        report['stop_reason']='Automatic visual correction stopped because the latest review showed no further measurable improvement.'
    report['repair_attempts']=attempts
    report['improved_routes']=sorted(improved_routes)
    report['unresolved_repairs']=unresolved
    report['remaining_actionable_findings']=sum(1 for item in report.get('routes',[]) for finding in item.get('findings',[]) if finding.get('priority') in ('HIGH','MEDIUM','LOW'))
    report['actionable_findings']=report['remaining_actionable_findings']
    report['quality_status']=quality_status(report)
    return files,build,rendered,report


def _assert_dbim_palette(parent_files, files):
    """DBIM edits may only use the current palette group and functional colours."""
    visible = lambda data:'\n'.join(v for k,v in data.items() if k.endswith(('.css','.html','.jsx','.tsx','.js')))
    existing = {c.upper() for c in re.findall(r'#[0-9a-fA-F]{6}',visible(parent_files))}
    previous = re.findall(r'--primary\s*:\s*(#[0-9a-fA-F]{6})',visible(parent_files))
    group = next((g for g in PALETTES.values() if previous and g[0]==previous[-1].upper()),[])
    functional = {t['hex'].upper() for t in TOKENS.get('functional_colours',[]) if t.get('hex')}
    introduced = {c.upper() for c in re.findall(r'#[0-9a-fA-F]{6}',visible(files))}-existing
    if introduced - set(group) - functional:
        raise ValueError('Correction introduced colors outside the current DBIM palette or functional tokens')


def publish_in_place(db, run, original, files, usage, fixed_journey_plan=None):
    """Build privately, then replace this run's output; restore both folders on failure."""
    checkpoint('feedback staging')
    import hashlib
    import shutil
    from datetime import datetime, timezone
    from app.models import GeneratedFile, RunStatus, RunEvent
    from app.settings import settings
    from app.services.generation import reject_instruction_leaks
    from app.services.asset_references import reconcile_asset_references, adapt_preview_routes, dbim_visual_gaps, reject_missing_source_assets, repair_unselected_asset_references
    from app.services.preview import build_preview

    from app.services.ui_composition import apply_ui_composition
    files = apply_ui_composition(files, original.get('assets', []), run.ui_technology, run.ui_mode.value)
    from app.services.form_contract import apply_form_contract
    files = apply_form_contract(files, original.get('execution_plan', {}).get('screen_contract', {}), run.ui_technology)
    assets = original.get('assets',[])
    from app.services.feedback_dependencies import validate_mock_changes
    validate_mock_changes(original.get('generated_files',{}),files,original.get('execution_plan',{}).get('screen_contract',{}))
    files = adapt_preview_routes(reconcile_asset_references(files,assets),run.ui_technology)
    files,asset_fallback_report=repair_unselected_asset_references(files,assets)
    if asset_fallback_report['references']:
        files['asset-fallback-report.json']=json.dumps(asset_fallback_report,indent=2)
    reject_missing_source_assets(files,assets)
    from app.services.clarifications import approved_content
    reject_instruction_leaks(files,original['requirements'],approved_content(original.get('owner_answers',{})))
    reject_instruction_leaks(files,original['refinement']['feedback'])
    if run.ui_mode.value == 'DBIM':
        gaps = dbim_visual_gaps(files,assets)
        if gaps:
            raise ValueError('Feedback removed required DBIM structure or assets: '+', '.join(gaps))
    token = original['feedback_update']['id']
    workspace = Path(settings.workspace_root).resolve()/str(run.id)
    source = workspace/'source'
    staged = workspace/('feedback-stage-'+token)
    source_backup = workspace/('feedback-backup-'+token)
    preview_key = str(run.id)+'-feedback-'+token
    preview = Path(settings.preview_root)/str(run.id)
    staged_preview = Path(settings.preview_root)/preview_key
    preview_backup = Path(settings.preview_root)/(preview_key+'-backup')
    staged.mkdir(parents=True,exist_ok=False)
    source_moved = preview_moved = source_installed = preview_installed = False
    committed = False
    try:
        for relative,content in files.items():
            target = (staged/relative).resolve()
            if staged.resolve() not in target.parents:
                raise ValueError('Feedback file escapes workspace')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(content,encoding='utf-8')
        for asset in assets:
            original_asset = (source/asset['path']).resolve()
            target = (staged/asset['path']).resolve()
            if source.resolve() not in original_asset.parents or staged.resolve() not in target.parents:
                raise ValueError('Unsafe asset path')
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(original_asset,target)
        build = build_preview(staged,preview_key,run.ui_technology,run.ui_mode.value)
        old_report = source/'validation-report.json'
        report = json.loads(old_report.read_text()) if old_report.is_file() else {}
        from app.services.render_validation import inspect_preview
        rendered=inspect_preview({**original,'generated_files':files,'build_result':build},preview_key)
        if original.get('execution_plan',{}).get('screen_contract'):
            from app.services.render_validation import ensure_no_runtime_errors
            ensure_no_runtime_errors(rendered)
        files,build,rendered,visual_report=_review_and_improve_feedback_ui(db,run,original,files,usage,staged,preview_key,build,rendered)
        report['rendered_validation']=rendered
        report.update({'build':build,'generator':{'provider':'preview-feedback-update'},'feedback_updated_at':datetime.now(timezone.utc).isoformat()})
        state = {**original,'generated_files':files,'rendered_validation':rendered,'build_result':build,'findings':build['findings']+ [f for f in original.get('findings',[]) if f.get('status')=='MANUAL_REVIEW_REQUIRED'],
                 'approval_status':'READY_FOR_REVIEW','llm_metadata':{'provider':'preview-feedback-update'},'token_usage':usage,
                 'feedback_update':{**original['feedback_update'],'status':'APPLIED','updated_at':report['feedback_updated_at']}}
        if visual_report is not None:
            state['visual_review']=visual_report
            if visual_report.get('unresolved_repairs'):
                state['unresolved_repairs']=visual_report['unresolved_repairs']
            files['visual-review.json']=json.dumps(visual_report,indent=2,ensure_ascii=False)
            (staged/'visual-review.json').write_text(files['visual-review.json'],encoding='utf-8')
        if run.ui_mode.value == 'DBIM' and 'data-carousel-slide' in '\n'.join(files.values()):
            state['findings'].append({'page':'/','check':'approved-first-ccps-carousel-banner','status':'MANUAL_REVIEW_REQUIRED','source':'DBIM A.4.1.2 / 7.4','note':'Carousel uses existing public content and selected toolkit visuals. Supply the approved first CCPS banner and ministry banners for production compliance.'})
        from app.services.repair_passes import strip_repair_state
        state['execution_plan'] = strip_repair_state(original['execution_plan'])
        from app.services.compatibility_actions import capture_action_baseline
        state['compatibility_baseline']=capture_action_baseline(original,run.ui_technology,run.ui_mode.value)
        if original['refinement']['colors']:
            state['execution_plan']['theme_override'] = original['refinement']['colors']
        contract=state['execution_plan'].get('screen_contract')
        if contract:
            from app.services.srs_contract import coverage_report
            state['srs_coverage']=coverage_report(contract,files)
            state['findings'].extend(feedback_coverage_findings(contract,state['srs_coverage']))
            report['srs_coverage']=state['srs_coverage']
            files['srs-coverage.json']=json.dumps(state['srs_coverage'],indent=2)
            (staged/'srs-coverage.json').write_text(files['srs-coverage.json'],encoding='utf-8')
        if state.get('specification') and (contract or {}).get('pipeline') != 'SIMPLE_POC':
            from app.services.production_pipeline import revise_for_feedback, verification_report
            requested=original['refinement'].get('routes')
            state['specification'],state['task_graph']=revise_for_feedback(state['specification'],state.get('task_graph',{}),original['refinement']['feedback'],requested,known_routes=[p['route'] for p in build['pages']])
            affected=set(original['feedback_update'].get('dependency_plan',{}).get('affected_routes') or [p['route'] for p in build['pages']])
            for task in state['task_graph'].get('tasks',[]):
                if task['capability']=='verification' and task.get('route') in affected:task['status']='NEEDS_REVIEW'
            from app.models import LLMConfiguration
            from app.services.journey_validation import plan_journeys, execute_journeys
            configuration=db.query(LLMConfiguration).filter_by(name='default').first()
            journey_contract={**(contract or {}),'source_text':(contract or {}).get('source_text','')+'\nUser feedback: '+original['refinement']['feedback']}
            from app.services.feedback_dependencies import regression_plan
            state['journey_plan']=fixed_journey_plan or regression_plan(original.get('journey_plan'),state['specification'],journey_contract,files,configuration,checkpoint_root('agent-checkpoints'),usage)
            from app.services.journey_validation import validate_plan
            validate_plan(state['journey_plan'],state['specification'])
            state['journey_validation']=execute_journeys(state['journey_plan'],preview_key,build['pages'])
            state['verification_evidence']=verification_report(state['specification'],state.get('srs_coverage',{}),rendered,state['journey_validation'])
            if state['verification_evidence']['release_status']=='BLOCKED':
                failures=[o['action'] for o in state['verification_evidence']['obligations'] if o['status']=='FAILED']
                raise FeedbackJourneyFailure('Feedback browser journeys failed; previous output is preserved: '+'; '.join(failures[:3] or [state['journey_validation'].get('error','Journey execution did not complete')]),state['journey_plan'],state['journey_validation'])
            state['execution_plan']['specification']=state['specification']
            state['execution_plan']['task_graph']=state['task_graph']
            for name,key in [('specification.json','specification'),('agent-tasks.json','task_graph'),('verification-evidence.json','verification_evidence'),('journey-plan.json','journey_plan'),('journey-results.json','journey_validation')]:
                files[name]=json.dumps(state[key],indent=2)
                (staged/name).write_text(files[name],encoding='utf-8')
        from app.services.compatibility import compatibility_report
        standards_report=compatibility_report(state,run.ui_technology,run.ui_mode.value)
        from app.services.feedback_dependencies import new_standards_failures
        regressions=new_standards_failures(compatibility_report(original,run.ui_technology,run.ui_mode.value),standards_report)
        if regressions and (contract or {}).get('acceptance_policy') != 'POC':raise ValueError('Feedback introduced automatic standards failures; previous output is preserved: '+'; '.join(f.get('title','Check')+' on '+f.get('page','unknown page') for f in regressions[:5]))
        if regressions:
            state['findings'].extend(regressions)
        report['verification_checklist']=standards_report['verification_checklist']
        report['action_plan']=standards_report['action_plan']
        report['feedback_dependencies']=state['feedback_update'].get('dependency_plan',{})
        if state.get('journey_plan'):
            state['feedback_update']['regression_count']=state['journey_plan'].get('retained_regression_count',0)
            state['feedback_update']['new_case_count']=state['journey_plan'].get('new_case_count',0)
        (staged/'validation-report.json').write_text(json.dumps(report,indent=2))
        from app.services.agent_workflow import sync_workflow
        sync_workflow(state,'feedback_applied','WAITING_FOR_APPROVAL','Feedback applied to this version; checks and publication recorded')
        workflow_text=json.dumps(state.get('agent_workflow',{}),indent=2)
        (staged/'agent-workflow.json').write_text(workflow_text,encoding='utf-8')
        state['generated_files']={**state['generated_files'],'agent-workflow.json':workflow_text}
        # Existing artifact IDs are updated in place so source readers and ZIP links stay stable.
        records = {a.path:a for a in db.query(GeneratedFile).filter_by(run_id=run.id).all()}
        for path in staged.rglob('*'):
            if not path.is_file():
                continue
            relative = path.relative_to(staged).as_posix()
            content = path.read_bytes()
            record = records.get(relative)
            if record is None:
                record = GeneratedFile(run_id=run.id,path=relative)
                db.add(record)
            record.checksum = hashlib.sha256(content).hexdigest()
            record.size_bytes = len(content)
        checkpoint('feedback publication')
        from app.services.run_control import publication_fence
        publication_fence(db,run.id)
        source.rename(source_backup); source_moved=True
        staged.rename(source); source_installed=True
        if preview.exists():
            preview.rename(preview_backup); preview_moved=True
        staged_preview.rename(preview); preview_installed=True
        run.state = state
        run.status = RunStatus.WAITING_FOR_APPROVAL
        run.errors = []
        db.add(RunEvent(run_id=run.id,step_id='feedback_applied',status=run.status.value,message='Feedback applied to this run; preview and ZIP updated',details={}))
        db.commit()
        committed = True
    except Exception:
        db.rollback()
        if source_installed:
            shutil.rmtree(source)
        if source_moved:
            source_backup.rename(source)
        if preview_installed:
            shutil.rmtree(preview)
        if preview_moved:
            preview_backup.rename(preview)
        raise
    finally:
        for temporary in (staged,staged_preview) + ((source_backup,preview_backup) if committed else ()):
            if temporary.exists():
                shutil.rmtree(temporary,ignore_errors=True)

