"""Stage 1 regressions: accepted output, feedback edits and repair state are never silently lost."""
import json
import types

import pytest

from app.services import contract_generation as g
from app.services import simple_poc


GOOD = '<label data-srs-field="Value">Value<input></label><button data-srs-field="Save">Save</button>'


def _plan(tmp_path, monkeypatch, count=2, fingerprint='c'):
    from app.settings import settings
    monkeypatch.setattr(settings, 'workspace_root', str(tmp_path))
    screens = [{'title': 'Task ' + str(i), 'route': '/' if i == 0 else '/task-' + str(i),
                'path': 'index.html' if i == 0 else 'task-' + str(i) + '.html', 'audience': 'public',
                'fields': ['Value'], 'controls': ['Save'], 'sections': [], 'interactions': ['Save value'],
                'requirement_ids': []} for i in range(count)]
    contract = {'pipeline': 'SIMPLE_POC', 'acceptance_policy': 'POC', 'source_fingerprint': fingerprint * 64,
                'source_text': 'Tasks', 'screens': screens, 'requirements': []}
    graph = simple_poc.task_graph({'mode': 'STANDARD', 'fingerprint': 'x', 'screens': screens})
    return {'screen_contract': contract, 'mode': 'STANDARD', 'ui_technology': 'HTML', 'project_name': 'Tasks',
            'page_manifest': screens, 'task_graph': graph}


def _provider(state, calls=None):
    def provider(configuration, messages, *args, **kwargs):
        content = messages[1]['content']
        context = json.loads(content) if isinstance(content, str) and content.startswith('{') else {}
        if 'task_contract' in context:
            return json.dumps({'checks': [{'criterion_id': item['id'], 'status': 'SUPPORTED', 'reason': 'ok'}
                                          for item in context['task_contract']['criteria']]}), {}
        if 'screen' not in context and 'recovery_chunk' not in str(content):
            return json.dumps({'collections': {'records': []}, 'roles': []}), {}
        if calls is not None and 'screen' in context:
            calls.append(context['screen']['route'])
        mode = state.get('mode')
        if mode == 'timeout':
            raise RuntimeError('The LLM provider did not finish responding within 180 seconds.')
        if mode == 'overloaded':
            raise RuntimeError('LLM provider returned HTTP 529: overloaded')
        if mode == 'invalid':
            return json.dumps({'html': '<main>' + GOOD + '</main>', 'css': '', 'javascript': ''}), {}
        return json.dumps({'html': '<p>' + state.get('text', 'ACCEPTED-ORIGINAL') + '</p>' + GOOD, 'css': '',
                           'javascript': 'const d=window.PortalMock.read();'}), {}
    return provider


def _install(monkeypatch, provider):
    monkeypatch.setattr(g, '_provider_request', provider)
    monkeypatch.setattr('app.services.production_pipeline._provider_request', provider)


@pytest.mark.parametrize('failure', ['timeout', 'overloaded', 'invalid'])
@pytest.mark.parametrize('repair_key', ['_visual_repairs', '_functional_repairs'])
def test_failed_repair_keeps_previously_accepted_screen(monkeypatch, tmp_path, failure, repair_key):
    plan = _plan(tmp_path, monkeypatch)
    state = {}
    _install(monkeypatch, _provider(state))
    files, _ = g.generate_contract_ui('Tasks', 'STANDARD', plan, None)
    assert 'ACCEPTED-ORIGINAL' in files['task-1.html']
    state['mode'] = failure
    plan[repair_key] = [{'route': '/task-1', 'findings': [{'priority': 'LOW', 'area': 'spacing', 'problem': 'tight', 'fix': 'add space'}]}]
    repaired, _ = g.generate_contract_ui('Tasks', 'STANDARD', plan, None)
    assert 'ACCEPTED-ORIGINAL' in repaired['task-1.html']
    assert 'temporarily unavailable' not in repaired['task-1.html']
    outcomes = json.loads(repaired['repair-outcomes.json'])['routes']
    assert outcomes['/task-1']['status'] == 'KEPT_PREVIOUS'
    warnings = json.loads(repaired['poc-acceptance.json'])['warnings']
    assert any(item.get('unresolved_repair') and item.get('route') == '/task-1' for item in warnings)


def test_successful_repair_is_applied_and_reported(monkeypatch, tmp_path):
    plan = _plan(tmp_path, monkeypatch, fingerprint='f')
    state = {}
    _install(monkeypatch, _provider(state))
    g.generate_contract_ui('Tasks', 'STANDARD', plan, None)
    state['text'] = 'REPAIRED-COPY'
    plan['_visual_repairs'] = [{'route': '/task-1', 'findings': [{'priority': 'LOW', 'area': 'a', 'problem': 'p', 'fix': 'f'}]}]
    repaired, _ = g.generate_contract_ui('Tasks', 'STANDARD', plan, None)
    assert 'REPAIRED-COPY' in repaired['task-1.html']
    assert json.loads(repaired['repair-outcomes.json'])['routes']['/task-1']['status'] == 'APPLIED'


# ---------------------------------------------------------------- feedback baseline (F3)

def _feedback_setup(monkeypatch, tmp_path, edit_response):
    from app.services import refinement
    import app.services.visual_review as vr
    page = lambda body: '<!doctype html><html><head></head><body><header>Shell</header><main id="main">' + body + '</main></body></html>'
    parent = {'index.html': page('<h1>Home</h1><p>Original intro</p>'), 'task.html': page('<h1>Task</h1><p>Original task</p>'),
              'styles.css': ':root{--primary:#123456}', 'pages.json': json.dumps({'technology': 'HTML', 'pages': [
                  {'title': 'Home', 'route': '/', 'path': 'index.html'}, {'title': 'Task', 'route': '/task', 'path': 'task.html'}]})}
    edited = dict(parent)
    edited['index.html'] = page('<h1>Welcome to Harbor Notes</h1><p>Original intro</p>')
    edited['task.html'] = page('<h1>Task</h1><p>Original task with requested deadline field</p>')
    reviews = iter([
        {'status': 'COMPLETED', 'routes': [{'route': '/', 'status': 'REVIEWED', 'score': 3, 'artifact_fingerprint': 'a',
                                            'findings': [{'priority': 'MEDIUM', 'area': 'spacing', 'problem': 'tight', 'fix': 'more space'}]}]},
        {'status': 'COMPLETED', 'routes': [{'route': '/', 'status': 'REVIEWED', 'score': 4, 'artifact_fingerprint': 'b', 'findings': []}]}])
    monkeypatch.setattr(vr, 'review_visual_output', lambda *a, **k: next(reviews))
    monkeypatch.setattr('app.services.preview.build_preview', lambda *a, **k: {'pages': [], 'passed': True, 'findings': []})
    monkeypatch.setattr('app.services.render_validation.inspect_preview', lambda *a, **k: {})
    monkeypatch.setattr('app.services.render_validation.ensure_no_runtime_errors', lambda *a, **k: None)
    monkeypatch.setattr('app.services.ui_composition.apply_ui_composition', lambda f, *a, **k: f)
    monkeypatch.setattr('app.services.form_contract.apply_form_contract', lambda f, *a, **k: f)
    monkeypatch.setattr(refinement, '_provider_request', edit_response)
    cfg = types.SimpleNamespace(provider='openai', model='m', model_routes={})

    class Query:
        def filter_by(self, **kwargs): return self
        def first(self): return cfg
    db = types.SimpleNamespace(query=lambda *a: Query(), add=lambda *a: None, commit=lambda: None)
    run = types.SimpleNamespace(id='r', status=types.SimpleNamespace(value='WAITING_FOR_APPROVAL'),
                                ui_mode=types.SimpleNamespace(value='STANDARD'), ui_technology='HTML')
    original = {'execution_plan': {'screen_contract': {}, '_visual_repairs': [{'route': '/task'}]}, 'requirements': 'Notes',
                'assets': [], 'generated_files': parent, 'refinement': {'feedback': 'rename heading'}, 'owner_answers': {}}
    staged = tmp_path / 'staged'
    staged.mkdir()
    return refinement, db, run, original, edited, staged


def test_feedback_correction_edits_the_feedback_version_in_place(monkeypatch, tmp_path):
    def provider(configuration, messages, *args, **kwargs):
        regions = json.loads(messages[1]['content'])['selected_main_regions']
        assert 'Welcome to Harbor Notes' in regions['/']   # the baseline is the feedback version
        return json.dumps({'/': regions['/'].replace('<p>', '<p class="spaced">')}), {}
    refinement, db, run, original, edited, staged = _feedback_setup(monkeypatch, tmp_path, provider)
    files, _, _, report = refinement._review_and_improve_feedback_ui(db, run, original, edited, {}, staged, 'k', {}, {})
    assert 'Welcome to Harbor Notes' in files['index.html'] and 'class="spaced"' in files['index.html']
    assert files['task.html'] == edited['task.html']           # untouched routes keep the feedback edit
    assert report['repair_attempts'] == 1 and not report['unresolved_repairs']


def test_feedback_correction_that_removes_the_requested_change_is_rejected(monkeypatch, tmp_path):
    def provider(configuration, messages, *args, **kwargs):
        return json.dumps({'/': '<h1>Home</h1><p>Original intro</p>'}), {}
    refinement, db, run, original, edited, staged = _feedback_setup(monkeypatch, tmp_path, provider)
    files, _, _, report = refinement._review_and_improve_feedback_ui(db, run, original, edited, {}, staged, 'k', {}, {})
    assert files['index.html'] == edited['index.html']
    assert report['unresolved_repairs'][0]['status'] == 'KEPT_PREVIOUS'
    assert 'removed the requested feedback' in report['stop_reason']


def test_feedback_correction_provider_failure_keeps_feedback_version(monkeypatch, tmp_path):
    def provider(*args, **kwargs):
        raise RuntimeError('LLM provider returned HTTP 529: overloaded')
    refinement, db, run, original, edited, staged = _feedback_setup(monkeypatch, tmp_path, provider)
    files, _, _, report = refinement._review_and_improve_feedback_ui(db, run, original, edited, {}, staged, 'k', {}, {})
    assert files == edited
    assert report['unresolved_repairs'] and 'could not run' in report['stop_reason']


# ---------------------------------------------------------------- repair-pass lifecycle (F4)

def test_repair_pass_scopes_flags_to_one_pass_and_records_outcomes():
    from app.services.repair_passes import run_repair_pass, REPAIR_KEYS
    state = {'execution_plan': {'_functional_repairs': [{'route': '/stale'}], 'keep': 1}, 'generated_files': {'a': 'old'}}
    seen = {}

    def generate(plan):
        seen.update({key: plan.get(key) for key in REPAIR_KEYS})
        return {'a': 'new', 'repair-outcomes.json': json.dumps({'routes': {'/x': {'status': 'KEPT_PREVIOUS', 'reason': 'timeout'}}})}, {'total_tokens': 5}
    flags = {'_visual_repairs': [{'route': '/x', 'findings': [{'priority': 'LOW'}]}]}
    assert run_repair_pass(state, 'visual', flags, generate)
    assert seen['_functional_repairs'] is None                     # stale keys never reach a new pass
    assert not any(key in state['execution_plan'] for key in REPAIR_KEYS)
    assert state['generated_files'] == {'a': 'new'}
    assert state['unresolved_repairs'][0]['route'] == '/x' and state['unresolved_repairs'][0]['findings']
    assert state['repair_passes'][0]['kind'] == 'visual' and state['token_usage']['total_tokens'] == 5


def test_failed_repair_pass_keeps_files_and_stop_requests_propagate():
    from app.services.repair_passes import run_repair_pass
    from app.services.run_control import RunStopped
    state = {'execution_plan': {}, 'generated_files': {'a': 'accepted'}}

    def broken(plan):
        raise RuntimeError('LLM provider returned HTTP 400')
    assert not run_repair_pass(state, 'functional', {'_functional_repairs': [{'route': '/y'}]}, broken)
    assert state['generated_files'] == {'a': 'accepted'}
    assert state['repair_passes'][0]['status'] == 'FAILED' and state['unresolved_repairs'][0]['route'] == '/y'

    def stopped(plan):
        raise RunStopped('CANCELLED', 'Cancelled by user')
    with pytest.raises(RunStopped):
        run_repair_pass(state, 'visual', {'_visual_repairs': [{'route': '/y'}]}, stopped)
    assert '_visual_repairs' not in state['execution_plan']


def test_later_applied_pass_resolves_earlier_unresolved_entry():
    from app.services.repair_passes import run_repair_pass
    state = {'execution_plan': {}, 'generated_files': {}, 'unresolved_repairs': [{'kind': 'visual', 'route': '/x', 'status': 'KEPT_PREVIOUS'}]}
    run_repair_pass(state, 'visual', {'_visual_repairs': [{'route': '/x'}]}, lambda plan: ({}, {}))
    assert state['unresolved_repairs'] == []


def test_published_plans_never_carry_repair_keys():
    from app.services.repair_passes import strip_repair_state
    plan = {'_visual_repairs': [1], '_functional_repairs': [1], '_visual_shell_repairs': [1], '_locked_journeys': {}, '_deferred_routes': {'/z': 'x'}}
    assert strip_repair_state(plan) == {'_deferred_routes': {'/z': 'x'}}


# ---------------------------------------------------------------- late checks (F5)

def test_display_text_from_the_srs_is_allowed_but_requirement_wording_and_markers_are_reported():
    from app.services.late_checks import find_instruction_leaks
    message = 'Your application has been received and will be processed by the department within five working days.'
    requirement = 'The system shall display all pending applications with their status, owner and submission date in a table.'
    srs = 'The confirmation page shall display the following message:\n' + message + '\n' + requirement
    assert find_instruction_leaks({'index.html': '<p>' + message + '</p>'}, srs) == []
    leaks = find_instruction_leaks({'index.html': '<p>' + requirement + '</p><p>system prompt: x</p>'}, srs)
    assert {item['kind'] for item in leaks} == {'COPIED_REQUIREMENT', 'INTERNAL_MARKER'}


def test_routes_for_text_maps_leaks_to_pages():
    from app.services.late_checks import routes_for_text
    files = {'index.html': '<main>alpha</main>', 'b.html': '<main>beta</main>'}
    manifest = [{'route': '/', 'path': 'index.html'}, {'route': '/b', 'path': 'b.html'}]
    assert routes_for_text(files, 'beta', manifest, 'HTML') == ['/b']


def test_rendered_outcome_separates_checker_failures_from_page_errors():
    from app.services.late_checks import rendered_outcome
    base = {'schema_version': 1, 'executed': True, 'status': 'COMPLETED', 'errors': [], 'expected_page_viewports': 1}
    assert rendered_outcome({'executed': False, 'status': 'FAILED', 'results': []}) == 'INFRASTRUCTURE'
    assert rendered_outcome({**base, 'results': []}) == 'INFRASTRUCTURE'
    assert rendered_outcome({**base, 'results': [{'page': '/', 'console_errors': ['boom']}]}) == 'RUNTIME_ERRORS'
    assert rendered_outcome({**base, 'results': [{'page': '/', 'console_errors': []}]}) == 'COMPLETE'


def test_issues_are_visible_and_only_policy_issues_block_approval():
    from app.services.late_checks import record_issue, blocking_issues
    state = {}
    record_issue(state, 'INFRASTRUCTURE', 'browser-validation', 'timed out')
    record_issue(state, 'INFRASTRUCTURE', 'browser-validation', 'timed out')
    assert len(state['late_check_issues']) == 1 and state['poc_warnings']
    assert blocking_issues(state) == []
    record_issue(state, 'POLICY', 'instruction-leak', 'marker', ['/'])
    assert [item['check'] for item in blocking_issues(state)] == ['instruction-leak']


def test_overloaded_and_timeout_statuses_are_recoverable():
    from app.services.generation_recovery import recoverable
    for code in (408, 429, 503, 524, 529):
        assert recoverable(RuntimeError('LLM provider returned HTTP ' + str(code)))
    assert not recoverable(RuntimeError('LLM provider returned HTTP 401'))
