"""Domain-neutral handoffs: source identity and frontend route ownership live in code."""
import copy
import hashlib
import json
import re
import unicodedata
from pathlib import Path

VERSION=3
COLLECTIONS=('sections','fields','controls','interactions','states','requirement_ids')
ROUTE=re.compile(r'/(?:[a-z0-9]+(?:-[a-z0-9]+)*(?:/[a-z0-9]+(?:-[a-z0-9]+)*)*)?')
_PLACEHOLDER=re.compile(r'^(?:\{[^{}]+\}|\[[^\[\]]+\]|<[^<>]+>|:[a-zA-Z][a-zA-Z0-9_-]*|-?(?:id|[a-zA-Z][a-zA-Z0-9_-]*(?:Id|ID|_id|-id)|slug|uuid|identifier|recordKey|itemKey))$',re.I)
_STAFF_AUDIENCE=re.compile(r'(?<![a-z0-9])(staff|administrator|admin|editor|reviewer|moderator|operator|publisher|content manager|employee|official)(?![a-z0-9])',re.I)


def normalize_route(route):
    """Compile common SRS/model route placeholders to stable static page routes.

    Record identity belongs in page state/query data, not a generated filename.
    Unsafe absolute, traversal, query and fragment inputs are left for the route
    validator to reject rather than being silently rewritten.
    """
    if not isinstance(route,str):return route
    value=route.strip()
    if not value or re.match(r'^[a-z][a-z0-9+.-]*://',value,re.I) or value.startswith('//') or any(c in value for c in ('\\','?','#','%')):
        return route
    if not value.startswith('/'):value='/'+value
    raw_parts=value.split('/')[1:]
    if any(part in ('.','..') for part in raw_parts):return route
    parts=[]
    for part in raw_parts:
        if not part:continue
        if _PLACEHOLDER.fullmatch(part):
            parts.append('detail')
            continue
        # Normalize ordinary human-authored route names such as /User_Profile.
        normalized=unicodedata.normalize('NFKD',part).encode('ascii','ignore').decode('ascii').lower()
        normalized=re.sub(r'[^a-z0-9]+','-',normalized).strip('-')
        if not normalized:return route
        parts.append(normalized)
    return '/'+'/'.join(parts) if parts else '/'


def normalize_audience(value):
    """Map arbitrary source personas to the renderer's public/staff shell class."""
    if isinstance(value,(list,tuple,set)):
        labels=[str(item).strip() for item in value if item is not None and str(item).strip()]
        label=', '.join(labels)
    elif value is None:
        label=''
    elif isinstance(value,str):
        label=value.strip()
    else:
        label=str(value).strip()
    return ('staff' if _STAFF_AUDIENCE.search(label) else 'public'),label


class PlanningContractError(ValueError):
    def __init__(self,issues):
        self.issues=issues
        super().__init__('Planning contract needs repair: '+'; '.join(i['message'] for i in issues))


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def normalize_screen(screen):
    """Preserve structured field metadata while compiling known label representations."""
    if not isinstance(screen,dict):raise ValueError('Screen must be an object')
    result=copy.deepcopy(screen)
    if 'route' in result:result['route']=normalize_route(result['route'])
    if 'audience' in result:
        audience,audience_label=normalize_audience(result.get('audience'))
        result['audience']=audience
        if audience_label and audience_label.casefold() not in ('public','staff'):
            result.setdefault('audience_label',audience_label)
    for field in COLLECTIONS:
        if field not in result:continue
        values=result[field]
        if not isinstance(values,list):raise ValueError('Screen '+str(result.get('route'))+' '+field+' must be a list')
        labels=[];structured=[]
        for item in values:
            if isinstance(item,str) and item.strip():labels.append(item)
            elif field!='requirement_ids' and isinstance(item,dict):
                label=item.get('label',item.get('name'))
                if not isinstance(label,str) or not label.strip():raise ValueError('Structured '+field+' needs a nonempty label or name; no inferred labels')
                labels.append(label);structured.append(copy.deepcopy(item))
            else:raise ValueError('Invalid '+field+' item; use a string or a labelled element definition')
        result[field]=list(dict.fromkeys(labels))
        if structured:
            key='field_specifications' if field=='fields' else field+'_specifications'
            result.setdefault(key,[])
            for definition in structured:
                if definition not in result[key]:result[key].append(definition)
    return result


def compile_plan(contract, require_interpretation=True, allow_incomplete=False):
    """Validate references and assign code-owned stable IDs without domain guesses."""
    result=copy.deepcopy(contract);issues=[]
    def issue(code,message,**context):issues.append({'code':code,'message':message,'action':'Repair only the affected source-backed contract; preserve other obligations.',**context})
    inventory=result.get('source_inventory',{}).get('requirements',{})
    rows=result.get('requirements',[])
    if not isinstance(rows,list):raise PlanningContractError([{'code':'REQUIREMENTS_SCHEMA','message':'Requirements must be a list'}])
    known={};seen=set()
    for row in rows:
        identifier=row.get('id') if isinstance(row,dict) else None
        if not isinstance(identifier,str) or not identifier:issue('REQUIREMENT_ID','Requirement needs an existing source ID');continue
        if identifier in seen:issue('DUPLICATE_REQUIREMENT','Duplicate source requirement '+identifier,requirement_id=identifier)
        seen.add(identifier)
        if inventory and identifier not in inventory:issue('UNKNOWN_REQUIREMENT','Invented source requirement '+identifier,requirement_id=identifier)
        elif identifier in inventory:
            # Model paraphrases never replace the authoritative registered text.
            for key in ('text','source_start','source_end','source_excerpts','source_chunks'):
                if key in inventory[identifier]:row[key]=copy.deepcopy(inventory[identifier][key])
        known[identifier]=row
    for identifier in set(inventory)-set(known):issue('MISSING_REQUIREMENT','Source requirement omitted: '+identifier,requirement_id=identifier)
    if not known:issue('NO_REQUIREMENTS','No source-backed requirements were registered')
    raw_screens=result.get('screens',[])
    if not isinstance(raw_screens,list):raise PlanningContractError([{'code':'SCREEN_SCHEMA','message':'Screens must be a list'}])
    base_counts={}
    for screen in raw_screens:
        route=normalize_route(screen.get('route')) if isinstance(screen,dict) else None
        if isinstance(route,str) and ROUTE.fullmatch(route):
            base=('index' if route=='/' else route[1:].replace('/','-'))+'.html'
            base_counts[base]=base_counts.get(base,0)+1
    screens=[];route_map={};paths=set();route_aliases={}
    for value in raw_screens:
        try:screen=normalize_screen(value)
        except ValueError as error:issue('SCREEN_SCHEMA',str(error));continue
        for field in COLLECTIONS:screen.setdefault(field,[])
        route=screen.get('route');title=screen.get('title')
        if isinstance(value,dict) and isinstance(value.get('route'),str):route_aliases[value['route']]=route
        if not isinstance(route,str) or not ROUTE.fullmatch(route):issue('UNSAFE_ROUTE','Invalid static route '+repr(route));continue
        if route in route_map:issue('DUPLICATE_ROUTE','Distinct screens share '+route,route=route);continue
        if not isinstance(title,str) or not title.strip():issue('SCREEN_TITLE','Screen '+route+' needs a title',route=route)
        for identifier in screen['requirement_ids']:
            if identifier not in known:issue('UNKNOWN_SCREEN_REQUIREMENT','Screen '+route+' cites unknown '+identifier,route=route,requirement_id=identifier)
        screen['screen_id']='screen-'+digest(route)[:16]
        path=('index' if route=='/' else route[1:].replace('/','-'))+'.html'
        if base_counts.get(path,0)>1:path=path[:-5]+'-'+digest(route)[:10]+'.html'
        screen['path']=path;paths.add(path)
        route_map[route]=screen;screens.append(screen)
    if not route_map:issue('NO_SCREENS','No source-required frontend screen was planned')
    if route_map and '/' not in route_map:issue('ENTRY_ROUTE','Entry route / must be assigned to a source-required task')
    interpretations=(result.get('semantic_interpretation') or {}).get('requirements',[])
    if not isinstance(interpretations,list):raise PlanningContractError([{'code':'INTERPRETATION_SCHEMA','message':'Interpretations must be a list','action':'Return a structured interpretation for each registered requirement.'}])
    interpreted={};obligations=[]
    for row in interpretations:
        if not isinstance(row,dict):issue('INTERPRETATION_SCHEMA','Interpretation must be an object');continue
        identifier=row.get('id')
        if identifier not in known:issue('UNKNOWN_INTERPRETATION','Interpretation cites unknown '+str(identifier));continue
        if identifier in interpreted:issue('DUPLICATE_INTERPRETATION','Repeated interpretation '+identifier)
        interpreted[identifier]=row
        parts=row.get('parts',[])
        if not isinstance(parts,list):
            issue('OBLIGATION_SCHEMA','Obligation parts must be a list',requirement_id=identifier);row['parts']=[];continue
        if not parts:issue('MISSING_DISPOSITION','No obligation parts for '+identifier,requirement_id=identifier)
        for part in parts:
            if not isinstance(part,dict):issue('OBLIGATION_SCHEMA','Obligation must be an object',requirement_id=identifier);continue
            kind=part.get('kind');mapped=part.get('routes',[]);quote=part.get('source_quote')
            if isinstance(mapped,list):mapped=[route_aliases.get(route,route) if isinstance(route,str) else route for route in mapped]
            if not isinstance(part.get('description'),str) or not part['description'].strip():issue('OBLIGATION_DESCRIPTION','Obligation '+identifier+' needs its source-backed behavior',requirement_id=identifier)
            if kind not in ('UI','SERVICE','MANUAL'):issue('OBLIGATION_KIND','Unclassified obligation '+identifier,requirement_id=identifier)
            if not isinstance(mapped,list) or any(not isinstance(r,str) or r not in route_map for r in mapped):issue('UNKNOWN_ROUTE','Obligation '+identifier+' has unregistered routes',requirement_id=identifier);mapped=[]
            part['routes']=list(dict.fromkeys(mapped))
            if kind=='UI' and not mapped:issue('UNMAPPED_UI','UI obligation '+identifier+' needs an implementing screen',requirement_id=identifier)
            if kind in ('SERVICE','MANUAL') and mapped:issue('EXTERNAL_ROUTE','External obligation '+identifier+' must use external evidence',requirement_id=identifier)
            from app.services.source_interpretation import exact_excerpt
            try:match=exact_excerpt(known[identifier].get('text',''),quote);part['source_quote']=match.group()
            except ValueError as error:issue('SOURCE_EVIDENCE',identifier+': '+str(error),requirement_id=identifier)
            part['obligation_id']='obligation-'+digest([identifier,kind,quote,part.get('description')])[:20]
            part['screen_ids']=[route_map[r]['screen_id'] for r in mapped]
            for route in mapped:
                if identifier not in route_map[route]['requirement_ids']:route_map[route]['requirement_ids'].append(identifier)
            obligations.append({'id':part['obligation_id'],'requirement_id':identifier,'kind':kind,'screen_ids':part['screen_ids'],'routes':mapped})
    permitted={'UNMAPPED_UI'} if allow_incomplete else set()
    blocking_issues=[item for item in issues if item.get('code') not in permitted]
    if blocking_issues:raise PlanningContractError(blocking_issues)
    for identifier,row in interpreted.items():
        parts=row.get('parts',[])
        known[identifier]['routes']=list(dict.fromkeys(route for part in parts for route in part.get('routes',[])))
        known[identifier]['kind']='UI' if any(part.get('kind')=='UI' for part in parts) else 'SERVICE' if any(part.get('kind')=='SERVICE' for part in parts) else 'MANUAL'
    if require_interpretation:
        for identifier in set(known)-set(interpreted):issue('MISSING_INTERPRETATION','No semantic disposition for '+identifier,requirement_id=identifier)
    blocking_issues=[item for item in issues if item.get('code') not in permitted]
    if blocking_issues:raise PlanningContractError(blocking_issues)
    result['screens']=screens
    result['route_registry']={'version':VERSION,'screens':[{k:s[k] for k in ('screen_id','route','path','requirement_ids')} for s in screens],'obligations':obligations}
    result['contract_compiler']={'version':VERSION,'status':'PARTIAL' if issues else 'STRUCTURALLY_VALID','issues':issues,'note':'Compiled identity/reference checks do not certify semantic or functional completeness.'}
    return result


class PlanningCheckpoints:
    """Project-scoped, input-keyed snapshots; revalidate every loaded handoff."""
    def __init__(self,root,source,configuration,context=None):
        from app.services.model_routing import routing_fingerprint
        self.key=digest({'version':VERSION,'source':source,'routing':routing_fingerprint(configuration),'endpoint':getattr(configuration,'api_base_url',None),'api_version':getattr(configuration,'api_version',None),'context':context or {}})
        self.root=Path(root)/'planning-contracts'/self.key
    def load(self,stage):
        path=self.root/(stage+'.json')
        if not path.is_file():return None
        try:
            envelope=json.loads(path.read_text(encoding='utf-8'))
            if envelope.get('key')!=self.key or envelope.get('digest')!=digest(envelope.get('data')):return None
            return copy.deepcopy(envelope['data'])
        except (ValueError,KeyError,TypeError):return None
    def save(self,stage,data):
        from app.services.atomic_files import atomic_text
        atomic_text(self.root/(stage+'.json'),json.dumps({'key':self.key,'digest':digest(data),'data':data},ensure_ascii=False))
