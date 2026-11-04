"""Compile source-backed setup recipes into independent declarative cases."""
import copy
import math
from urllib.parse import urlsplit,parse_qsl
from app.services.production_pipeline import bind_source_quote


def normalize_route_context(case):
    route=case.get('route')
    if not isinstance(route,str):raise ValueError('Journey needs a source route')
    parts=urlsplit(route)
    if parts.scheme or parts.netloc or parts.fragment or not parts.path.startswith('/'):
        raise ValueError('Journey route must be a local source path without a fragment')
    query=case.get('query',{})
    if parts.query:
        pairs=parse_qsl(parts.query,keep_blank_values=True,strict_parsing=True)
        if query or len(dict(pairs))!=len(pairs):raise ValueError('Ambiguous journey query parameters')
        query=dict(pairs)
    if not isinstance(query,dict) or len(query)>16 or any(not isinstance(k,str) or not k or len(k)>80 or not isinstance(v,str) or len(v)>512 for k,v in query.items()):
        raise ValueError('Journey query must contain bounded literal string parameters')
    case['route']=parts.path
    if query:case['query']=query


def compile_journeys(plan, source):
    result=copy.deepcopy(plan)
    recipes=result.pop('setup_library',[])
    if not isinstance(recipes,list) or len(recipes)>50:
        raise ValueError('setup_library must contain at most 50 source-backed recipes')
    registry={}
    for recipe in recipes:
        key=recipe.get('setup_id') if isinstance(recipe,dict) else None
        if not isinstance(key,str) or not key or key in registry:
            raise ValueError('Setup IDs must be unique nonempty strings')
        if not isinstance(recipe.get('route'),str) or not recipe['route']:
            raise ValueError('Setup recipe needs its starting source route')
        normalize_route_context(recipe)
        recipe['source_quote']=bind_source_quote(source,recipe.get('source_quote'))
        steps=recipe.get('steps')
        if not isinstance(steps,list) or not steps or not all(isinstance(s,dict) for s in steps):
            raise ValueError('Setup recipe needs declarative steps')
        registry[key]=recipe
    for case in result.get('journeys',[]):
        normalize_route_context(case)
        setup_id=case.pop('setup_id',None)
        if setup_id is None:continue
        if case.get('status')!='AUTOMATED' or setup_id not in registry:
            raise ValueError('Automated case must reference a known setup_id')
        recipe=registry[setup_id]
        if not isinstance(case.get('steps'),list):raise ValueError('Case needs outcome steps')
        if not any(s.get('action','').startswith('expect_') for s in case['steps']):
            raise ValueError('Case must assert its own outcome after setup')
        case['outcome_route']=case['route']
        if case.get('query'):case['outcome_query']=case.pop('query')
        case['route']=recipe['route']
        if recipe.get('query'):case['query']=copy.deepcopy(recipe['query'])
        case['steps']=copy.deepcopy(recipe['steps'])+case['steps']
        case['setup_evidence']={'setup_id':setup_id,'source_quote':recipe['source_quote'],'step_count':len(recipe['steps'])}
    for case in result.get('journeys',[]):
        inputs={}
        def bind_value(value):
            if isinstance(value,dict) and '$input_value' in value:
                if set(value)-{'$input_value','as'}:raise ValueError('Input reference may contain only $input_value and as')
                key=value['$input_value']
                if not isinstance(key,str) or key not in inputs:raise ValueError('Input value reference must identify a previously entered control in this case')
                literal=copy.deepcopy(inputs[key]);kind=value.get('as','literal')
                if kind=='literal':return literal
                if kind!='number':raise ValueError('Input reference conversion must be literal or number')
                try:number=float(literal)
                except (ValueError,TypeError):raise ValueError('Numeric input reference needs an entered finite numeric literal')
                if not math.isfinite(number):raise ValueError('Numeric input reference must be finite')
                return int(number) if number.is_integer() else number
            if isinstance(value,dict):return {key:bind_value(child) for key,child in value.items()}
            if isinstance(value,list):return [bind_value(child) for child in value]
            return value
        for step in case.get('steps',[]):
            if step.get('action') in ('fill','select','check'):
                for key in ('selector','control_id'):
                    if isinstance(step.get(key),str):inputs[step[key]]=step.get('value',True)
            if step.get('action') in ('expect_mock_state','expect_value','expect_checked') and 'value' in step:
                step['value']=bind_value(step['value'])
    return result


def merge_targeted_cases(previous, replacement, rejected_ids):
    """Keep accepted cases unchanged; replace precisely the rejected IDs."""
    new=replacement.get('journeys',[])
    ids=[case.get('case_id') for case in new]
    if set(ids)!=set(rejected_ids) or len(ids)!=len(set(ids)):
        raise ValueError('Targeted repair must return each rejected case_id exactly once, and no accepted cases. Required IDs: '+', '.join(sorted(rejected_ids))+'. Received IDs: '+', '.join(str(identifier) for identifier in ids))
    original={case['case_id']:case for case in previous['journeys']}
    for case in new:
        if case.get('obligation_id')!=original[case['case_id']]['obligation_id']:
            raise ValueError('Targeted repair cannot change the source obligation')
    repaired={case['case_id']:case for case in new}
    return {**previous,'journeys':[copy.deepcopy(repaired.get(c['case_id'],c)) for c in previous['journeys']]}
