"""Repair prerequisite setup without changing a case's source outcome."""
import copy
import json
from app.services.production_pipeline import checked_request,bind_source_quote
from app.services.journey_compiler import compile_journeys


def add_missing_setup(plan,error,source,forms,files,configuration,cache_root,usage,specification=None):
    marker=': the asserted mock collection starts empty.'
    message=str(error)
    if not message.startswith('Case ') or marker not in message:raise error
    identifier=message[5:message.index(marker)]
    case=next((c for c in plan['journeys'] if c['case_id']==identifier),None)
    if case is None or case.get('setup_evidence'):raise error
    # A draft may already create its prerequisite but declare the outcome
    # screen as its starting route. Bind those unchanged steps to their unique
    # actual form instead of prepending duplicate creation actions.
    initial=[]
    for step in case.get('steps',[]):
        if step.get('action')=='expect_url':break
        initial.append(step)
    fields={s.get('selector') for s in initial if s.get('action') in ('fill','select','check')}
    clicks={s.get('selector') for s in initial if s.get('action')=='click'}
    candidates=[route for route,items in forms.items() if any(fields and fields<={f.get('selector') for f in form.get('fields',[])} and clicks.intersection(form.get('buttons',[])) for form in items)]
    if len(candidates)==1 and candidates[0]!=case['route']:
        updated=copy.deepcopy(plan)
        target=next(c for c in updated['journeys'] if c['case_id']==identifier)
        target['outcome_route']=target['route'];target['route']=candidates[0]
        target['setup_evidence']={'reason':'Existing creation steps bound to their unique supplied form route; all actions and assertions retained.','step_count':0}
        return updated
    def validate(result):
        if not isinstance(result,dict) or set(result)!={'setup'}:raise ValueError('Return only the prerequisite setup object')
        recipe=result['setup']
        if not isinstance(recipe,dict):raise ValueError('Setup must be an object')
        creation_routes={route for route,items in forms.items() if any(form.get('fields') for form in items)}
        if creation_routes and recipe.get('route') not in creation_routes:
            raise ValueError('Setup must start on a supplied creation-form route: '+', '.join(sorted(creation_routes))+'. The outcome page has no creation form; do not fill its nonexistent controls.')
        recipe['source_quote']=bind_source_quote(source,recipe.get('source_quote'))
        recipe['setup_id']='prerequisite'
        compiled=compile_journeys({'setup_library':[recipe],'journeys':[{**copy.deepcopy(case),'setup_id':'prerequisite'}]},source)
        steps=recipe.get('steps',[])
        from app.services.journey_validation import ACTIONS
        if any(s.get('action') not in ACTIONS for s in steps):raise ValueError('Setup actions must use supported controls; navigate is unsupported. Click a real link or button, then assert expect_url.')
        if not any(s.get('action')=='click' for s in steps):raise ValueError('Setup must create the record using the source UI, never seed browser storage')
        if not any(s.get('action')=='expect_url' for s in steps):raise ValueError('Setup must navigate to the original outcome page and assert its URL')
        if specification is not None:
            from app.services.journey_validation import validate_plan
            from app.services.journey_oracle import validate_form_inventory
            validate_plan(compiled,specification,source,allow_partial=True,files=files)
            validate_form_inventory(compiled,files,specification)
        # Core validation checks required inputs, selectors, known routes and
        # source assertions after this recipe is compiled into the original case.
    result=checked_request(configuration,'prerequisite-planning',{
        'source':source,'forms':forms,'fixtures':files.get('mock-data.json'),'frontend':{k:v for k,v in files.items() if k.endswith(('.html','.js','.jsx','.tsx'))},
        'pages':json.loads(files.get('pages.json','{"pages":[]}'))['pages'],
        'supported_actions':['click','fill','select','check','reload','expect_url','expect_text','expect_visible','expect_notice','expect_mock_state','expect_state_text','expect_value','expect_checked','expect_valid','expect_hidden'],
        'navigation_protocol':'Setup route MUST be a key in creation_forms containing the actual creation inputs, NOT the original outcome route without a form. Navigate by clicking an actual source UI link/button and then asserting expect_url. There is no navigate/goto action. Reload never navigates to another route. Do not invent an unsupported action.',
        'creation_forms':{route:items for route,items in forms.items() if any(form.get('fields') for form in items)},
        'original_case':case,'mechanical_failure':message,
        'output_contract':'Return {"setup":{"route":"known creation screen route","source_quote":"verbatim source creation requirement","steps":[]}}. Add ONLY prerequisites for the supplied original case. Each case starts with fresh browser storage. Create its missing record through actual UI form controls using valid concrete values, submit, assert successful creation, navigate through the actual UI to the original case route, then expect_url for its actual HTML path or index.html#/React-route. Supply supported declarative actions only. Never write mock storage directly, invent source behavior, change outcome assertions or assume another case created the record. Use shared fixtures and actual selectors. Every expectation needs expected_behavior. The original case steps will run unchanged after setup.'},validate,cache_root,usage,max_attempts=2)
    updated=copy.deepcopy(plan)
    compiled=compile_journeys({'setup_library':[result['setup']],'journeys':[{**copy.deepcopy(case),'setup_id':'prerequisite'}]},source)['journeys'][0]
    updated['journeys']=[compiled if c['case_id']==identifier else c for c in updated['journeys']]
    return updated
