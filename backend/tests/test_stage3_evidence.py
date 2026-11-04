"""Stage 3: measured-evidence repair, bounded screenshot review, reuse and rollback."""
import hashlib
import json
from types import SimpleNamespace

from app.services import evidence_findings, visual_review
from app.services.repair_passes import mark_rolled_back, run_repair_pass


def _row(page, viewport, **extra):
    return {'page': page, 'viewport': viewport, 'snapshot': extra.pop('snapshot', {'overflow': False}), **extra}


def _axe(rule, selector, impact='serious'):
    return {'kind': 'violations', 'id': rule, 'impact': impact, 'help': rule + ' help', 'tags': [],
            'nodes': [{'selector': selector, 'message': 'Fix any of the following: something'}]}


def test_axe_overflow_and_focus_become_route_findings():
    rendered = {'results': [
        _row('/a', 'desktop', axe=[_axe('label', 'main form input#q', 'critical')],
             focus_samples=[{'tag': 'A', 'label': 'Home', 'outline': 'none 0px', 'shadow': 'none'},
                            {'tag': 'BUTTON', 'label': 'Go', 'outline': 'none 0px', 'shadow': 'none'}]),
        _row('/a', 'mobile', snapshot={'overflow': True, 'documentWidth': 520, 'viewport': 390}),
        _row('/b', 'desktop', axe=[_axe('image-alt', 'main img', 'minor')]),
    ]}
    evidence = evidence_findings.collect(rendered)
    findings = evidence['routes']['/a']
    rules = [item['evidence']['rule'] for item in findings]
    assert rules[0] == 'label' and findings[0]['priority'] == 'HIGH'
    assert {'horizontal-overflow', 'focus-visible'} <= set(rules)
    assert 'main form input#q' in findings[0]['problem']
    assert '/b' not in evidence['routes']  # minor impact is not auto-repaired
    assert evidence_findings.count(evidence) == 3


def test_violation_on_every_page_or_in_shell_is_routed_to_shared_shell():
    rendered = {'results': [_row(route, 'desktop', axe=[_axe('link-name', 'header .brand-row a'), _axe('color-contrast', 'main p')])
                            for route in ('/', '/x')]}
    evidence = evidence_findings.collect(rendered)
    assert [item['evidence']['rule'] for item in evidence['shell']] == ['link-name', 'color-contrast']
    assert evidence['routes'] == {}


def test_dbim_never_auto_corrects_shell_or_colours():
    evidence = {'routes': {'/x': [{'priority': 'MEDIUM', 'area': 'a', 'problem': 'p', 'fix': 'f', 'evidence': {'rule': 'color-contrast'}},
                                  {'priority': 'HIGH', 'area': 'a', 'problem': 'p', 'fix': 'f', 'evidence': {'rule': 'label'}}]},
                'shell': [{'priority': 'MEDIUM', 'area': 'a', 'problem': 'p', 'fix': 'f', 'evidence': {'rule': 'link-name'}}]}
    flags, held = evidence_findings.repair_flags(evidence, {'/x'}, 'DBIM')
    assert '_visual_shell_repairs' not in flags
    assert [item['evidence']['rule'] for item in flags['_visual_repairs'][0]['findings']] == ['label']
    assert {item['evidence']['rule'] for item in held} == {'color-contrast', 'link-name'}
    flags, held = evidence_findings.repair_flags(evidence, {'/x'}, 'STANDARD')
    assert flags['_visual_shell_repairs'] and not held


def test_remaining_measured_issues_replace_earlier_ones():
    from app.services.late_checks import record_issue
    state = {}
    first = {'routes': {'/a': [{'problem': 'old'}]}, 'shell': []}
    evidence_findings.record_remaining(state, first, record_issue)
    evidence_findings.record_remaining(state, {'routes': {'/b': [{'problem': 'new'}]}, 'shell': []}, record_issue)
    assert [item['routes'] for item in state['late_check_issues']] == [['/b']]
    assert len([w for w in state['poc_warnings'] if evidence_findings.PREFIX in w['message']]) == 1
    evidence_findings.record_remaining(state, {'routes': {}, 'shell': []}, record_issue)
    assert state['late_check_issues'] == []


def test_unchanged_route_reuses_previous_review_without_model_call(monkeypatch):
    shot = 'data:image/jpeg;base64,AAAA'
    rendered = {'results': [{'page': '/', 'viewport': 'desktop', 'visual_screenshot': shot}]}
    fingerprint = hashlib.sha256(json.dumps({'desktop': hashlib.sha256(shot.encode()).hexdigest()}, sort_keys=True).encode()).hexdigest()
    previous = {'routes': [{'route': '/', 'status': 'REVIEWED', 'artifact_fingerprint': fingerprint, 'score': 4, 'findings': []}]}
    import app.services.llm as llm
    monkeypatch.setattr(llm, '_provider_request', lambda *a, **k: (_ for _ in ()).throw(AssertionError('model called')))
    monkeypatch.setattr('app.services.prompt_builder.build_agent_prompts', lambda *a, **k: {})
    report = visual_review.review_visual_output(rendered, {'mode': 'STANDARD', 'agent_prompts': {'route_prompts': {}}},
                                                SimpleNamespace(provider='openai', model='m'), {}, previous=previous)
    assert report['routes'][0]['reused'] is True and report['routes'][0]['score'] == 4


def test_regression_detection():
    before = {'status': 'COMPLETED', 'routes': [{'route': '/', 'score': 4, 'status': 'REVIEWED', 'findings': []}]}
    worse = {'status': 'COMPLETED', 'routes': [{'route': '/', 'score': 3, 'status': 'REVIEWED', 'findings': []}]}
    more = {'status': 'COMPLETED', 'routes': [{'route': '/', 'score': 4, 'status': 'REVIEWED',
                                              'findings': [{'priority': 'LOW', 'area': 'x', 'problem': 'y', 'fix': 'z'}]}]}
    assert visual_review.review_regressed(before, worse)
    assert visual_review.review_regressed(before, more)
    assert not visual_review.review_regressed(before, before)
    assert not visual_review.review_regressed(before, {'status': 'PARTIAL', 'routes': []})


def test_rolled_back_pass_reopens_its_findings(monkeypatch):
    monkeypatch.setattr('app.services.run_control.ledger_counts', lambda: {})
    flags = {'_visual_repairs': [{'route': '/a', 'findings': [{'problem': 'p'}]}]}
    state = {'execution_plan': {}, 'generated_files': {'a.html': 'old'}}
    assert run_repair_pass(state, 'visual', flags, lambda plan: ({'a.html': 'new'}, {}))
    assert state['unresolved_repairs'] == []
    mark_rolled_back(state, 'worse', flags)
    assert state['repair_passes'][-1]['status'] == 'ROLLED_BACK'
    assert state['unresolved_repairs'][0]['route'] == '/a' and state['unresolved_repairs'][0]['findings'] == [{'problem': 'p'}]
