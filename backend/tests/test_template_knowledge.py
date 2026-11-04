import json
from app.services.template_knowledge import REPOSITORY, select_template_references
from app.services.contract_generation import (add_ministry_home_review_criterion,
    add_standard_home_review_criterion, enforce_standard_home_feature,
    standard_home_feature_is_appropriate)
from app.services import production_pipeline


def test_standard_mode_gets_generic_advisory_templates_without_government_rules():
    result=select_template_references('Scholarship information portal',[
        {'title':'Home','route':'/'},{'title':'Application','route':'/application'}],'STANDARD')
    assert result['repository_version']=='standard-ui-2'
    assert result['authority'].startswith('Non-normative')
    assert [item['reference_family'] for item in result['page_assignments']]==['standard-homepage','standard-interior']
    serialized=json.dumps(result).lower()
    assert 'no dbim-specific ribbon, palette or control requirements' in serialized
    assert 'gigw' not in serialized


def test_standard_home_feature_wraps_only_source_content_and_optional_supplied_art():
    plan={'assets':[{'category':'banner','path':'assets/portal-banner.jpg','name':'Portal banner'}]}
    result=enforce_standard_home_feature('<h1>Find a service</h1><p>Source backed summary.</p><a href="/services">Browse</a><section><h2>More</h2></section>',plan)
    assert 'class="standard-home-hero" data-ui-role="hero"' in result
    assert '<h1>Find a service</h1><p>Source backed summary.</p><a href="/services">Browse</a>' in result
    assert 'data-asset-role="banner"' in result and 'assets/portal-banner.jpg' in result


def test_standard_home_feature_is_not_forced_on_staff_or_authentication_root_tasks():
    assert standard_home_feature_is_appropriate({'route':'/','title':'Movie discovery','sections':['Search movies']})
    assert not standard_home_feature_is_appropriate({'route':'/','title':'Staff login','fields':['Email','Password']})
    assert not standard_home_feature_is_appropriate({'route':'/','title':'Operations dashboard','audience':'staff'})


def test_standard_home_composition_is_added_to_implementation_and_review_tasks():
    graph={'tasks':[{'route':'/','capability':kind,'task_contract':{'criteria':[]}}
                    for kind in ('screen-implementation','artifact-review')]}
    plan={'template_references':{'page_assignments':[{'route':'/','reference_family':'standard-homepage'}]}}
    add_standard_home_review_criterion(graph,{'route':'/'},plan)
    add_standard_home_review_criterion(graph,{'route':'/'},plan)
    assert all(len(task['task_contract']['criteria'])==1 for task in graph['tasks'])
    assert all(task['task_contract']['criteria'][0]['id']=='template:standard-homepage:visual-composition'
               for task in graph['tasks'])


def test_domain_selection_and_page_roles_preserve_standards_boundary():
    result = select_template_references('Scholarship scheme eligibility and subsidy discovery', [
        {'title': 'Home', 'route': '/'}, {'title': 'Privacy Policy', 'route': '/privacy-policy'},
        {'title': 'Application', 'route': '/application'}, {'title': 'Case Workbench', 'route': '/cases'},
    ], 'DBIM')
    assert result['primary_family'] == 'scheme-discovery'
    assert len(result['selected_templates']) <= 3
    assert result['page_assignments'][1]['reference_family'] == 'policy'
    assert result['page_assignments'][2]['reference_family'] == 'service-home'
    assert result['page_assignments'][3]['status'] == 'requires-SRS-specific-layout'
    assert 'not mandatory' in result['authority']
    assert any('tokens' in x for x in result['constraints'])
    assert all(t['source_urls'] for t in result['selected_templates'])
    assert '.png' not in json.dumps(result)
    assert 'observation' not in json.dumps(result)


def test_unknown_srs_falls_back_without_false_keyword_matches():
    result = select_template_references('An unrelated trackingness experiment', [{'title':'Home','route':'/'}], 'DBIM')
    assert result['primary_family'] == 'ministry-home'
    assert result['selected_templates'][0]['matched_terms'] == []


def test_news_and_recruitment_get_specific_layout_families():
    assert select_template_references('Press releases with news publication filters', [], 'DBIM')['primary_family'] == 'news-list'
    assert select_template_references('Recruitment vacancies and careers', [], 'DBIM')['primary_family'] == 'recruitment'


def test_identified_ministry_home_keeps_homepage_composition_when_srs_is_news_heavy():
    result = select_template_references(
        'Press releases, announcements, publications and media updates',
        [{'title':'Homepage','route':'/'},{'title':'Press Releases','route':'/press'}],
        'DBIM', {'ministry':'Ministry of Defence','department':'Department of States','organisation_type':'central'})
    assert result['primary_family'] == 'ministry-home'
    assert next(x for x in result['page_assignments'] if x['route']=='/')['reference_family'] == 'ministry-home'
    assert next(x for x in result['page_assignments'] if x['route']=='/press')['reference_family'] == 'news-list'
    home = next(x for x in result['page_templates'] if x['id']=='ministry-home')
    assert home['render_contract']['visual_composition']['identity_row']
    assert home['render_contract']['visual_acceptance']


def test_ministry_home_visual_template_is_an_independent_review_criterion():
    graph={'tasks':[{'route':'/','capability':kind,'task_contract':{'criteria':[]}}
                    for kind in ('screen-implementation','artifact-review')]}
    plan={'template_references':{'page_assignments':[{'route':'/','reference_family':'ministry-home'}]}}
    screen={'route':'/'}
    add_ministry_home_review_criterion(graph,screen,plan)
    add_ministry_home_review_criterion(graph,screen,plan)
    assert all(len(task['task_contract']['criteria'])==1 for task in graph['tasks'])
    assert all(task['task_contract']['criteria'][0]['id']=='template:ministry-home:visual-composition'
               for task in graph['tasks'])


def test_ux_design_agent_receives_selected_visual_composition(monkeypatch, tmp_path):
    received={}
    response={'layout':'Split featured intro followed by sections','composition':'Featured intro then distinct content bands','visual_hierarchy':'Page title and primary task lead','component_treatment':'Editorial sections mixed with relevant task links','image_plan':'Use an approved banner if available','mobile_reflow':'Stack the introduction and content sections','sections':[],'interaction_design':[],
              'responsive':[],'accessibility':[],'asset_roles':[]}
    def checked(_configuration,_stage,payload,validate,*_args,**_kwargs):
        received.update(payload);validate(response);return response
    monkeypatch.setattr(production_pipeline,'checked_request',checked)
    composition={'identity_row':'Identity left, search right'}
    refs={'page_assignments':[{'route':'/','reference_family':'ministry-home'}],
          'page_templates':[{'id':'ministry-home','render_contract':{'visual_composition':composition,
                          'visual_acceptance':['Distinct shell bands']}}]}
    production_pipeline.design_screen({'route':'/','title':'Homepage'},
        {'mode':'DBIM','template_references':refs},None,tmp_path,{} )
    assert received['template_guidance']['visual_composition']==composition
    assert received['template_guidance']['visual_acceptance']==['Distinct shell bands']


def test_repository_has_resolved_evidence_and_no_normative_site_claims():
    data = json.loads(REPOSITORY.read_text(encoding='utf-8'))
    sites = {s['id'] for s in data['sites']}
    pages = {p['id'] for p in data['pages']}
    patterns = {p['id'] for p in data['patterns']}
    assert len(sites) >= 9
    assert all(p['site_id'] in sites for p in data['pages'])
    for collection in ('patterns', 'templates'):
        for record in data[collection]:
            assert not record['normative']
            assert set(record['evidence_page_ids']) <= pages
            assert record['evidence_page_ids']
    assert all(set(t['desktop_sections']) <= patterns for t in data['templates'])
    assert all(s['compliance_status'] == 'not-audited' for s in data['sites'])


def test_excluded_features_and_identity_do_not_drive_selection():
    result = select_template_references('Department: Scholarship Scheme Office\nNo scholarship schemes. Eligibility is not required.\nPublic information website.', [], 'DBIM')
    assert result['primary_family'] == 'ministry-home'
    assert result['confidence'] == 'medium'


def test_page_contracts_cover_non_homepage_templates():
    result = select_template_references('Government information website', [
        {'title':'Home','route':'/'}, {'title':'Tender Notices','route':'/tenders'},
        {'title':'Scheme Details','route':'/scheme'}, {'title':'Downloads','route':'/downloads'},
        {'title':'Sitemap','route':'/sitemap'}, {'title':'Privacy Policy','route':'/privacy'},
    ], 'DBIM')
    assert [p['reference_family'] for p in result['page_assignments']] == ['ministry-home','tender-list','scheme-detail','document-library','sitemap','policy']
    contracts = {t['id']: t for t in result['page_templates']}
    assert len(contracts) == 6
    assert all(t['binding_contract'] and t['quality_gates'] and t['source_urls'] for t in contracts.values())


def test_missing_scope_and_tied_selection_require_review():
    result = select_template_references('', [], 'DBIM')
    assert result['confidence'] == 'low'
    assert result['review_required']
    data = json.loads(REPOSITORY.read_text(encoding='utf-8'))
    assert all(t['binding_contract'] and t['evidence_scope'] for t in data['templates'])


def test_srs_module_headings_are_valid_feature_evidence():
    assert select_template_references('## Procurement and tender notices\nUsers browse records.', [], 'DBIM')['primary_family'] == 'tender-list'


def test_dbim_shared_shell_contains_curated_header_contract():
    result = select_template_references('Ministry information website', [{'title':'Home','route':'/'}], 'DBIM')
    shell = result['shared_shell']
    assert shell['variant'] == 'layered-information'
    assert {p['id'] for p in shell['patterns']} >= {'utility-ribbon','language-options','identity','navigation'}
    assert 'not a fake selector' in shell['language_strategy']
    assert 'controls' not in shell  # Raw sampled browser controls must not enter generation context.
    assert select_template_references('Ministry website', [], 'STANDARD')['page_templates']
