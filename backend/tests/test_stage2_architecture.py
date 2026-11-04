"""Stage 2: product brief, consolidated information architecture with a landing page, review states."""
import json

from app.services.information_architecture import apply_ia_plan, landing_journeys, validate_ia_plan
from app.services.product_brief import apply_brief_to_contract, build_product_brief, fallback_brief
from app.services.prompt_builder import build_agent_prompts


def _screen(route, title, audience='public', ids=None, **extra):
    return {'route': route, 'title': title, 'audience': audience, 'sections': [title + ' section'], 'fields': [],
            'controls': [], 'interactions': [], 'states': [], 'requirement_ids': ids or [], **extra}


def _contract():
    screens = [_screen('/', 'Submit request', ids=['R1'], fields=['Details'], controls=['Submit']),
               _screen('/request-list', 'Request list', ids=['R2'], controls=['Open']),
               _screen('/loading-state', 'Loading state', ids=['R3']),
               _screen('/error-state', 'Error state', ids=['R4']),
               _screen('/receipt', 'Request receipt', ids=['R5']),
               _screen('/admin', 'Request queue', 'staff', ids=['R6'])]
    parts = [{'id': f'R{i}', 'parts': [{'kind': 'UI', 'routes': [screen['route']], 'source_quote': 'q'}]}
             for i, screen in enumerate(screens, 1)]
    return {'screens': screens, 'requirements': [{'id': f'R{i}', 'routes': [s['route']]} for i, s in enumerate(screens, 1)],
            'semantic_interpretation': {'requirements': parts}, 'public_title': 'Request desk',
            'product_brief': {'product_name': 'Request desk', 'purpose': 'Residents submit service requests and track them.',
                              'primary_actions': [{'label': 'Submit a request', 'route': '/'}, {'label': 'Track requests', 'route': '/request-list'}]}}


def test_state_views_fold_into_their_screen_and_keep_traceability():
    proposal = {'merges': [
        {'route': '/loading-state', 'into': '/request-list', 'kind': 'STATE', 'state_name': 'Loading', 'reason': 'moment of the list'},
        {'route': '/error-state', 'into': '/request-list', 'kind': 'STATE', 'state_name': 'Error', 'reason': 'moment of the list'}],
        'keep_as_page': [{'route': '/receipt', 'reason': 'shows a reference number users print'}], 'root_is_landing': False}
    result = apply_ia_plan(_contract(), proposal)
    routes = [screen['route'] for screen in result['screens']]
    assert '/loading-state' not in routes and '/error-state' not in routes and '/receipt' in routes
    target = next(screen for screen in result['screens'] if screen['route'] == '/request-list')
    assert {'Loading', 'Error'} <= set(target['states'])
    assert {'R2', 'R3', 'R4'} <= set(target['requirement_ids'])
    assert [view['from_route'] for view in target['state_views']] == ['/loading-state', '/error-state']
    parts = {row['id']: row['parts'][0]['routes'] for row in result['semantic_interpretation']['requirements']}
    assert parts['R3'] == ['/request-list'] and parts['R4'] == ['/request-list']
    assert len(result['information_architecture']['merges']) == 2


def test_root_task_moves_and_a_purpose_led_landing_page_is_created():
    result = apply_ia_plan(_contract(), {'merges': [], 'keep_as_page': [], 'root_is_landing': False})
    landing, routes = result['screens'][0], [screen['route'] for screen in result['screens']]
    assert landing['route'] == '/' and landing['origin'] == 'LANDING' and landing['title'] == 'Request desk'
    assert '/submit-request' in routes
    assert result['information_architecture']['landing']['moved_root_task_to'] == '/submit-request'
    parts = {row['id']: row['parts'][0]['routes'] for row in result['semantic_interpretation']['requirements']}
    assert parts['R1'] == ['/submit-request']
    assert [action['route'] for action in landing['landing_actions']] == ['/submit-request', '/request-list']
    edges = landing_journeys(result)
    assert {edge['target_route'] for edge in edges} == {'/submit-request', '/request-list'}
    assert all(edge['action_label'] in landing['controls'] for edge in edges)


def test_existing_landing_root_is_kept():
    result = apply_ia_plan(_contract(), {'merges': [], 'keep_as_page': [], 'root_is_landing': True})
    assert result['screens'][0]['title'] == 'Submit request' and not result['information_architecture']['landing']['created']


def test_invalid_or_unavailable_proposals_merge_nothing_but_still_add_landing():
    for proposal in ({'merges': [{'route': '/admin', 'into': '/request-list', 'kind': 'STATE', 'state_name': 'x'}]},
                     {'merges': [{'route': '/loading-state', 'into': '/error-state', 'kind': 'STATE', 'state_name': 'L'},
                                 {'route': '/error-state', 'into': '/request-list', 'kind': 'STATE', 'state_name': 'E'}]},
                     None):
        result = apply_ia_plan(_contract(), proposal)
        assert len(result['screens']) == 7 and result['screens'][0]['origin'] == 'LANDING'


def test_validation_rejects_unsafe_merges():
    screens = _contract()['screens']
    for bad in ({'merges': [{'route': '/', 'into': '/request-list', 'kind': 'DUPLICATE_TASK'}]},
                {'merges': [{'route': '/x', 'into': '/', 'kind': 'STATE', 'state_name': 'a'}]},
                {'merges': [{'route': '/loading-state', 'into': '/request-list', 'kind': 'STATE'}]}):
        try:
            validate_ia_plan(bad, screens)
        except ValueError:
            continue
        raise AssertionError('accepted ' + json.dumps(bad))


def test_product_brief_requires_source_quotes_and_falls_back(monkeypatch, tmp_path):
    contract = {'source_text': 'Residents submit service requests online and track their progress.', 'public_title': 'Desk',
                'screens': [_screen('/', 'Submit request')], 'plan_review': {'roles': [{'name': 'Resident'}]}}

    def invented(config, stage, payload, validate, *args, **kwargs):
        result = {'purpose': 'The best-rated request platform used by 2 million people.', 'source_quotes': ['2 million people']}
        validate(result)
        return result
    monkeypatch.setattr('app.services.production_pipeline.checked_request', invented)
    brief = build_product_brief(contract, object(), tmp_path, {})
    assert brief['method'] == 'FALLBACK' and 'million' not in brief['purpose'] and brief['fallback_reason']

    def grounded(config, stage, payload, validate, *args, **kwargs):
        result = {'purpose': 'Residents submit service requests online and track progress.',
                  'source_quotes': ['Residents submit service requests online'],
                  'primary_actions': [{'label': 'Submit a request', 'route': '/'}]}
        validate(result)
        return result
    monkeypatch.setattr('app.services.production_pipeline.checked_request', grounded)
    brief = build_product_brief(contract, object(), tmp_path, {})
    assert brief['method'] == 'MODEL' and brief['primary_actions'][0]['route'] == '/'
    updated = apply_brief_to_contract(dict(contract), brief)
    assert updated['roles'] == [{'name': 'Resident'}] and updated['scope'] == brief['purpose']


def test_brief_and_review_states_reach_screen_prompts():
    contract = apply_ia_plan(_contract(), {'merges': [
        {'route': '/loading-state', 'into': '/request-list', 'kind': 'STATE', 'state_name': 'Loading', 'reason': 'x'}],
        'root_is_landing': False})
    contract = apply_brief_to_contract(contract, contract['product_brief'])
    prompts = build_agent_prompts(contract, 'STANDARD', 'HTML')
    route = prompts['route_prompts']['/request-list']
    assert 'PRODUCT PURPOSE (from the SRS): Residents submit service requests' in route['generation_prompt']
    assert {'name': 'Loading', 'key': 'loading'} in route['task_brief']['review_states']
    assert 'PRODUCT PURPOSE' in prompts['global_brief']['master_prompt']
    assert prompts['route_prompts']['/']['task_brief']['page_archetype']['id'] == 'landing'
    assert prompts['global_brief']['product_inventory']['scope'] == contract['product_brief']['purpose']


def test_fallback_brief_uses_descriptive_source_text_not_requirements():
    brief = fallback_brief({'source_text': 'The resident shall log in. Request desk helps residents report street issues to the city team.',
                            'screens': [_screen('/', 'Report issue')], 'public_title': 'Request desk'})
    assert brief['purpose'].startswith('Request desk helps residents') and brief['primary_actions'][0]['route'] == '/'


def test_preview_manifest_lists_reviewable_states():
    from app.main import _with_review_states
    state = {'execution_plan': {'screen_contract': {'screens': [{'route': '/list', 'states': ['No results', 'Error']}]}}}
    pages = _with_review_states(state, [{'route': '/list', 'preview_path': 'list.html'}, {'route': '/', 'preview_path': 'index.html'}])
    assert pages[0]['states'] == [{'name': 'No results', 'key': 'no-results'}, {'name': 'Error', 'key': 'error'}]
    assert pages[1]['states'] == []
