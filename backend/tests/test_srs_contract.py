import json
import pytest
from app.services import srs_contract as c
from app.services import contract_generation as g

SCREEN={'title':'Services','route':'/services','sections':['Service catalogue'],'fields':['Category'],'controls':['Filter'],'interactions':['Filter services'],'states':['Empty'],'requirement_ids':['FR-SVC-001']}
@pytest.fixture(autouse=True)
def isolated_contract_cache(monkeypatch,tmp_path):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))

PART={'screens':[SCREEN], 'requirements':[{'id':'FR-SVC-001','text':'Filter services','routes':['/services'],'kind':'UI','priority':'Must'}],'questions':[]}

def test_conditional_dom_controls_are_source_evidence_only_and_route_scoped():
    from app.services.srs_contract import coverage_report,dynamic_binding_markup
    script='const view=document.createElement("button");view.setAttribute("data-srs-field","View Details");row.appendChild(view);'
    assert 'View Details' in dynamic_binding_markup(script)
    assert 'Cancel Booking' in dynamic_binding_markup('row.innerHTML=`<button data-srs-field="Cancel Booking">Cancel</button>`;')
    assert not dynamic_binding_markup('const view="View Details";')
    contract={'screens':[{'route':'/','path':'index.html','title':'List','controls':['View Details']}],'requirements':[]}
    marker='a'*16
    files={'index.html':'<main>List</main>','app.js':'/*SCREEN_START:'+marker+'*/'+script+'/*SCREEN_END:'+marker+'*/','screen-bindings.json':json.dumps({'/':marker})}
    assert coverage_report(contract,files)['status']=='NEEDS_REVIEW'
    assert not coverage_report(contract,files)['automatically_verified_complete']
    files['app.js']='const view="View Details";'
    assert coverage_report(contract,files)['status']=='INCOMPLETE'


def test_react_home_coverage_uses_component_not_bootstrap():
    home = {'route':'/','path':'index.html','title':'Home','sections':['Hero Search']}
    files = {'index.html':'<div id="root"></div>',
             'src/main.jsx':'const pages = '+json.dumps([{'route':'/','content':'<main><section data-srs-field="Hero Search">Find services</section></main>'}])+';'}
    report = c.coverage_report({'screens':[home],'requirements':[]}, files)
    assert report['status'] == 'NEEDS_REVIEW'
    assert report['screens'][0]['missing_expected_labels'] == []


def test_screen_context_excludes_unrelated_templates_and_keeps_requirements():
    plan = {'page_manifest': [], 'template_references': {
        'page_assignments': [{'route': '/services', 'reference_family': 'catalogue'}],
        'page_templates': [{'id': 'catalogue'}, {'id': 'contact'}]}}
    context = g.screen_generation_context(SCREEN, plan, PART, {'collections': {}})
    assert context['template_guidance']['patterns'] == [{'id': 'catalogue'}]
    assert context['requirements'] == PART['requirements']
    assert {item['name'] for item in context['required_elements']} == {'Service catalogue', 'Category', 'Filter'}
    unmatched = g.screen_generation_context({**SCREEN, 'route': '/other'}, plan, PART, {})
    assert unmatched['template_guidance']['patterns'] == []


def test_shared_shell_requirements_are_separate_from_body_generation():
    shell_requirement = {'id':'FR-NAV-001','text':'Government header','routes':['/services']}
    context = g.screen_generation_context(SCREEN, {'page_manifest':[]},
                                          {**PART,'requirements':PART['requirements']+[shell_requirement]}, {})
    assert context['requirements'] == PART['requirements']
    assert context['existing_shell_requirements'] == [shell_requirement]
    assert 'Never create another main' in context['output_boundary']['generate_only']


def test_preserves_source_and_falls_back_without_silent_guess(tmp_path):
    archive=tmp_path/'srs-analysis'/'one';archive.mkdir(parents=True)
    (archive/'requirements.md').write_text('draft',encoding='utf-8')
    (archive/'extracted-text.txt').write_text('full source',encoding='utf-8')
    assert c.preserved_source('draft',tmp_path)==('full source','uploaded source')
    assert c.preserved_source('edited draft',tmp_path)[0]=='edited draft'


def test_stable_extraction_reference_keeps_original_source_and_analysis_draft(monkeypatch,tmp_path):
    import uuid
    identifier=uuid.uuid4()
    archive=tmp_path/'srs-analysis'/str(identifier);archive.mkdir(parents=True)
    (archive/'extracted-text.txt').write_text('Immutable uploaded source text',encoding='utf-8')
    (archive/'requirements.md').write_text('Original analyzed draft',encoding='utf-8')
    monkeypatch.setattr('app.services.authorization.extraction_visible',lambda path:True)
    loaded=c.source_from_extraction(identifier,tmp_path)
    assert loaded['analysis_id']==str(identifier)
    assert loaded['source']=='Immutable uploaded source text'
    assert loaded['analyzed_requirements']=='Original analyzed draft'


def test_project_source_identity_prevents_same_draft_from_selecting_another_archive(monkeypatch,tmp_path):
    import uuid
    first,second=uuid.uuid4(),uuid.uuid4()
    for identifier,source in ((first,'First uploaded SRS'),(second,'Second uploaded SRS')):
        archive=tmp_path/'srs-analysis'/str(identifier);archive.mkdir(parents=True)
        (archive/'extracted-text.txt').write_text(source,encoding='utf-8')
        (archive/'requirements.md').write_text('Identical editable draft',encoding='utf-8')
    monkeypatch.setattr('app.services.authorization.extraction_visible',lambda path:True)
    assert c.source_for_run(first,'Identical editable draft',tmp_path)['source']=='First uploaded SRS'
    assert c.source_for_run(second,'Identical editable draft',tmp_path)['source']=='Second uploaded SRS'


def test_legacy_project_uses_draft_without_guessing_archive_and_marks_unverified(tmp_path):
    archive=tmp_path/'srs-analysis'/'old';archive.mkdir(parents=True)
    (archive/'requirements.md').write_text('Identical editable draft',encoding='utf-8')
    (archive/'extracted-text.txt').write_text('Potentially unrelated original SRS',encoding='utf-8')
    result=c.source_for_run(None,'Identical editable draft',tmp_path)
    assert result['source']=='Identical editable draft'
    assert result['analysis_id'] is None
    assert result['provenance_status']=='UNVERIFIED_LEGACY'
    assert result['layout']==''


def test_contract_preserves_original_ids_and_rejects_omission(monkeypatch):
    monkeypatch.setattr(c,'_provider_request',lambda *a,**k:(json.dumps({**PART,'screens':[{'title':'Home','route':'/'},SCREEN]}),{'input_tokens':2}))
    contract=c.build_contract('FR-SVC-001 Filter services',None)
    assert next(s for s in contract['screens'] if s['route']=='/services')['path']=='services.html'
    assert contract['requirements'][0]['source_chunks']==[1]
    with pytest.raises(ValueError,match='omitted'):
        c.build_contract('FR-SVC-001 Filter services FR-SCH-001 Schemes',None)


def test_contract_rejects_unsafe_routes(monkeypatch):
    part={**PART,'screens':[{**SCREEN,'route':'/../escape'}]}
    monkeypatch.setattr(c,'_provider_request',lambda *a,**k:(json.dumps(part),{}))
    with pytest.raises(ValueError,match='unsafe'):c.build_contract('Services',None)


def test_semantic_inventory_bypasses_legacy_id_classification(monkeypatch):
    identifier='AT-1'
    source='AT-1 Users must filter items.'
    requirement={'id':identifier,'text':'Users must filter items.','kind':'UI','routes':['/'],
        'source_start':5,'source_end':len(source),'source_excerpts':[{'quote':'Users must filter items.','start':5,'end':len(source)}]}
    inventory={'requirements':{identifier:requirement},'blocks':[]}
    screen={**SCREEN,'route':'/','requirement_ids':[identifier]}
    reply={'screens':[screen],'requirements':[requirement],'questions':[]}
    monkeypatch.setattr(c,'source_register',lambda *_:pytest.fail('Legacy source parser must not run'))
    monkeypatch.setattr(c,'_provider_request',lambda *a,**k:(json.dumps(reply),{}))
    result=c.build_contract(source,None,source_inventory=inventory)
    assert [r['id'] for r in result['requirements']]==[identifier]


def test_coverage_never_certifies_presence_as_working():
    contract={'screens':[{**SCREEN,'path':'services.html'}],'requirements':PART['requirements']}
    report=c.coverage_report(contract,{'services.html':'<main><h1>Service catalogue</h1><label>Category</label><button>Filter</button></main>'})
    assert report['status']=='NEEDS_REVIEW'
    assert report['automatically_verified_complete'] is False
    assert c.coverage_report(contract,{})['status']=='INCOMPLETE'
    assert c.coverage_report(contract,{'services.html':'<main>Service catalogue</main>'})['screens'][0]['missing_expected_labels']==['Category','Filter']


@pytest.mark.parametrize('technology',['HTML','REACT'])
def test_module_generation_keeps_shell_and_attaches_mock_interaction(monkeypatch,technology):
    contract={'source_fingerprint':'a'*64,'screens':[{**SCREEN,'path':'services.html'}],'requirements':PART['requirements']}
    plan={'screen_contract':contract,'page_manifest':[{'title':'Services','route':'/services','path':'services.html'}],'ui_technology':technology,'project_name':'Portal'}
    replies=iter([{'collections':{'services':[{'id':'one','category':'Health'}]},'roles':[]},{'html':'<h1>Service catalogue</h1><label>Category<select><option>Health</option></select></label><button>Filter</button>','css':'#main[data-screen=\"/services\"] select{width:100%}','javascript':'document.querySelector("select").onchange=()=>window.PortalMock.write(window.PortalMock.read());'}])
    monkeypatch.setattr(g,'_provider_request',lambda *a,**k:(json.dumps(next(replies)),{}))
    files,_=g.generate_contract_ui('Service catalogue','STANDARD',plan,None)
    assert 'mock-data.json' in files and 'screen-contract.json' in files
    assert c.coverage_report(contract,files)['status']=='NEEDS_REVIEW'
    source=files['src/main.jsx'] if technology=='REACT' else files['app.js']
    assert 'window.PortalMock=' in source and '.onchange=' in source
    assert '<header' in (files['src/main.jsx'] if technology=='REACT' else files['services.html'])


def test_unmapped_ui_requirement_blocks_coverage():
    contract={'screens':[],'requirements':[{'id':'FR-SVC-001','kind':'UI','routes':[]}]}
    report=c.coverage_report(contract,{})
    assert report['status']=='INCOMPLETE'
    assert report['unmapped_ui_requirements']==['FR-SVC-001']


def test_original_requirement_register_survives_model_compression():
    register=c.source_register('FR-SVC-001 Filter by category. Must Portal\nFR-SCH-001 Browse schemes. Must Portal\nTraceability FR-SVC-001')
    assert set(register)=={'FR-SVC-001','FR-SCH-001'}
    assert register['FR-SVC-001']['priority']=='Must'
    assert register['FR-SVC-001']['text'].startswith('Filter by category')
    assert register['FR-SCH-001']['kind']=='UNCLASSIFIED'


def test_requirement_reference_ranges_do_not_create_fake_ids():
    register=c.source_register('PRV-001 Consent Must Privacy\nPRV-005 Masking Must Privacy\nMatrix PRV-001-005')
    assert set(register)=={'PRV-001','PRV-005'}


def test_mock_state_survives_react_mounts_when_sandbox_blocks_storage():
    import shutil,subprocess
    node=shutil.which('node')
    if not node:pytest.skip('Node runtime unavailable')
    runtime=g.mock_runtime({'collections':{'feedback':[]},'roles':[]},'one-run')
    script='const window={};const localStorage={getItem(){throw Error("blocked")},setItem(){throw Error("blocked")}};'+runtime+'const data=window.PortalMock.read();data.collections.feedback.push({id:"one"});window.PortalMock.write(data);'+runtime+'if(window.PortalMock.read().collections.feedback.length!==1)throw Error("lost state");'
    checked=subprocess.run([node,'-e',script],capture_output=True,text=True,timeout=10)
    assert checked.returncode==0,checked.stderr


def test_css_groups_are_scoped_without_changing_shared_shell():
    scope='#main[data-screen="/"]'
    css=g.scope_stylesheet(scope+' h1, h2{color:var(--primary)}@media(max-width:600px){.cards{display:block}}',scope)
    assert scope+' h1, '+scope+' h2{' in css
    assert scope+' .cards{' in css
    with pytest.raises(ValueError,match='import'):g.scope_stylesheet('@import "bad.css";',scope)


def test_source_uat_scenarios_remain_explicitly_untested():
    source='AT-001 FR-SVC-001 Open a service. All fields render.\nAT-002 NFR-ACC-001 Complete keyboard journey. All controls usable.\nAppendix G - References'
    result=c.source_acceptance_tests(source,PART['requirements'])
    assert [test['id'] for test in result]==['AT-001','AT-002']
    assert result[0]['routes']==['/services']
    assert result[0]['status']=='NOT_TESTED'
    assert 'References' not in result[1]['source_scenario']


def test_runtime_exceptions_block_acceptance_without_claiming_clean_console_certifies_ui():
    from app.services.render_validation import ensure_no_runtime_errors
    with pytest.raises(ValueError,match='/faq: Cannot read'):
        ensure_no_runtime_errors({'schema_version':1,'executed':True,'status':'COMPLETED','errors':[],'expected_page_viewports':1,'results':[{'page':'/faq','console_errors':['Cannot read properties of undefined']}]})
    assert ensure_no_runtime_errors({'schema_version':1,'executed':True,'status':'COMPLETED','errors':[],'expected_page_viewports':1,'results':[{'page':'/faq','console_errors':[]}]}) is None


@pytest.mark.parametrize('report', [
    {}, {'executed':False,'status':'FAILED','error':'Validator unavailable'},
    {'executed':True,'status':'PARTIAL','errors':[{'page':'/contact','error':'Timeout'}]},
    {'executed':True,'status':'COMPLETED','expected_page_viewports':2,
     'results':[{'page':'/','console_errors':[]}]},
])
def test_incomplete_browser_checks_cannot_be_accepted(report):
    from app.services.render_validation import ensure_no_runtime_errors
    with pytest.raises(ValueError,match='Browser validation'):
        ensure_no_runtime_errors(report)


def test_invented_html_review_dates_are_rejected_but_news_publication_is_distinct():
    assert g.unapproved_review_date_literals('<p class="last-reviewed">Last reviewed: <span>2023-10-01</span></p>')==['2023-10-01']
    assert not g.unapproved_review_date_literals('<p data-srs-field="Publication date">08-Oct-2026</p>')
    assert not g.unapproved_review_date_literals('<p data-srs-field="Last reviewed">Date unavailable</p>')




def test_preclassified_register_is_not_reconstructed_by_mapping_model(monkeypatch):
    rows={'A':{'id':'A','text':'Receive stock','obligation_parts':[{'kind':'UI','scope':'INTERACTION'}]},
          'B':{'id':'B','text':'Do not create admin pages','obligation_parts':[{'kind':'UI','scope':'GLOBAL_CONSTRAINT'}]},
          'C':{'id':'C','text':'Backups remain external','obligation_parts':[{'kind':'SERVICE','scope':'EXTERNAL'}]}}
    audited={'screens':[{'title':'Receive stock','route':'/','requirement_ids':['A']}],
             'requirements':[{'id':'A','kind':'UI','routes':['/invented']}]}
    monkeypatch.setattr(c,'_provider_request',lambda *a,**k:pytest.fail('Must not reconstruct classified source IDs'))
    c.reconcile_missing_requirements(audited,rows,None,{},semantic=True)
    assert audited['requirements']==[{'id':'A','kind':'UI','routes':[]},{'id':'B','kind':'UI','routes':['/']},{'id':'C','kind':'SERVICE','routes':[]}]
    assert audited['unbound_route_proposals']=={'A':['/invented']}
    assert audited['mapping_stage']=='PROVISIONAL_SCREEN_PLAN'


def test_chunk_alias_binds_only_to_unique_source_evidence_and_preserves_input():
    from app.services.srs_contract import bind_chunk_source_references
    inventory={'REAL-unusual-9':{'text':'The reviewer can approve completed submissions.'}}
    part={'requirements':[{'id':'SOURCE-C5-1','text':'The reviewer can approve completed submissions.'}], 'screens':[{'requirement_ids':['SOURCE-C5-1']}]}
    fixed=bind_chunk_source_references(part,inventory)
    assert fixed['requirements'][0]['id']=='REAL-unusual-9'
    assert fixed['screens'][0]['requirement_ids']==['REAL-unusual-9']
    assert part['requirements'][0]['id']=='SOURCE-C5-1'


def test_chunk_alias_cannot_guess_between_source_requirements():
    from app.services.srs_contract import bind_chunk_source_references
    inventory={'A':{'text':'Search services by name.'},'B':{'text':'Search services by name. Show categories.'}}
    part={'requirements':[{'id':'invented','text':'Search services by name.'}], 'screens':[]}
    with pytest.raises(ValueError,match='uniquely bound'):bind_chunk_source_references(part,inventory)


def test_chunk_unknown_screen_reference_is_repaired_before_merge():
    from app.services.srs_contract import bind_chunk_source_references
    with pytest.raises(ValueError,match='unknown source references'):
        bind_chunk_source_references({'requirements':[],'screens':[{'requirement_ids':['invented']}]},{'A':{'text':'Search'}})
