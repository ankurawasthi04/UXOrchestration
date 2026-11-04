import copy
import pytest
from app.services.journey_validation import validate_plan
from app.services.production_pipeline import verification_report


def spec():
    return {'obligations': [{'id':'j-1','verification':'USER_JOURNEY','kind':'UI','routes':['/'],'status':'NOT_TESTED'}]}


def plan():
    return {'journeys':[{'obligation_id':'j-1','route':'/','status':'AUTOMATED','steps':[
        {'action':'click','selector':'button'},
        {'action':'expect_text','selector':'[role=status]','value':'Saved','expected_behavior':'Source requires confirmation'}]}]}


def test_plan_requires_outcome_and_complete_obligation_coverage():
    validate_plan(plan(),spec())
    invalid=plan();invalid['journeys'][0]['steps'].pop()
    with pytest.raises(ValueError,match='assert'):validate_plan(invalid,spec())
    with pytest.raises(ValueError,match='omitted obligation IDs: j-1'):validate_plan({'journeys':[]},spec())


@pytest.mark.parametrize('selector',["button[data-id='${generated_scalar}']","button[data-id='{{record_id}}']"])
def test_unresolved_record_selector_cannot_trigger_ui_repair(selector):
    draft=plan();draft['journeys'][0]['steps'][0]['selector']=selector
    with pytest.raises(ValueError,match='Unresolved selector placeholder'):validate_plan(draft,spec())


def test_reload_without_selector_still_cannot_claim_navigation():
    draft=plan();draft['journeys'][0]['steps'][0]={'action':'reload','expected_behavior':'Navigate to the outcome page.'}
    with pytest.raises(ValueError,match='reload cannot navigate'):validate_plan(draft,spec())

def test_cross_page_case_can_create_its_own_prerequisite_but_must_reach_target():
    data=spec();data['screens']=[{'route':'/','path':'index.html'},{'route':'/bookings','path':'bookings.html'}]
    data['obligations'][0]['routes']=['/bookings']
    case=plan()
    with pytest.raises(ValueError,match='cross-page prerequisite'):validate_plan(case,data)
    case['journeys'][0]['steps'].insert(1,{'action':'expect_url','value':'bookings.html','expected_behavior':'Navigate to booking list'})
    validate_plan(case,data)
    assert case['journeys'][0]['target_routes']==['/bookings']


def test_success_submission_needs_required_input_but_validation_case_can_omit_it():
    from app.services.journey_validation import validate_form_preconditions
    files={'pages.json':'{"pages":[{"route":"/","path":"index.html"}]}','index.html':'<form><input id="name" required><button id="save">Save</button></form>'}
    case=plan();case['journeys'][0]['steps'][0]['selector']='#save'
    with pytest.raises(ValueError,match='before filling required inputs'):validate_form_preconditions(case,files)
    case['journeys'][0]['steps'].insert(0,{'action':'fill','selector':'#name','value':'Mock user'})
    validate_form_preconditions(case,files)
    case['journeys'][0]['steps']=[{'action':'click','selector':'#save'},{'action':'expect_invalid','selector':'#name'}]
    validate_form_preconditions(case,files)


@pytest.mark.parametrize('change',[{'route':'/invented'},{'obligation_id':'invented'}])
def test_unknown_source_mapping_rejected(change):
    invalid=plan();invalid['journeys'][0].update(change)
    with pytest.raises(ValueError):validate_plan(invalid,spec())


def test_arbitrary_script_action_rejected():
    invalid=plan();invalid['journeys'][0]['steps'][0]['action']='evaluate'
    with pytest.raises(ValueError,match='Unsupported'):validate_plan(invalid,spec())


def test_manual_requires_reason():
    manual={'journeys':[{'obligation_id':'j-1','route':'/','status':'MANUAL','reason':'Source does not define an observable outcome'}]}
    validate_plan(manual,spec())
    del manual['journeys'][0]['reason']
    with pytest.raises(ValueError,match='reason'):validate_plan(manual,spec())


def test_failed_journey_blocks_approval_but_pass_never_certifies_all():
    outcome={'executed':True,'status':'COMPLETED','results':[{'obligation_id':'j-1','status':'FAILED','reason':'Confirmation not visible'}]}
    report=verification_report(spec(),{}, {},outcome)
    assert report['release_status']=='BLOCKED'
    assert report['obligations'][0]['action']=='Confirmation not visible'
    outcome['results'][0]['status']='PASSED'
    report=verification_report(spec(),{}, {},outcome)
    assert report['release_status']=='REVIEW_REQUIRED' and not report['fully_verified']


def test_unexecuted_result_does_not_pass():
    report=verification_report(spec(),{}, {},{'executed':False,'results':[{'obligation_id':'j-1','status':'PASSED'}]})
    assert report['obligations'][0]['status']=='NOT_TESTED'


def test_source_evidence_and_nonempty_assertions_required():
    result=plan();result['journeys'][0]['source_quote']='Must show confirmation'
    validate_plan(result,spec(),'Must show confirmation after saving')
    with pytest.raises(ValueError,match='exact continuous'):validate_plan(result,spec(),'Different requirement')
    result['journeys'][0]['steps'][-1]['value']=''
    with pytest.raises(ValueError,match='Empty'):validate_plan(result,spec())


def test_native_invalid_is_an_explicit_assertion():
    result=plan();result['journeys'][0]['steps'][-1]={'action':'expect_invalid','selector':'input[required]','expected_behavior':'Required field rejects empty input'}
    validate_plan(result,spec())


def test_custom_or_native_validation_can_be_asserted():
    result=plan();result['journeys'][0]['steps'][-1]={'action':'expect_validation_error','selector':'#field','error_selector':'#error','expected_behavior':'Required input produces an associated error'}
    validate_plan(result,spec())


def test_repair_context_only_contains_failures_for_assigned_route():
    from app.services.contract_generation import screen_generation_context
    screen={'route':'/','sections':[],'fields':[],'controls':[]}
    plan={'page_manifest':[],'_functional_repairs':[{'route':'/','reason':'Missing confirmation'},{'route':'/other','reason':'Unrelated'}]}
    result=screen_generation_context(screen,plan,{'requirements':[]},{})
    assert result['functional_failures']==[{'route':'/','reason':'Missing confirmation'}]


def test_mock_collection_root_access_is_rejected_without_domain_assumptions():
    from app.services.contract_generation import mock_collection_violations
    fixture={'collections':{'arbitrary_entity':[]}}
    assert mock_collection_violations('const x=window.PortalMock.read(); x.arbitrary_entity.push({});',fixture)
    assert not mock_collection_violations('const x=window.PortalMock.read(); x.collections.arbitrary_entity.push({});',fixture)


def test_mock_collection_root_access_is_rejected_through_helper_and_alias():
    from app.services.contract_generation import mock_collection_violations
    fixture={'collections':{'bookings':[]}}
    script='function readStore(){return window.PortalMock.read()} const store=readStore(); const alias=store; alias.bookings.forEach(show);'
    assert mock_collection_violations(script,fixture)
    valid='function readStore(){return window.PortalMock.read()} const store=readStore(); store.collections.bookings.forEach(show);'
    assert not mock_collection_violations(valid,fixture)


@pytest.mark.parametrize('technology',['HTML','REACT'])
def test_source_driven_shell_does_not_attach_generic_form_failure(technology):
    from app.services.generation import generate_project
    files=generate_project('Source task','STANDARD',{'project_name':'Task','ui_technology':technology,'screen_contract':{'screens':[]}})
    javascript='\n'.join(v for k,v in files.items() if k.endswith(('.js','.jsx')))
    assert 'form:not([data-search])' not in javascript

