"""Recover independent frontend tasks without disguising unfinished output."""
import hashlib
import json
import re
from pathlib import Path
from app.services.atomic_files import atomic_text


class ModelOutputError(ValueError):
    """Invalid generated data, eligible for task repair rather than whole-run failure."""


def recoverable(error):
    if isinstance(error,(ModelOutputError,json.JSONDecodeError)):return True
    text=str(error).lower()
    return any(word in text for word in ('output was truncated','finish responding within','read timed out','read timeout','unable to connect to llm','connection was interrupted','server disconnected','remoteprotocolerror','http 408','http 409','http 425','http 429','http 500','http 502','http 503','http 504','http 520','http 521','http 522','http 523','http 524','http 529','overloaded'))


def request_timeout(stage, requested):
    if stage in ('screen-implementation','screen-layout','screen-behavior','generation','feedback'):
        return max(requested,300)
    if stage in ('screen-planning','mock-data'):
        return max(requested,240)
    return requested


def initial_screen_output_budget(provider, stage, requested):
    """Keep the caller's task sizing; provider/model capacity is resolved in llm."""
    return requested


def screen_cache(root, screen, plan, fixtures):
    # Excludes run UUID and task status. Includes every semantic generation input.
    prompt_package=plan.get('agent_prompts',{}) if isinstance(plan.get('agent_prompts'),dict) else {}
    route_prompts=prompt_package.get('route_prompts',{}) if isinstance(prompt_package.get('route_prompts'),dict) else {}
    route_prompt=route_prompts.get(screen.get('route'),{}) if isinstance(route_prompts.get(screen.get('route')),dict) else {}
    global_brief=prompt_package.get('global_brief',{}) if isinstance(prompt_package.get('global_brief'),dict) else {}
    key={'version':2,'screen':screen,'technology':plan.get('ui_technology'),'mode':plan.get('mode'),
         'source':plan.get('screen_contract',{}).get('source_fingerprint'),
         'fixtures':fixtures,'identity':plan.get('identity'),'assets':plan.get('assets'),
         'tokens':plan.get('design_tokens'),'routes':plan.get('page_manifest'),
         'templates':plan.get('template_references'),'domain_inspiration':plan.get('domain_inspiration'),
         'prompt_package_version':prompt_package.get('version'),
         'shared_prompt':global_brief.get('master_prompt'),
         'route_prompt':route_prompt.get('generation_prompt')}
    digest=hashlib.sha256(json.dumps(key,sort_keys=True,default=str).encode()).hexdigest()
    return Path(root)/(digest+'.json')


def split_screen_request(request, messages, root, progress=None):
    """Generate and checkpoint a screen as independent markup, styles and behavior."""
    # Bump this when recovery artifact boundaries change so an older monolithic
    # layout/style checkpoint cannot skip the new chunked path.
    key=hashlib.sha256(json.dumps({'recovery_version':4,'messages':messages},sort_keys=True).encode()).hexdigest()
    root=Path(root)
    layout_cache=root/(key+'-layout.json')
    markup_splits_cache=root/(key+'-markup-splits.json')
    styles_cache=root/(key+'-styles.json')
    behavior_cache=root/(key+'-behavior.json')
    if layout_cache.is_file():
        layout=json.loads(layout_cache.read_text(encoding='utf-8'))
    else:
        if progress:progress('Recovering screen as section-sized markup, styling and behavior tasks')
        context={}
        try:context=json.loads(next(item['content'] for item in messages if item.get('role')=='user'))
        except (StopIteration,TypeError,ValueError):pass
        screen=context.get('screen',{}) if isinstance(context,dict) else {}
        sections=list(dict.fromkeys(str(value) for value in screen.get('sections',[]) if str(value).strip()))
        if not sections:sections=[str(screen.get('title') or 'Main content')]
        try:markup_splits=json.loads(markup_splits_cache.read_text(encoding='utf-8')) if markup_splits_cache.is_file() else {}
        except (OSError,ValueError):markup_splits={}
        source_groups=[sections[index:index+3] for index in range(0,len(sections),3)]
        groups=[{'sections':group,'fields':[],'controls':[],'include_section_heading':True} for group in source_groups]
        def terms(value):
            return {re.sub(r'(?:ing|ed|s)$','',word.casefold()) for word in re.findall(r'[a-zA-Z0-9]+',str(value)) if len(word)>2 and word.casefold() not in {'the','and','for','with','from','select','show','view','change','details','information','summary','list','display','available'}}
        for kind in ('fields','controls'):
            for label in list(dict.fromkeys(str(value) for value in screen.get(kind,[]) if str(value).strip())):
                label_terms=terms(label)
                scores=[len(label_terms & terms(' '.join(group['sections']))) for group in groups]
                best=max(scores,default=0)
                candidates=[index for index,score in enumerate(scores) if score==best]
                target=min(candidates,key=lambda index:len(groups[index]['fields'])+len(groups[index]['controls'])) if best else min(range(len(groups)),key=lambda index:len(groups[index]['fields'])+len(groups[index]['controls']))
                groups[target][kind].append(label)
        pieces=[]
        def split_group(group):
            candidates=[kind for kind in ('sections','fields','controls') if len(group[kind])>1]
            if not candidates:return None
            kind=max(candidates,key=lambda item:len(group[item]))
            values=group[kind];middle=(len(values)+1)//2
            left={name:list(group[name]) for name in ('sections','fields','controls')}
            right={name:list(group[name]) for name in ('sections','fields','controls')}
            left[kind]=values[:middle];right[kind]=values[middle:]
            if kind!='sections':
                left['include_section_heading']=False;right['include_section_heading']=False
                other='controls' if kind=='fields' else 'fields'
                left[other]=[];right[other]=[]
                anchors=[' '.join(left['sections']+left[kind]),' '.join(right['sections']+right[kind])]
                for label in group[other]:
                    scores=[len(terms(label)&terms(anchor)) for anchor in anchors]
                    totals=[len(item['fields'])+len(item['controls']) for item in (left,right)]
                    target=0 if scores[0]>scores[1] else 1 if scores[1]>scores[0] else (0 if totals[0]<=totals[1] else 1)
                    (left if target==0 else right)[other].append(label)
            else:
                left['include_section_heading']=right['include_section_heading']=group.get('include_section_heading',True)
                for field_kind in ('fields','controls'):
                    for label in group[field_kind]:
                        scores=[len(terms(label)&terms(' '.join(item['sections']))) for item in (left,right)]
                        target=0 if scores[0]>=scores[1] else 1
                        (left if target==0 else right)[field_kind].append(label)
            return left,right
        def generate_group(group,depth=0):
            group_id=hashlib.sha256(json.dumps(group,sort_keys=True).encode()).hexdigest()[:20]
            piece_cache=root/(key+'-markup-'+group_id+'.json')
            if piece_cache.is_file():
                piece=json.loads(piece_cache.read_text(encoding='utf-8'));pieces.append(piece);return
            if group_id in markup_splits:
                left,right=markup_splits[group_id]
                generate_group(left,depth+1);generate_group(right,depth+1);return
            task={'recovery_chunk':True,'route':screen.get('route'),'screen_title':screen.get('title'),
                  'sections':group['sections'],'fields':group['fields'],'controls':group['controls'],
                  'include_section_heading':group.get('include_section_heading',True)}
            chunk_messages=[{'role':'system','content':
                'Generate only one semantic HTML fragment for the assigned page sections. Return exactly one strict JSON object with string keys html, css, javascript. Put the fragment in html and use empty strings for css and javascript. Do not generate a full site, shell, other sections, markdown, or explanations. Preserve supplied field labels, controls, and source-grounded behavior.'}]
            chunk_messages.append({'role':'user','content':'Generate concise semantic inner HTML for only this assigned screen chunk: '+json.dumps(task,ensure_ascii=False)+'. Include a section heading only when include_section_heading is true; otherwise keep the assigned section as context and do not repeat its heading. Include the relevant fields/controls with exact data-srs-field labels. Keep repeated records and seat maps data-driven. Return exactly {"html":"...","css":"","javascript":""}; no CSS or JavaScript.'})
            try:
                result=request(chunk_messages,7000 if depth==0 else 4500 if depth==1 else 2800,stage='screen-section')
                if not isinstance(result,dict) or not isinstance(result.get('html'),str):raise ModelOutputError('Section markup task must contain an html string')
                piece={'html':result['html'],'sections':list(group['sections']),
                       'fields':list(group['fields']),'controls':list(group['controls'])}
                atomic_text(piece_cache,json.dumps(piece));pieces.append(piece)
            except (ValueError,RuntimeError) as error:
                if not recoverable(error):raise
                split=split_group(group)
                if not split:raise
                left,right=split
                markup_splits[group_id]=[left,right]
                atomic_text(markup_splits_cache,json.dumps(markup_splits))
                generate_group(left,depth+1);generate_group(right,depth+1)
        for group in groups:generate_group(group)
        from html import escape
        layout={'html':'<h1>'+escape(str(screen.get('title') or 'Screen'))+'</h1>'+''.join(piece['html'] for piece in pieces),
                'chunks':pieces}
        atomic_text(layout_cache,json.dumps(layout))
    if 'css' in layout and isinstance(layout.get('css'),str):
        css=layout['css']  # Reuse layout checkpoints written by the previous recovery format.
    elif styles_cache.is_file():
        css=json.loads(styles_cache.read_text(encoding='utf-8')).get('css','')
    else:
        chunks=layout.get('chunks') or [{'html':layout['html'],'sections':[]}]
        css_parts=[]
        for index,chunk in enumerate(chunks):
            chunk_cache=root/(key+'-styles-'+str(index)+'.json')
            if chunk_cache.is_file():
                css_parts.append(json.loads(chunk_cache.read_text(encoding='utf-8')).get('css',''))
                continue
            compact_context={}
            try:
                compact_context=json.loads(next(item['content'] for item in messages if item.get('role')=='user'))
            except (StopIteration,TypeError,ValueError):
                pass
            screen_context=compact_context.get('screen',{}) if isinstance(compact_context,dict) else {}
            style_task={'route':screen_context.get('route'),'screen_title':screen_context.get('title'),
                        'sections':chunk.get('sections',[]),'html':chunk['html'],
                        'theme_tokens':compact_context.get('tokens',{}),
                        'css_contract':compact_context.get('css_contract',{}),
                        'style_guidance':{key:compact_context.get('ux_blueprint',{}).get(key) for key in
                                          ('layout','composition','visual_hierarchy','component_treatment','mobile_reflow')
                                          if isinstance(compact_context.get('ux_blueprint'),dict) and compact_context['ux_blueprint'].get(key)},
                        'template_guidance':compact_context.get('template_guidance',{}).get('visual_composition',{})
                                          if isinstance(compact_context.get('template_guidance'),dict) else {},
                        'css_scope':compact_context.get('css_scope')}
            def request_styles(sections,budget):
                task=dict(style_task);task['sections']=sections
                rule_limit=8 if len(sections)<=1 else 16
                style_messages=[{'role':'system','content':
                    'You are a CSS-only screen styling worker. Generate styles only for the supplied fixed HTML fragment. Return exactly one strict JSON object with one string property named css. Do not generate a complete site, file map, HTML, JavaScript, markdown, or explanations. Keep selectors route-scoped, concise, responsive, keyboard-visible, and consistent with the supplied theme tokens and color/font contract.'},
                    {'role':'user','content':
                    f'Style only the named section(s) in this fixed markup chunk; do not rewrite HTML or JavaScript. Use the supplied visual direction and CSS scope. Return exactly {{"css":"..."}}. Keep CSS concise: shared design tokens only, no shared-shell styles, no reset/base rules, and at most {rule_limit} focused rules including responsive and focus states.\n'+json.dumps(task,ensure_ascii=False)}]
                styled=request(style_messages,budget,stage='screen-styles')
                if not isinstance(styled,dict) or not isinstance(styled.get('css'),str):
                    raise ModelOutputError('Screen styles task must contain a css string')
                return styled['css']
            try:
                chunk_css=request_styles(chunk.get('sections',[]),3500)
            except (ValueError,RuntimeError) as error:
                if 'truncat' not in str(error).casefold() and 'output cap' not in str(error).casefold():raise
                sections=chunk.get('sections',[])
                if progress:progress('CSS output reached its cap; splitting styles by planned section')
                if len(sections)>1:
                    section_css=[]
                    for section in sections:
                        try:section_css.append(request_styles([section],1800))
                        except (ValueError,RuntimeError) as section_error:
                            if 'truncat' not in str(section_error).casefold() and 'output cap' not in str(section_error).casefold():raise
                            section_css.append('')
                    chunk_css='\n'.join(section_css)
                else:
                    chunk_css=''
                if not chunk_css.strip():
                    scope=style_task.get('css_scope') or '#main'
                    chunk_css=(f'{scope} section{{display:grid;gap:1rem;padding:clamp(1rem,3vw,1.5rem);'
                              'background:var(--surface);border:1px solid var(--soft);border-radius:1rem}'
                              f'{scope} h2,{scope} h3{{color:var(--ink);line-height:1.25}}'
                              f'{scope} input,{scope} select,{scope} textarea{{width:100%;max-width:100%;padding:.75rem;'
                              'border:1px solid var(--soft);border-radius:.5rem;font:inherit}'
                              f'{scope} button{{min-height:2.75rem;padding:.65rem 1rem;border:0;border-radius:.5rem;'
                              'background:var(--primary);color:var(--surface);font:inherit;font-weight:650}'
                              f'@media(max-width:48rem){{{scope} section{{padding:1rem}}}}')
                    if progress:progress('Applied compact token-based styling fallback for a section whose CSS response was truncated')
            atomic_text(chunk_cache,json.dumps({'css':chunk_css}))
            css_parts.append(chunk_css)
        css='\n'.join(css_parts)
        atomic_text(styles_cache,json.dumps({'css':css}))
    if behavior_cache.is_file():
        behavior=json.loads(behavior_cache.read_text(encoding='utf-8'))
    else:
        behavior_messages=[{'role':'system','content':
            'You are a client-side interaction worker. Implement only JavaScript behavior for the supplied fixed HTML and CSS fragment. Return exactly one strict JSON object with one string property named javascript. Do not generate a site, file map, HTML, CSS, markdown, or explanations. Use only supplied frontend mock state and source-required interactions; no backend calls or real payment/authentication handling.'},
            {'role':'user','content':'The screen markup and styles are fixed: '+json.dumps({'html':layout['html'],'css':css})+'. Implement the planned interactions against these exact IDs and supplied shared mock schema. Use small functions and data-driven rendering for repeated content. Do not rewrite markup or styles.'}]
        try:
            behavior=request(behavior_messages,10000,stage='screen-behavior')
        except (ValueError,RuntimeError) as error:
            if not recoverable(error):raise
            context={}
            try:context=json.loads(next(item['content'] for item in messages if item.get('role')=='user'))
            except (StopIteration,TypeError,ValueError):pass
            screen_context=context.get('screen',{}) if isinstance(context,dict) else {}
            interactions=list(dict.fromkeys(str(item) for item in screen_context.get('interactions',[]) if str(item).strip()))
            if not interactions:raise
            if progress:progress('JavaScript output reached its cap; splitting screen behavior into resumable interaction tasks')
            fixtures=context.get('fixtures',{}) if isinstance(context,dict) else {}
            fixture_schema={name:sorted({str(field) for row in rows[:2] if isinstance(row,dict) for field in row})
                            for name,rows in (fixtures.get('collections',{}) if isinstance(fixtures,dict) else {}).items()
                            if isinstance(rows,list)}
            def generate_interaction_group(items,tag):
                group_cache=root/(key+'-behavior-'+tag+'.json')
                if group_cache.is_file():return json.loads(group_cache.read_text(encoding='utf-8'))['javascript']
                task={'route':screen_context.get('route'),'screen_title':screen_context.get('title'),
                      'interactions':items,'planned_fields':screen_context.get('fields',[]),
                      'planned_controls':screen_context.get('controls',[]),'source_requirements':context.get('requirements',[]),
                      'source_obligation_parts':context.get('source_obligation_parts',[]),
                      'fixtures_schema':fixture_schema,'fixed_html':layout['html'],'css_scope':context.get('css_scope')}
                compact=[{'role':'system','content':'Implement only the listed client-side interaction(s) for this fixed screen. Return exactly {"javascript":"..."}. The HTML and CSS are immutable. Use the existing selectors, labels, route map and PortalMock read()/write(data) contract. Implement only the listed interactions; do not duplicate handlers or initialization for unrelated controls. No fetch, backend calls, real authentication/payment, HTML or CSS output.'},
                         {'role':'user','content':json.dumps(task,ensure_ascii=False)}]
                try:
                    result=request(compact,3500,stage='screen-behavior')
                    if not isinstance(result,dict) or not isinstance(result.get('javascript'),str):
                        raise ModelOutputError('Interaction task must contain a javascript string')
                    atomic_text(group_cache,json.dumps(result))
                    return result['javascript']
                except (ValueError,RuntimeError) as group_error:
                    if not recoverable(group_error):raise
                    if len(items)<2:
                        compact_task={key:value for key,value in task.items() if key not in ('fixed_html','source_requirements','source_obligation_parts')}
                        compact[1]['content']=json.dumps(compact_task,ensure_ascii=False)
                        result=request(compact,1800,stage='screen-behavior')
                        if not isinstance(result,dict) or not isinstance(result.get('javascript'),str):
                            raise ModelOutputError('Compact interaction task must contain a javascript string')
                        atomic_text(group_cache,json.dumps(result))
                        return result['javascript']
                    middle=(len(items)+1)//2
                    return '\n{\n'+generate_interaction_group(items[:middle],tag+'a')+'\n}\n{\n'+generate_interaction_group(items[middle:],tag+'b')+'\n}\n'
            groups=[interactions[index:index+3] for index in range(0,len(interactions),3)]
            behavior={'javascript':'\n'.join(generate_interaction_group(group,'g'+str(index)) for index,group in enumerate(groups))}
            atomic_text(behavior_cache,json.dumps(behavior))
    if not isinstance(behavior,dict) or not isinstance(behavior.get('javascript'),str):
        raise ModelOutputError('Screen behavior must contain a javascript string')
    if not behavior_cache.is_file():atomic_text(behavior_cache,json.dumps(behavior))
    return {'html':layout['html'],'css':css,'javascript':behavior['javascript']}


def unavailable_screen(title):
    from html import escape
    return {'html':'<section><h1>'+escape(title)+'</h1><p role="status">This page is temporarily unavailable.</p></section>','css':'','javascript':''}


def recovery_warning(route,error,stage='screen-implementation'):
    return {'route':route,'stage':stage,'status':'DEFERRED','incomplete':True,
            'message':str(error),'action':'Retry generation to resume unfinished tasks. Completed compatible screen checkpoints are preserved.'}


def runtime_failures(rendered):
    # Infrastructure/unfinished checker failures are not evidence that a screen is broken.
    if not rendered.get('executed') or rendered.get('status')!='COMPLETED' or rendered.get('errors'):return []
    routes={}
    for row in rendered.get('results',[]):
        if row.get('console_errors'):routes.setdefault(row['page'],[]).extend(row['console_errors'])
        for image in row.get('snapshot',{}).get('images',[]):
            if image.get('loaded') is False and image.get('src'):
                routes.setdefault(row['page'],[]).append('Visible image did not load at '+str(image.get('selector') or 'an unnamed image')+': '+str(image.get('src'))[:240])
    return [{'route':route,'errors':list(dict.fromkeys(errors))} for route,errors in routes.items()]


def fixture_cache(root,contract):
    key={'version':1,'source':contract.get('source_fingerprint'),'screens':contract.get('screens'),'records':contract.get('source_layout')}
    return Path(root)/(hashlib.sha256(json.dumps(key,sort_keys=True,default=str).encode()).hexdigest()+'.json')


def compatible_fixture_checkpoint(root,accepted_root,contract,plan):
    # Upgrade old checkpoints only when an accepted screen proves compatibility.
    for path in sorted(Path(root).glob('*/fixtures.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            candidate=json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(candidate.get('collections'),dict):continue
            if any(screen_cache(accepted_root,s,plan,candidate).is_file() for s in contract['screens']):return candidate
        except (ValueError,OSError,AttributeError):continue
    return None
