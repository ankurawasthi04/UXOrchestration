"""Source-derived, declarative browser journeys. No arbitrary code execution."""
import httpx
import json,re
from html.parser import HTMLParser
from datetime import date
from app.services.production_pipeline import checked_request

ACTIONS = {'click','fill','select','check','reload','open_record','expect_visible','expect_notice','expect_hidden','expect_text','expect_value','expect_checked','expect_valid','expect_url','expect_invalid','expect_validation_error','expect_mock_state','expect_state_text'}


def validate_form_preconditions(plan, files, specification=None):
    from app.services.journey_oracle import validate_form_inventory
    return validate_form_inventory(plan, files, specification)


def validate_plan(plan, specification, source_text=None,allow_partial=False,files=None):
    if not isinstance(plan, dict) or not isinstance(plan.get('journeys'), list):
        raise ValueError('Expected journeys list')
    obligations = {o['id']: o for o in specification['obligations'] if o['verification'] == 'USER_JOURNEY'}
    seen = set();cases=set();case_ids=set()
    if len(plan['journeys']) > 1000:
        raise ValueError('At most 1000 journeys per run; execution uses bounded batches')
    for case in plan['journeys']:
        identifier = case.get('obligation_id')
        key=(identifier,case.get('case_id',identifier))
        if identifier not in obligations:
            raise ValueError('Unknown obligation ID '+str(identifier)+'. Use only supplied USER_JOURNEY obligation IDs: '+', '.join(obligations))
        if key in cases:raise ValueError('Duplicate case ID '+str(key)+'. Each success/error/state case needs a distinct case_id; do not repeat identical cases.')
        seen.add(identifier)
        cases.add(key)
        if plan.get('schema_version')==2:
            if case.get('case_id') in case_ids:raise ValueError('case_id must be unique across the whole plan')
            case_ids.add(case.get('case_id'))
        if plan.get('schema_version')==2 and (not isinstance(case.get('case_id'),str) or not case['case_id']):raise ValueError('New plans require a case_id for each case')
        if case.get('status') not in {'AUTOMATED', 'MANUAL'}:
            raise ValueError('Journey status must be AUTOMATED or MANUAL')
        if source_text is not None:
            quote=' '.join(str(case.get('source_quote','')).split())
            if not quote or quote not in ' '.join(source_text.split()):
                raise ValueError('Journey source_quote must be an exact continuous excerpt from the supplied source, preserving wording. Received: '+quote[:250])
        targets=obligations[identifier]['routes']
        routes={s['route'] for s in specification.get('screens',[])}|{r for o in obligations.values() for r in o['routes']}
        if case.get('route') not in routes:raise ValueError('Journey must start on a known source route')
        if case.get('status')=='AUTOMATED' and case.get('route') not in targets:
            paths={s.get('path') for s in specification.get('screens',[]) if s['route'] in targets}
            def reaches(step):
                if step.get('action')=='open_record':return step.get('route') in targets
                value=str(step.get('value',''));destination=(value.split('#',1)[1] if '#' in value else value).split('?',1)[0]
                return step.get('action')=='expect_url' and (destination in targets or destination in paths)
            if not any(reaches(step) for step in case.get('steps',[])):
                raise ValueError('Case '+str(case.get('case_id',identifier))+': cross-page prerequisite starts at '+str(case['route'])+' but must assert navigation to source outcome routes '+str(targets)+' with expect_url. HTML paths: '+str(sorted(p for p in paths if p))+'. React values: index.html# followed by the exact route. Keep prerequisite creation, then test the required outcome on its actual target page.')
            case['target_routes']=targets
        if case.get('status') == 'MANUAL':
            if not case.get('reason'):
                raise ValueError('Manual journeys need an actionable reason')
            continue
        steps = case.get('steps', [])
        if not isinstance(steps, list) or not 1 <= len(steps) <= 30:
            raise ValueError('Automated journey needs 1 to 30 steps')
        if not any(s.get('action', '').startswith('expect_') for s in steps):
            raise ValueError('Automated journey '+str(identifier)+' must include an explicit expect_visible, expect_text, expect_url, expect_invalid or expect_validation_error step. Use MANUAL with a reason if no supported assertion is possible.')
        for step in steps:
            action = step.get('action')
            if action not in ACTIONS:
                raise ValueError('Unsupported browser action '+str(action)+'. Use only: '+', '.join(sorted(ACTIONS))+'. Navigation must click a real UI link/button, then assert expect_url.')
            if action=='reload' and step.get('selector'):
                raise ValueError('reload refreshes the current page and has no selector or destination. Navigate by clicking a real UI link/button, then assert expect_url; do not use reload to change pages.')
            if action=='reload' and re.search(r'\bnavigate to\b',step.get('expected_behavior',''),re.I):
                raise ValueError('reload cannot navigate to another page. Preserve the required destination and click its actual navigation control before expect_url.')
            if action=='open_record':
                from app.services.ui_bindings import mock_path
                if step.get('route') not in routes or not isinstance(step.get('record_query'),dict) or not 1<=len(step['record_query'])<=16:
                    raise ValueError('Record navigation needs a known route and bounded record_query bindings')
                for name,path in step['record_query'].items():
                    if not isinstance(name,str) or not name or len(name)>80:raise ValueError('Invalid record parameter')
                    mock_path(path)
            if action not in {'expect_url','expect_mock_state','reload','open_record'} and not isinstance(step.get('selector'), str):
                raise ValueError('Action needs a CSS selector')
            if re.search(r'\$\{[^}]+\}|\{\{[^}]+\}\}',step.get('selector') or ''):
                raise ValueError('Unresolved selector placeholder is not executable. Use an actual stable control selector from the generated screen. Runtime-generated IDs are not known literals; preserve the required action and state assertion without inventing an ID.')
            if action in {'fill','select','expect_text','expect_value','expect_url'} and not isinstance(step.get('value'), str):
                raise ValueError('Case '+str(case.get('case_id'))+': '+action+' needs a string literal value; received '+repr(step.get('value'))+'. Preserve the source-required assertion and supply its actual expected literal. Message visibility uses expect_notice; JSON subsets use expect_mock_state.')
            if action.startswith('expect_') and not step.get('expected_behavior'):
                raise ValueError('Assertion must explain the source-required outcome')
            if action in {'expect_text','expect_url'} and not step['value'].strip():
                raise ValueError('Empty outcome assertions cannot establish behaviour')
            if action=='expect_checked' and not isinstance(step.get('value'),bool):raise ValueError('Checked expectation needs a boolean')
            if action in ('expect_mock_state','expect_state_text'):
                path=step.get('path')
                if not isinstance(path,list) or not 0<=len(path)<=12 or any(not isinstance(p,(str,int)) or isinstance(p,bool) or isinstance(p,int) and p<0 or isinstance(p,str) and (not p or p in ('__proto__','prototype','constructor')) for p in path):raise ValueError('Mock assertion needs a safe literal property path; [] selects the whole mock object')
                if action=='expect_mock_state' and ('value' not in step or len(json.dumps(step['value']))>6000):raise ValueError('Mock assertion needs a bounded JSON expected value')
                if action=='expect_state_text' and not step.get('path'):raise ValueError('State text assertion needs a nonempty literal mock path')
    if not allow_partial and seen != set(obligations):
        raise ValueError('Add automated cases or actionable MANUAL cases for omitted obligation IDs: '+', '.join(sorted(set(obligations)-seen)))
    if plan.get('schema_version')==2:
        from app.services.journey_oracle import validate_scenarios
        validate_scenarios(plan,files)


def plan_journeys(specification, contract, files, configuration, cache_root, usage):
    from app.services.journey_oracle import plan_source_journeys
    return plan_source_journeys(specification, contract, files, configuration, cache_root, usage)


def execute_journeys(plan, preview_key, pages):
    from app.services.run_control import checkpoint,RunStopped
    checkpoint('browser journeys')
    if len(plan['journeys'])>20:
        batches=[execute_journeys({'journeys':plan['journeys'][i:i+20]},preview_key,pages) for i in range(0,len(plan['journeys']),20)]
        revisions={b.get('checker_revision') for b in batches}
        return {'checker_revision':next(iter(revisions)) if len(revisions)==1 else None,'executed':all(b.get('executed') for b in batches),'status':'COMPLETED' if all(b.get('executed') for b in batches) else 'FAILED',
                'results':[r for b in batches for r in b.get('results',[])],'elapsed_seconds':sum(b.get('elapsed_seconds',0) for b in batches),
                'errors':[b.get('error') for b in batches if not b.get('executed')],'execution_batches':len(batches)}
    try:
        response = httpx.post('http://validator:9000/journeys', json={
            'preview_key': preview_key, 'pages': pages, 'journeys': plan['journeys']
        }, timeout=httpx.Timeout(360, connect=10))
        response.raise_for_status()
        result=response.json();checkpoint('browser journey results');return result
    except Exception as error:
        if isinstance(error,RunStopped):raise
        return {'executed': False, 'status': 'FAILED', 'results': [], 'error': str(error)[:600]}
