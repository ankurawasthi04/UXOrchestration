"""Compile bounded UI operations from actual artifacts, never product-specific rules."""
import copy
import hashlib
import json
import re
from urllib.parse import urlsplit,parse_qsl


def mock_path(path):
    if not isinstance(path,list) or not 1<=len(path)<=12 or any(
        isinstance(p,bool) or not isinstance(p,(str,int)) or isinstance(p,int) and p<0
        or isinstance(p,str) and (not p or p in {'__proto__','prototype','constructor'}) for p in path):
        raise ValueError('Record bindings require a bounded literal mock property path')
    return path


def route_scripts(files,route):
    marker=hashlib.sha256(route.encode()).hexdigest()[:16]
    return '\n'.join(part for name,code in files.items() if name.endswith(('.js','.jsx','.tsx'))
        for part in re.findall(r'/\*SCREEN_START:'+marker+r'\*/(.*?)/\*SCREEN_END:'+marker+r'\*/',code,re.S))


def destination(value,manifest):
    value=str(value)
    if '#' in value and value.split('#',1)[1].startswith('/'):
        value=value.split('#',1)[1]
    parsed=urlsplit(value)
    if parsed.scheme or parsed.netloc:return None
    route=next((p['route'] for p in manifest if parsed.path in (p['route'],p.get('path'))),None)
    return (route,dict(parse_qsl(parsed.query))) if route else None


def binding_registry(files):
    from app.services.journey_oracle import FormInventory,page_sources
    from app.services.srs_contract import dynamic_binding_markup
    manifest=json.loads(files.get('pages.json','{"pages":[]}'))['pages']
    react=any(name.endswith(('.jsx','.tsx')) for name in files)
    manifest=[{**page,'preview_path':('index.html#'+page['route']) if react else page['path']} for page in manifest]
    pages=page_sources(files);controls={};navigation={};record_queries={}
    for route,markup in pages.items():
        parser=FormInventory();parser.feed(markup)
        static=list(parser.nodes)
        code=route_scripts(files,route)
        parser.feed(dynamic_binding_markup(code))
        for node in parser.nodes:
            attrs=node['attrs'];selector=None
            if attrs.get('id') and re.fullmatch(r'[\w-]+',attrs['id']):selector='#'+attrs['id']
            elif attrs.get('data-srs-field') and '${' not in attrs['data-srs-field']:
                selector=node['tag']+'[data-srs-field='+json.dumps(attrs['data-srs-field'])+']'
            if selector:
                key=hashlib.sha256((route+'|'+selector).encode()).hexdigest()[:16]
                controls[key]={'route':route,'selector':selector,'tag':node['tag'],'label':attrs.get('data-srs-field') or attrs.get('name') or attrs.get('id')}
        for node in static:
            href=node['attrs'].get('href');target=destination(href,manifest) if href else None
            if not target:continue
            selector='nav[aria-label="Main navigation"] a[href='+json.dumps(href)+']'
            if parser.resolve(selector) is None:selector='a[href='+json.dumps(href)+']'
            if parser.resolve(selector) is not None:
                navigation.setdefault(route,[]).append({'route':target[0],'query':target[1],'selector':selector})
        # Only parameters used for exact record lookup are required contexts;
        # free-text search and unrelated URL parameters are not record identity.
        required={}
        for variable,parameter in re.findall(r'''\b(?:const|let|var)\s+(\w+)\s*=\s*\w+\.get\(['"]([^'"]+)['"]\)''',code):
            field=re.search(r'\.find\(\s*\w+\s*=>\s*\w+\.(\w+)\s*===?\s*'+re.escape(variable)+r'\b',code)
            if field:required[parameter]=field[1]
        if required:record_queries[route]=required
    return {'version':1,'pages':manifest,'controls':controls,'navigation':navigation,'record_queries':record_queries}


def compile_bound_actions(plan,registry):
    result=copy.deepcopy(plan)
    routes={p['route'] for p in registry['pages']}
    for case in result.get('journeys',[]):
        route=case['route'];query=dict(case.get('query',{}));steps=[]
        original=case.get('steps',[])
        for index,raw in enumerate(original):
            step=copy.deepcopy(raw);action=step.get('action')
            if not isinstance(action,str):raise ValueError('Bound operation requires an action')
            if 'control_id' in step:
                identifier=step.pop('control_id');control=registry['controls'].get(identifier)
                if not control or control['route']!=route:raise ValueError('Control binding is unknown or belongs to another route')
                if step.get('selector') and step['selector']!=control['selector']:raise ValueError('Control binding cannot override its registered selector')
                step['selector']=control['selector']
                step['binding_id']=identifier
            elif step.get('selector'):
                found=[key for key,item in registry['controls'].items() if item['route']==route and item['selector']==step['selector']]
                if len(found)==1:step['binding_id']=found[0]
                elif action in {'click','fill','select','check'} and re.fullmatch(r'#[\w-]+',step['selector']):
                    available=[{'control_id':key,'selector':item['selector'],'label':item['label']} for key,item in registry['controls'].items() if item['route']==route]
                    raise ValueError('Unknown UI control '+step['selector']+' on '+route+'. Use an actual registered control_id from '+json.dumps(available,ensure_ascii=False)+'. Do not invent a button: input-driven interactions may need only fill followed by the source-required assertion. Preserve the expected outcome.')
            if action=='reload' and index+1<len(original) and original[index+1].get('action')=='expect_url':
                next_route=destination(original[index+1].get('value'),registry['pages'])
                if next_route and next_route!=(route,query):
                    step={'action':'navigate','route':next_route[0],'query':next_route[1]}
                    action='navigate'
                    case.setdefault('binding_notes',[]).append('Compiled a declared cross-page destination into its actual navigation control; reload cannot change pages.')
            if action=='navigate':
                target=step.get('route');target_query=step.get('query',{})
                matches=[n for n in registry['navigation'].get(route,[]) if n['route']==target and n['query']==target_query]
                unique={n['selector'] for n in matches}
                if len(unique)!=1:raise ValueError('No unique registered navigation control from '+route+' to '+str(target)+'. Record selection uses open_record; do not invent a selector or use reload.')
                steps.append({'action':'click','selector':next(iter(unique)),'expected_behavior':step.get('expected_behavior','Open the declared source destination')})
                steps[-1]['binding_id']='navigation:'+route+'->'+target
                route=target;query=target_query
                continue
            if action=='open_record':
                target=step.get('route');bindings=step.get('record_query')
                required=registry['record_queries'].get(target,{})
                if target not in routes or not required or not isinstance(bindings,dict) or set(bindings)!=set(required):
                    raise ValueError('open_record must bind every registered record parameter on a known detail route')
                for key,path in bindings.items():
                    try:
                        mock_path(path)
                    except ValueError as error:
                        raise ValueError('open_record.record_query['+repr(key)+'] must be a JSON array of literal mock property keys and indexes, not a record value. Received '+repr(path)+'. Select the actual stored identity, for example ["collections", "ACTUAL_COLLECTION", 0, '+json.dumps(required[key])+']. Use the storage shape in mock_data; do not copy this example collection name or supply a code string.') from error
                    if path[-1]!=required[key]:raise ValueError('Record query path must select the registered identity field '+required[key])
                step['preview_path']=next(p.get('preview_path',p['path']) for p in registry['pages'] if p['route']==target)
                route=target;query={key:'<bound record>' for key in bindings}
            elif action=='click':
                links=[n for n in registry['navigation'].get(route,[]) if n['selector']==step.get('selector')]
                if len(links)==1:route=links[0]['route'];query=links[0]['query']
            elif action.startswith('expect_'):
                if action=='expect_url':
                    target=destination(step.get('value'),registry['pages'])
                    if target:route,query=target
                required=registry['record_queries'].get(route,{})
                if required and action in {'expect_value','expect_checked','expect_mock_state','expect_state_text'} and not set(required)<=set(query):
                    raise ValueError('Record-dependent assertion on '+route+' has no selected record. Use open_record with registered record_query paths, or source-backed list-record navigation; a generic header link cannot select a record.')
            steps.append(step)
        case['steps']=steps
    return result
