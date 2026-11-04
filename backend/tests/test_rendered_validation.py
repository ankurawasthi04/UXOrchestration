from app.services.compatibility import compatibility_report, RULES, TOKENS
from app.services.render_findings import measured_findings
from app.services.render_validation import source_fingerprint, CHECKER_REVISION, RENDER_SCHEMA_VERSION, supports_render_schema
from test_compatibility import state


def evidence():
    return {'schema_version': RENDER_SCHEMA_VERSION, 'checker_revision': CHECKER_REVISION, 'executed': True, 'status': 'COMPLETED', 'expected_page_viewports': 1,
            'theme_primary': '#162F6A', 'results': [{
                'page': '/', 'viewport': 'desktop',
                'snapshot': {'overflow': True, 'documentWidth': 1600, 'viewport': 1440,
                             'images': [{'selector': '#logo', 'loaded': False}],
                             'headings': [{'tag': 'H1', 'size': 28, 'selector': '#title'}],
                             'paragraphs': [], 'colors': [], 'footerColor': 'rgb(255,255,255)'},
                'axe': [{'kind': 'violations', 'id': 'color-contrast', 'tags': ['wcag143'],
                         'help': 'Text contrast', 'count': 1, 'nodes': [{'selector': '#label'}]}],
                'interactions': [], 'focus_samples': []}], 'errors': []}


def test_rendered_failures_preserve_measurement_and_map_source_clause():
    findings = measured_findings(evidence(), RULES, TOKENS, 'DBIM')
    heading = next(f for f in findings if f['base_title'] == 'Desktop typography sizes')
    assert heading['status'] == 'NON_COMPLIANT'
    assert heading['elements'][0]['size'] == 28
    assert heading['elements'][0]['expected_px'] == 36
    assert any(f['clause'] == '5.2.14' and f['status'] == 'NON_COMPLIANT' for f in findings)
    assert any(f['base_title'] == 'Horizontal reflow' and f['status'] == 'NON_COMPLIANT' for f in findings)

def test_stress_probe_candidates_require_review_and_do_not_certify_clauses():
    data=evidence();data['results'][0]['layout_probes']=[{'name':'Text spacing','clipped':[{'selector':'#label'}],'baseline_clipped_count':0,'text_preserved':True},
        {'name':'Stylesheet disabled','text_preserved':True,'visible_controls_preserved':True}]
    findings=measured_findings(data,RULES,TOKENS,'DBIM')
    assert next(f for f in findings if f['base_title']=='Text spacing layout probe')['status']=='MANUAL_REVIEW'
    assert next(f for f in findings if f['base_title']=='Stylesheet disabled layout probe')['status']=='PASSED'

def test_large_browser_matrix_is_batched_without_losing_pages(monkeypatch):
    from app.services import render_validation as module
    calls=[]
    class Response:
        def __init__(self,pages):self.pages=pages
        def raise_for_status(self):pass
        def json(self):return {'executed':True,'results':[{'page':p['route']} for p in self.pages],'errors':[],'expected_page_viewports':len(self.pages)*5}
    def post(url,json,**kwargs):
        calls.append(json['pages']);return Response(json['pages'])
    monkeypatch.setattr(module.httpx,'post',post)
    data={'generated_files':{},'build_result':{'pages':[{'route':'/'+str(i),'preview_path':str(i)+'.html'} for i in range(19)]}}
    result=module.inspect_preview(data,'owned-pilot')
    assert [len(c) for c in calls]==[8,8,3]
    assert len(result['results'])==19 and result['expected_page_viewports']==95 and result['status']=='COMPLETED'


def test_stale_results_are_not_used_to_judge_new_output():
    data = state('<html lang="en"><main></main></html>')
    data['rendered_validation'] = {**evidence(), 'source_fingerprint': 'old-output'}
    report = compatibility_report(data, 'HTML', 'DBIM')
    assert report['rendered_validation']['status'] == 'STALE'
    assert not report['runtime_validation_executed']
    assert not report['measurement_issue_count']


def test_fresh_results_surface_issues_without_certifying_whole_clauses():
    data = state('<html lang="en"><main></main></html>')
    data['rendered_validation'] = {**evidence(), 'source_fingerprint': source_fingerprint(data['generated_files'])}
    report = compatibility_report(data, 'HTML', 'DBIM')
    assert report['runtime_validation_executed']
    assert report['measurement_issue_count'] >= 3
    assert report['issue_groups']
    assert all(c['status'] != 'PASSED' for c in report['clauses'])
    assert not report['complete_compliance_verified']


def test_standard_flow_does_not_receive_dbim_measurements():
    findings = measured_findings(evidence(), RULES, TOKENS, 'STANDARD')
    assert all(f['standard'] == 'GIGW' for f in findings)


def test_generation_graph_retains_browser_evidence_through_review_and_packaging():
    from langgraph.graph import StateGraph, START, END
    from app.services.workflow import GenerationState
    data = state('<html lang="en"><main></main></html>')
    measured = {**evidence(), 'source_fingerprint': source_fingerprint(data['generated_files'])}
    graph = StateGraph(GenerationState)
    graph.add_node('validate', lambda current: {'rendered_validation': measured})
    graph.add_node('review', lambda current: {'playwright_result': {'executed': current.get('rendered_validation', {}).get('executed', False)}})
    graph.add_node('package', lambda current: {'approval_status': 'READY_FOR_REVIEW'})
    graph.add_edge(START, 'validate')
    graph.add_edge('validate', 'review')
    graph.add_edge('review', 'package')
    graph.add_edge('package', END)
    result = graph.compile().invoke(data)
    assert result['rendered_validation'] == measured
    assert result['playwright_result']['executed']
    assert compatibility_report(result, 'HTML', 'DBIM')['runtime_validation_executed']


def test_checker_revision_drift_is_accepted_when_the_evidence_schema_is_compatible():
    data = state('<html lang="en"><main></main></html>')
    data['rendered_validation'] = {**evidence(), 'source_fingerprint': source_fingerprint(data['generated_files']), 'checker_revision': 'old-checker'}
    report = compatibility_report(data, 'HTML', 'DBIM')
    assert report['runtime_validation_executed']
    assert report['rendered_validation']['status'] == 'COMPLETED'


def test_unsupported_render_schema_is_stale_even_when_source_matches():
    data = state('<html lang="en"><main></main></html>')
    data['rendered_validation'] = {**evidence(), 'source_fingerprint': source_fingerprint(data['generated_files']), 'schema_version': 99}
    report = compatibility_report(data, 'HTML', 'DBIM')
    assert not report['runtime_validation_executed']
    assert report['rendered_validation']['status'] == 'STALE'
    assert 'schema' in report['rendered_validation']['error'].lower()


def test_supported_render_schema_is_explicit_and_versioned():
    assert RENDER_SCHEMA_VERSION==1
    assert supports_render_schema(evidence())
    assert not supports_render_schema({**evidence(),'schema_version':2})
