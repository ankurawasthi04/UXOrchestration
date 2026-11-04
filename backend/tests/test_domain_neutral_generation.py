import pytest
from app.services.source_records import table_records, validate_records
from app.services.contract_generation import screen_generation_context
from app.services.srs_contract import source_register, build_contract
from app.services import srs_contract
import json


def test_arbitrary_domain_records_and_missing_record():
    source = 'Identifier  Course name  Duration\nCRS-17  Applied physics  8 weeks\nCRS-22  Art history  4 weeks\n'
    records = table_records(source)
    data = {'collections': {'courses': [{'id': 'CRS-17'}, {'id': 'CRS-22'}]}}
    validate_records(data, records)
    assert data['collections']['courses'][0]['title'] == 'Applied physics'
    with pytest.raises(ValueError, match='omitted'):
        validate_records({'collections': {}}, records)


def test_shell_classification_does_not_depend_on_requirement_ids():
    reqs = [{'id':'REQ-81','text':'Shared header and primary navigation','routes':['/']},
            {'id':'FR-NAV-001','text':'Display course enrolment form','routes':['/']}]
    result = screen_generation_context({'route':'/','sections':[]}, {'page_manifest':[]}, {'requirements':reqs}, {})
    assert result['existing_shell_requirements'] == [reqs[0]]
    assert result['requirements'] == [reqs[1]]


def test_alternative_requirement_ids_preserved():
    assert set(source_register('REQ-17 Browse courses\nBUS-ENROL-2 Enrol learner')) == {'REQ-17','BUS-ENROL-2'}


def test_reconciliation_does_not_inject_government_pages(monkeypatch):
    part={'screens':[{'title':'Course catalogue','route':'/','fields':['Course name']}],
          'requirements':[{'id':'REQ-17','text':'Browse courses','kind':'UI','routes':['/']}], 'questions':[]}
    monkeypatch.setattr(srs_contract,'_provider_request',lambda *a,**k:(json.dumps(part),{}))
    result=build_contract('REQ-17 Browse courses. Page Template Specifications\nCourse detail Name, duration',None)
    assert [s['title'] for s in result['screens']] == ['Course catalogue']


def test_wrapped_record_title_and_record_ids_are_not_requirements():
    source='REQ-17 Browse courses\nID        Course title                    Category\nCRS-1     Applied physics                 Science\n          for beginners\n'
    records=table_records(source)
    assert records[0]['fields']['Course title'] == 'Applied physics for beginners'
    assert set(source_register(source)) == {'REQ-17'}


@pytest.mark.parametrize('title,identifier,fields',[
    ('Clinic bookings','BOOK-10',['Patient name','Appointment date']),
    ('Inventory','INV-21',['SKU','Stock quantity']),
    ('Library','LIB-8',['ISBN','Book title']),
])
def test_unrelated_srs_domains_keep_fields_and_do_not_add_portal_features(monkeypatch,title,identifier,fields):
    part={'screens':[{'title':title,'route':'/','fields':fields}],
          'requirements':[{'id':identifier,'text':'Required screen','kind':'UI','routes':['/']}], 'questions':[]}
    monkeypatch.setattr(srs_contract,'_provider_request',lambda *a,**k:(json.dumps(part),{}))
    result=build_contract(identifier+' '+title+' with '+', '.join(fields),None)
    assert len(result['screens']) == 1
    assert result['screens'][0]['fields'] == fields


def test_assets_and_navigation_are_not_selected_by_old_srs_names():
    from app.services.ui_composition import composition_script, group_navigation
    script=composition_script([{'role':'booking','path':'assets/calendar.svg'},
                               {'role':'hero','path':'assets/clinic.svg'}])
    assert 'assets/calendar.svg' in script and 'assets/clinic.svg' in script
    assert 'Hero Search' not in script and 'family' not in script
    labels=['Booking catalogue','Appointments','Patients','Payments','History','Reports','Settings','Support']
    nav='<nav id="primary-navigation">'+''.join('<a href="#/'+str(i)+'">'+label+'</a>' for i,label in enumerate(labels))+'</nav>'
    grouped=group_navigation(nav)
    assert all('>'+label+'</a>' in grouped for label in labels)


def test_requirement_table_is_not_mock_content():
    source='ID  Requirement  Priority\nREQ-17  Show course catalogue  Must\n'
    assert table_records(source) == []
    assert 'REQ-17' in source_register(source)


def test_secondary_name_field_does_not_overwrite_record_title():
    records=table_records('ID  Course title  Teacher name\nCRS-1  Physics  Example teacher')
    data={'collections':{'courses':[{'id':'CRS-1','teacher_name':'Wrong'}]}}
    validate_records(data,records)
    assert data['collections']['courses'][0]['title'] == 'Physics'
    assert data['collections']['courses'][0]['teacher_name'] == 'Example teacher'


def test_omitted_ids_repaired_in_bounded_batches_by_text(monkeypatch):
    requirements={f'SEC-{i:02}':{'id':f'SEC-{i:02}','text':'Display security settings','kind':'UNCLASSIFIED'} for i in range(1,26)}
    sizes=[]
    def provider(config,messages,*args,**kwargs):
        batch=json.loads(messages[1]['content'])['requirements'];sizes.append(len(batch))
        return json.dumps({'mappings':[{'id':r['id'],'kind':'UI','routes':['/']} for r in batch],'screens':[]}),{'input_tokens':1}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    audited={'screens':[{'title':'Settings','route':'/'}],'requirements':[]}
    usage={}
    srs_contract.reconcile_missing_requirements(audited,requirements,None,usage)
    assert sizes==[12,12,1]
    assert {r['id'] for r in audited['requirements']} == set(requirements)
    assert all(r['kind']=='UI' for r in audited['requirements'])
    assert usage['input_tokens']==3


def test_omitted_ui_cannot_be_silently_left_unmapped(monkeypatch):
    monkeypatch.setattr(srs_contract,'_provider_request',lambda *a,**k:(json.dumps({'mappings':[{'id':'NAV-01','kind':'UI','routes':[]}]}),{}))
    with pytest.raises(ValueError,match='implementing screen'):
        srs_contract.reconcile_missing_requirements({'screens':[],'requirements':[]},{'NAV-01':{'id':'NAV-01','text':'Primary navigation'}},None,{})


def test_unknown_mapping_route_is_repaired_with_exact_route_feedback(monkeypatch):
    calls=[]
    def provider(config,messages,*args,**kwargs):
        calls.append(messages)
        route='/wrong' if len(calls)==1 else '/settings'
        return json.dumps({'mappings':[{'id':'SEC-01','kind':'UI','routes':[route]}]}),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    audited={'screens':[{'route':'/settings','title':'Security settings'}],'requirements':[]}
    srs_contract.reconcile_missing_requirements(audited,{'SEC-01':{'id':'SEC-01','text':'Show security preferences'}},None,{})
    assert audited['requirements'][0]['routes']==['/settings']
    assert '/wrong' in calls[1][-1]['content'] and '/settings' in calls[1][-1]['content']


def test_successful_mapping_batches_are_reused(tmp_path,monkeypatch):
    calls=[]
    def provider(*args,**kwargs):
        calls.append(1)
        return json.dumps({'mappings':[{'id':'REQ-81','kind':'UI','routes':['/']}]}),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    for repeat in range(2):
        audited={'screens':[{'title':'Home','route':'/'}],'requirements':[]}
        srs_contract.reconcile_missing_requirements(audited,{'REQ-81':{'id':'REQ-81','text':'Booking form'}},None,{},checkpoint_root=tmp_path)
        assert audited['requirements'][0]['id']=='REQ-81'
    assert len(calls)==1


def test_provider_rate_limit_honors_bounded_retry_after(monkeypatch):
    from types import SimpleNamespace
    from app.services import llm
    from contextlib import nullcontext
    from app.services.provider_throttle import ProviderGate
    monkeypatch.setattr(ProviderGate,'slot',lambda self,timeout:nullcontext())
    monkeypatch.setattr(llm,'decrypt_api_key',lambda value:'unused')
    waits=[]
    monkeypatch.setattr(ProviderGate,'cooldown',lambda self,seconds:waits.append(seconds))
    monkeypatch.setattr(llm.time,'sleep',waits.append)
    responses=iter([llm.httpx.Response(429,headers={'retry-after':'120'},json={'error':{'message':'rate limited'}}),
                    llm.httpx.Response(200,json={'choices':[{'message':{'content':'{}'},'finish_reason':'stop'}]})])
    monkeypatch.setattr(llm.httpx,'post',lambda *a,**k:next(responses))
    configuration=SimpleNamespace(provider='custom',api_key_encrypted='unused',api_base_url='https://provider.invalid',model='test')
    assert llm._provider_request(configuration,[],100,True)[0]=='{}'
    assert waits==[120]


def test_all_workflow_local_contract_imports_resolve():
    import ast
    from pathlib import Path
    from app.services import workflow
    tree=ast.parse(Path(workflow.__file__).read_text(encoding='utf-8'))
    imports=[node for node in ast.walk(tree) if isinstance(node,ast.ImportFrom) and node.module=='app.services.srs_contract']
    assert imports
    for statement in imports:
        for alias in statement.names:
            assert hasattr(srs_contract,alias.name), 'Unresolved workflow import: '+alias.name


def test_page_template_table_is_planning_data_not_mock_records():
    source='ID  Section  Page / Template  Purpose\nP-001  Home  Home  Department overview\nP-010  About  About us  Mandate\n'
    assert table_records(source)==[]
    validate_records({'collections':{}},table_records(source))


def test_specification_tables_do_not_hide_real_content_records():
    source='ID  Screen  Purpose\nP-001  Home  Landing screen\n\nID  Book title  Page count\nBK-001  Example book  240\n'
    records=table_records(source)
    assert [record['id'] for record in records]==['BK-001']
    with pytest.raises(ValueError,match='BK-001'):
        validate_records({'collections':{}},records)


def test_dbim_css_inheritance_and_id_selectors_are_not_overrides():
    from app.services.contract_generation import dbim_css_violations
    assert dbim_css_violations('#abc {font-family: inherit !important; color:var(--ink); background-color: var(--surface)}')==[]
    assert dbim_css_violations('/* color:#fff; */ .card{color:currentColor;border-color:transparent}')==[]


@pytest.mark.parametrize('declaration',['font-family: Arial','color:#fff','background-color:rgb(0,0,0)','color:red','color:var(--unapproved)','border-color:var(--primary,red)'])
def test_dbim_css_actual_palette_and_font_overrides_still_fail(declaration):
    from app.services.contract_generation import dbim_css_violations
    assert dbim_css_violations('.card{'+declaration+';}')


def test_encoding_is_not_a_requirement_and_recovery_is_not_a_page():
    assert set(source_register('NFR-DR-001 RPO <= 4 hours and RTO <= 8 hours. DR drill\nUTF-8.'))=={'NFR-DR-001'}
    mapping={'id':'NFR-DR-001','kind':'UI','routes':['/disaster-recovery']}
    srs_contract.normalize_requirement_mapping(mapping,{'text':'Continuity RPO <= 4 hours; RTO <= 8 hours. DR drill'},{'/'})
    assert mapping['kind']=='MANUAL' and mapping['routes']==[]


def test_recovery_dashboard_remains_ui_and_invalid_ui_routes_are_not_removed():
    mapping={'id':'OPS-10','kind':'UI','routes':['/recovery-dashboard']}
    srs_contract.normalize_requirement_mapping(mapping,{'text':'Display RPO/RTO in a recovery dashboard'},{'/'})
    assert mapping['kind']=='UI' and mapping['routes']==['/recovery-dashboard']


def test_service_evidence_does_not_require_a_fabricated_page():
    mapping={'id':'OPS-12','kind':'SERVICE','routes':['/backup','/settings']}
    srs_contract.normalize_requirement_mapping(mapping,{'text':'Nightly automated backups'},{'/settings'})
    assert mapping['routes']==['/settings']


def test_document_risks_and_open_decisions_are_not_fixture_content():
    source='ID  Risk / decision  Impact  Mitigation / decision owner\nR-01  No authoritative content owner  Stale information  Mandate stewardship\nD-01  Hosting decision  Architecture  Owner approval\n\nID  Service title  Category\nR-01  Actual public service  Services\n'
    records=table_records(source)
    assert len(records)==1 and records[0]['fields']['Service title']=='Actual public service'
    data={'collections':{'services':[{'id':'R-01'}]}}
    validate_records(data,records)
    assert data['collections']['services'][0]['title']=='Actual public service'


def test_palette_alias_uses_selected_primary_not_new_colour():
    from app.services.contract_generation import canonicalize_dbim_palette_references,dbim_css_violations
    css='#main .service-action-link{color:var(--blue);background-color:var(--white)}'
    result=canonicalize_dbim_palette_references(css)
    assert 'color:var(--primary)' in result and 'background-color:var(--surface)' in result
    assert dbim_css_violations(result)==[]
    assert canonicalize_dbim_palette_references(result)==result


def test_unknown_palette_variables_and_literals_are_still_rejected():
    from app.services.contract_generation import canonicalize_dbim_palette_references,dbim_css_violations
    css='.link{color:var(--unapproved);background-color:#fff}'
    assert dbim_css_violations(canonicalize_dbim_palette_references(css))
