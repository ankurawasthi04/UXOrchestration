import json
import pytest
from app.services.journey_oracle import validate_form_inventory,validate_scenarios
from app.services.journey_oracle import bind_assertions
from app.services.production_pipeline import verification_report
from app.services.preview import copy_runtime

def case(steps,scenario='SUCCESS'):
    return {'journeys':[{'case_id':'save','obligation_id':'O1','route':'/','status':'AUTOMATED','scenario':scenario,'steps':steps}]}


def test_missing_assertion_annotation_binds_exact_source_without_changing_test():
    source='Save the name and channel.'
    plan=case([{'action':'expect_value','selector':'#name','value':'Example'}])
    plan['journeys'][0]['source_quote']=source
    bind_assertions(plan,{},source)
    step=plan['journeys'][0]['steps'][0]
    assert step['expected_behavior']=='Verify the source-required outcome: '+source
    assert (step['action'],step['selector'],step['value'])==('expect_value','#name','Example')


def test_empty_collection_state_case_creates_its_own_prerequisite():
    files={'mock-data.json':json.dumps({'collections':{'records':[]}}),
        'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),
        'index.html':'<button id="create">Create</button>'}
    assertion={'action':'expect_mock_state','path':['collections','records',0],'value':{'name':'Example'}}
    with pytest.raises(ValueError,match='starts empty'):
        validate_form_inventory(case([assertion],'STATE'),files)
    validate_form_inventory(case([{'action':'click','selector':'#create'},assertion],'STATE'),files)


def test_dom_numeric_values_bind_to_strings_but_mock_subsets_retain_types():
    plan=case([{'action':'expect_value','selector':'#quantity','value':2},
        {'action':'expect_mock_state','path':[],'value':{'quantity':2}}])
    bind_assertions(plan,{})
    assert plan['journeys'][0]['steps'][0]['value']=='2'
    assert plan['journeys'][0]['steps'][1]['value']=={'quantity':2}


def test_structured_dom_expectation_requests_repair_instead_of_crashing():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'index.html':'<p id="record"></p>'}
    with pytest.raises(ValueError,match='structured record subsets'):
        bind_assertions(case([{'action':'expect_value','selector':'#record','value':{'quantity':2}}]),files,'Show quantity.')


def test_invalid_mixed_plan_falls_back_to_independently_reviewed_source_tasks(monkeypatch,tmp_path):
    from app.services import journey_oracle as oracle
    counts=[]
    def planner(spec,*args):
        items=[o for o in spec['obligations'] if o['verification']=='USER_JOURNEY'];counts.append(len(items))
        if len(items)>1:raise ValueError('verification agent failed validation: wrong source association')
        identifier=items[0]['id']
        return {'journeys':[{'case_id':identifier,'obligation_id':identifier,'steps':[{'action':'expect_visible','selector':'#source'}]}],
            'oracle_review':{'cases':[{'case_id':identifier,'decision':'APPROVE'}]}}
    monkeypatch.setattr(oracle,'plan_batch',planner)
    spec={'obligations':[{'id':str(i),'verification':'USER_JOURNEY'} for i in range(3)],'screens':[]}
    result=oracle.plan_isolated_batch(spec,{}, {},None,tmp_path,{})
    assert counts==[3,1,1,1] and len(result['journeys'])==3
    assert all(c['steps']==[{'action':'expect_visible','selector':'#source'}] for c in result['journeys'])
    assert len(result['oracle_review']['cases'])==3 and result['oracle_status']=='APPROVED'


def test_reload_can_verify_a_baseline_value_without_editing_a_readonly_control():
    validate_scenarios(case([{'action':'expect_value','selector':'#reference','value':'Example'},
        {'action':'reload'},{'action':'expect_value','selector':'#reference','value':'Example'}],'STATE'))


def test_source_fixture_field_can_establish_fresh_record_baseline():
    files={'mock-data.json':json.dumps({'collections':{'records':[{'Record Name':'Example','Quantity':5}]}}),
        'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),
        'index.html':'<input id="name" data-srs-field="Record Name"><input id="other">'}
    plan=case([{'action':'reload'},{'action':'expect_value','selector':'#name','value':'Example'}],'STATE')
    validate_scenarios(plan,files)
    plan['journeys'][0]['steps'][1]['selector']='#other'
    with pytest.raises(ValueError,match='establish'):validate_scenarios(plan,files)
    plan['journeys'][0]['steps'][1].update(selector='#name',value='5')
    with pytest.raises(ValueError,match='establish'):validate_scenarios(plan,files)


def test_actual_record_assertion_establishes_a_cross_page_field_value():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),
        'index.html':'<input id="quantity" data-srs-field="Quantity">'}
    plan=case([{'action':'expect_mock_state','path':['records',0],'value':{'Quantity':20}},
        {'action':'reload'},{'action':'expect_value','selector':'#quantity','value':'20'}],'STATE')
    validate_scenarios(plan,files)
    plan['journeys'][0]['steps'][0]['value']={'Other Field':20}
    with pytest.raises(ValueError,match='establish'):validate_scenarios(plan,files)


def test_record_text_expectation_preserves_the_entered_scalar():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),
        'index.html':'<input id="quantity"><td id="result"></td>'}
    plan=case([{'action':'fill','selector':'#quantity','value':'20'},
        {'action':'expect_value','selector':'#result','value':'20'}])
    bind_assertions(plan,files,'Update the quantity consistently.')
    assert plan['journeys'][0]['steps'][1]['action']=='expect_text'
    assert plan['journeys'][0]['steps'][1]['value']=='20'


def test_form_inventory_resolves_descendants_children_and_compound_controls():
    from app.services.journey_oracle import FormInventory
    parser=FormInventory();parser.feed('<form id="task"><div class="fields"><input id="name" required></div><button type="submit" data-srs-field="Save record">Save</button></form>')
    assert parser.resolve('form#task .fields input#name')['attrs']['id']=='name'
    assert parser.resolve('#task>button[type="submit"][data-srs-field="Save record"]')['tag']=='button'
    assert parser.resolve('#task > input') is None
    assert parser.evidence()[0]['buttons']==['button[data-srs-field="Save record"]']


def test_native_option_text_establishes_default_when_value_attribute_is_absent():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),
        'index.html':'<form><select id="channel" required><option>Email</option><option>SMS</option></select><button type="submit">Save</button></form>'}
    validate_form_inventory(case([{'action':'click','selector':'form button'}]),files)


def test_composite_quote_can_bind_only_its_complete_linked_source_sentence():
    from app.services.journey_oracle import bind_linked_source_evidence
    source='The task shall preserve the selected record.'
    plan=case([]);plan['journeys'][0]['source_quote']='A generated paraphrase. '+source
    bind_linked_source_evidence(plan,{'O1':[source]},source)
    assert plan['journeys'][0]['source_quote']==source and plan['journeys'][0]['steps']==[]
    plan['journeys'][0]['source_quote']='The task shall delete the selected record.'
    with pytest.raises(ValueError):bind_linked_source_evidence(plan,{'O1':[source]},source)


def test_dynamic_reference_requires_a_bounded_literal_state_path():
    from app.services.journey_validation import validate_plan
    spec={'screens':[{'route':'/','path':'index.html'}],
        'obligations':[{'id':'O1','routes':['/'],'verification':'USER_JOURNEY'}]}
    plan=case([{'action':'expect_state_text','selector':'#reference','path':['records',0,'reference'],
        'expected_behavior':'Display the actual generated reference.'}],'SUCCESS')
    plan['schema_version']=2;plan['journeys'][0]['source_quote']='Display the generated reference.'
    validate_plan(plan,spec,'Display the generated reference.')
    plan['journeys'][0]['steps'][0]['path']=['__proto__']
    with pytest.raises(ValueError):validate_plan(plan,spec,'Display the generated reference.')

def test_custom_save_requires_required_inputs():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'index.html':'<form><input id="name" required><button id="save" type="button">Save</button></form>'}
    steps=[{'action':'click','selector':'#save'}]
    with pytest.raises(ValueError,match='required inputs'):validate_form_inventory(case(steps),files)
    validate_form_inventory(case([{'action':'fill','selector':'#name','value':'Sample'},*steps]),files)
    validate_form_inventory(case(steps,'VALIDATION_ERROR'),files)

def test_valid_case_cannot_expect_error():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'index.html':'<div id="name-error"></div>'}
    with pytest.raises(ValueError,match='cannot expect validation errors'):
        validate_form_inventory(case([{'action':'expect_visible','selector':'#name-error'}]),files)

def test_state_must_assert_actual_value():
    steps=[{'action':'fill','selector':'#name','value':'Sample'},{'action':'expect_visible','selector':'#name'}]
    with pytest.raises(ValueError,match='actual value'):validate_scenarios(case(steps,'STATE'))
    validate_scenarios(case([steps[0],{'action':'expect_value','selector':'#name','value':'Sample'}],'STATE'))

def test_reload_persistence_cannot_rely_on_another_case():
    tail=[{'action':'reload'},{'action':'expect_value','selector':'#name','value':'Sample'}]
    with pytest.raises(ValueError,match='fresh-storage'):
        validate_scenarios(case(tail))
    validate_scenarios(case([{'action':'fill','selector':'#name','value':'Sample'},{'action':'click','selector':'#save'},*tail]))

def test_confirmation_is_not_a_form_value():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'index.html':'<p id="confirmation">Saved</p>'}
    with pytest.raises(ValueError,match='not a form control'):validate_form_inventory(case([{'action':'expect_value','selector':'#confirmation','value':'Saved'}]),files)

@pytest.mark.parametrize('source,action',[('Show a confirmation.','expect_notice'),('Show the message Saved.','expect_text')])
def test_message_binding_respects_source_copy(source,action):
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'index.html':'<p id="confirmation"></p>'}
    plan=case([{'action':'expect_value','selector':'#confirmation','value':'Saved'}])
    bind_assertions(plan,files,source)
    assert plan['journeys'][0]['steps'][0]['action']==action

def test_mock_path_is_not_a_list_of_sibling_fields():
    files={'mock-data.json':'{"collections":{"records":[{"name":"Sample","channel":"SMS"}]},"roles":[]}'}
    with pytest.raises(ValueError,match='not a list of field names'):
        validate_form_inventory(case([{'action':'expect_mock_state','path':['name','channel'],'value':{'name':'Sample','channel':'SMS'}}]),files)
    validate_form_inventory(case([{'action':'expect_mock_state','path':['collections','records'],'value':{'name':'Sample','channel':'SMS'}}]),files)

def test_sibling_root_assertion_binding_keeps_all_expected_fields():
    files={'mock-data.json':'{"name":"","channel":""}'}
    plan=case([{'action':'expect_mock_state','path':['name','channel'],'value':{'name':'Sample','channel':'SMS'}}])
    bind_assertions(plan,files,'Save the name and channel.')
    assert plan['journeys'][0]['steps'][0]['path']==[]
    assert plan['journeys'][0]['steps'][0]['value']=={'name':'Sample','channel':'SMS'}

def test_omitted_mock_path_asserts_the_whole_object():
    plan=case([{'action':'expect_mock_state','path':None,'value':{'collections':{'records':[{'name':'Sample'}]}}}])
    bind_assertions(plan,{})
    assert plan['journeys'][0]['steps'][0]['path']==[]
    assert plan['journeys'][0]['steps'][0]['value']=={'collections':{'records':[{'name':'Sample'}]}}

def test_target_key_wrapper_is_removed_when_parent_wrapper_is_absent():
    plan=case([{'action':'expect_mock_state','path':['collections','records'],'value':{'records':{'name':'Sample'}}}])
    bind_assertions(plan,{})
    assert plan['journeys'][0]['steps'][0]['value']=={'name':'Sample'}

def test_navigation_binding_and_new_page_form_preconditions():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'},{'route':'/add','path':'add.html'}]}),
        'index.html':'<a href="add.html">Add</a>','add.html':'<form><input id="name" required><button id="save">Save</button></form>'}
    plan=case([{'action':'expect_url','value':'/add'},{'action':'click','selector':'#save'}])
    bind_assertions(plan,files)
    assert plan['journeys'][0]['steps'][0]['value']=='add.html'
    with pytest.raises(ValueError,match='required inputs'):validate_form_inventory(plan,files)

def test_reload_with_null_selector_does_not_crash():
    validate_form_inventory(case([{'action':'reload','selector':None}]),{})

def test_required_select_placeholder_must_be_changed():
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'index.html':'<form><select id="channel" required><option value="">Choose</option><option value="email">Email</option></select><button id="save">Save</button></form>'}
    with pytest.raises(ValueError,match='required inputs'):validate_form_inventory(case([{'action':'click','selector':'#save'}]),files)
    validate_form_inventory(case([{'action':'select','selector':'#channel','value':'email'},{'action':'click','selector':'#save'}]),files)

@pytest.mark.parametrize('indexed',[False,True])
def test_mock_assertion_and_error_bindings_preserve_outcome(indexed):
    files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'index.html':'<input id="name" aria-describedby="name-error"><span id="name-error"></span>'}
    expected={'name':'Sample'}
    plan=case([{'action':'expect_mock_state','path':['collections','records']+([0] if indexed else []),'value':{'collections':{'records':[expected]}}},{'action':'expect_validation_error','selector':'#name-error'}])
    bind_assertions(plan,files)
    steps=plan['journeys'][0]['steps']
    assert steps[0]['value']==(expected if indexed else [expected])
    assert steps[1]['selector']=='#name' and steps[1]['error_selector']=='#name-error'

def test_source_behavior_reconciliation_preserves_owner_input_blockers():
    from app.services.production_pipeline import correct_source_behavior
    contract={'source_text':'Saved values remain after reload. Approved options must be supplied.','screens':[{'route':'/','interactions':[]},{'route':'/other','interactions':[]}]}
    review={'findings':[{'severity':'BLOCKING','category':'MISSING_BEHAVIOR','required_behavior':'Saved values remain after reload.','routes':['/'],'message':'Missing persistence'}, {'severity':'BLOCKING','category':'MISSING_REQUIRED_INPUT','required_behavior':'Approved options must be supplied.','routes':['/'],'message':'Owner input needed'}]}
    corrected,changes=correct_source_behavior(contract,review)
    assert len(changes)==1 and corrected['screens'][0]['interactions']==['Saved values remain after reload.']
    assert corrected['screens'][1]['interactions']==[] and contract['screens'][0]['interactions']==[]

def test_targeted_journey_reconciliation_keeps_original_case_and_covers_missing(monkeypatch,tmp_path):
    from app.services.journey_oracle import plan_batch
    import copy
    obligations=[{'id':identifier,'verification':'USER_JOURNEY','routes':['/'],'source_reference':{},'description':'Show field'} for identifier in ('O1','O2')]
    spec={'screens':[{'route':'/'}],'obligations':obligations}
    cases=[{'case_id':identifier,'obligation_id':identifier,'route':'/','source_quote':'Show the field.','status':'AUTOMATED','scenario':'NAVIGATION','steps':[{'action':'expect_visible','selector':'#field','expected_behavior':'Show the field'}]} for identifier in ('O1','O2')]
    calls=[]
    def checked(configuration,stage,payload,validate,*args,**kwargs):
        calls.append(stage)
        if stage=='journey-review':result={'cases':[{'case_id':c['case_id'],'decision':'APPROVE','issue_kind':'NONE','reason':'Source-backed'} for c in payload['test_plan']['journeys']]}
        else:result={'schema_version':2,'journeys':[copy.deepcopy(cases[0] if len(payload['obligations'])==2 else cases[1])]}
        validate(result);return result
    monkeypatch.setattr('app.services.journey_oracle.checked_request',checked)
    result=plan_batch(spec,{'source_text':'Show the field.'},{},None,tmp_path,{})
    assert [c['steps'] for c in result['journeys']]==[c['steps'] for c in cases] and result['oracle_status']=='APPROVED'
    assert [c['case_id'] for c in result['journeys']]==['O1/O1','O2/O2']
    assert calls==['verification','verification','journey-review']

def test_large_plan_batches_review_without_omitting_source_obligations(monkeypatch,tmp_path):
    import app.services.journey_oracle as oracle
    obligations=[{'id':str(i),'verification':'USER_JOURNEY','routes':['/']} for i in range(13)]
    counts=[]
    def batch(spec,*args):
        counts.append(len(spec['obligations']))
        cases=[{'case_id':o['id'],'obligation_id':o['id'],'route':'/','source_quote':'Review design.','status':'MANUAL','reason':'Inspect source-required visual layout.'} for o in spec['obligations']]
        return {'journeys':cases,'oracle_review':{'cases':[{'case_id':c['case_id'],'decision':'APPROVE'} for c in cases]}}
    monkeypatch.setattr(oracle,'plan_batch',batch)
    result=oracle.plan_source_journeys({'obligations':obligations,'screens':[{'route':'/'}]},{'source_text':'Review design.'},{},None,tmp_path,{})
    assert counts==[1]*13 and {c['obligation_id'] for c in result['journeys']}=={str(i) for i in range(13)}
    assert len(result['oracle_review']['cases'])==13

def test_browser_batches_preserve_partial_failure_evidence(monkeypatch):
    import app.services.journey_validation as validation
    from types import SimpleNamespace
    calls=[]
    def post(url,json,**kwargs):
        calls.append(len(json['journeys']))
        if len(calls)==2:raise RuntimeError('Validator unavailable')
        return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'executed':True,'results':[{'obligation_id':c['obligation_id'],'status':'PASSED'} for c in json['journeys']]})
    monkeypatch.setattr(validation.httpx,'post',post)
    result=validation.execute_journeys({'journeys':[{'obligation_id':str(i)} for i in range(45)]},'pilot',[])
    assert calls==[20,20,5] and not result['executed'] and len(result['results'])==25
    assert result['errors']==['Validator unavailable']

def test_unexecuted_case_blocks_approval_even_when_other_case_passed():
    specification={'obligations':[{'id':'O1','kind':'UI','verification':'USER_JOURNEY','routes':['/'],'status':'NOT_TESTED'}]}
    report=verification_report(specification,{'status':'COMPLETE'},{}, {'executed':True,'results':[{'obligation_id':'O1','status':'PASSED'},{'obligation_id':'O1','status':'NOT_TESTED'}]})
    assert report['release_status']=='BLOCKED'

def test_preview_excludes_source_and_private_reports(tmp_path):
    source=tmp_path/'source';source.mkdir();output=tmp_path/'public'
    for name in ('index.html','mock-data.json','requirements.json','source.txt','validation-report.json'):(source/name).write_text('{}')
    copy_runtime(source,output)
    assert {p.name for p in output.iterdir()}=={'index.html','mock-data.json'}


def test_button_driven_state_change_is_not_forced_to_fill_an_input():
    plan=case([{'action':'click','selector':'#increment'}, {'action':'reload'},
        {'action':'expect_value','selector':'#quantity','value':'2'}],'STATE')
    validate_scenarios(plan)


def test_saved_state_cannot_silently_drop_entered_punctuation():
    steps=[{'action':'fill','selector':'#message','value':'Example.'},
           {'action':'expect_mock_state','path':[],'value':{'message':'Example'}}]
    with pytest.raises(ValueError,match='differs in punctuation'):validate_scenarios(case(steps,'SUCCESS'))


def test_record_state_can_be_proved_without_requiring_reset_form_to_keep_values():
    steps=[{'action':'fill','selector':'#name','value':'Sample'},
           {'action':'fill','selector':'#quantity','value':'20'},
           {'action':'click','selector':'#save'},
           {'action':'expect_mock_state','path':['records'],'value':[{'name':'Sample','quantity':20}]},
           {'action':'reload'},
           {'action':'expect_mock_state','path':['records'],'value':[{'name':'Sample','quantity':20}]}]
    validate_scenarios(case(steps,'STATE'))


def test_mock_state_with_wrong_value_does_not_prove_input_state():
    steps=[{'action':'fill','selector':'#name','value':'Sample'},
           {'action':'expect_mock_state','path':['records'],'value':[{'name':'Different'}]}]
    with pytest.raises(ValueError,match='actual value'):validate_scenarios(case(steps,'STATE'))


def test_case_review_uses_original_evidence_and_retains_gap():
    from app.services.journey_oracle import compile_case_reviews
    source='Store received records in browser mock state.'
    result=compile_case_reviews({'cases':[{'case_id':'save','issue_kind':'MISSING_PRECONDITION','reason':'Create this record before reloading','decision':'APPROVE'}]},
        [{'case_id':'save','source_quote':source}],source)
    assert result['cases'][0]['decision']=='REVISE'
    assert result['cases'][0]['reported_decision']=='APPROVE'
    assert result['cases'][0]['source_quote']==source


def test_case_review_cannot_use_another_case_as_its_source_reference():
    from app.services.journey_oracle import compile_case_reviews
    with pytest.raises(ValueError,match='this reviewed case'):
        compile_case_reviews({'cases':[{'case_id':'save','issue_kind':'SOURCE_OUTCOME','reason':'Wrong assertion','source_ref':'other'}]},
            [{'case_id':'save','source_quote':'Save the record.'}],'Save the record.')


def test_case_review_still_rejects_paraphrased_evidence():
    from app.services.journey_oracle import compile_case_reviews
    with pytest.raises(ValueError,match='verbatim'):
        compile_case_reviews({'cases':[{'case_id':'save','issue_kind':'SOURCE_OUTCOME','reason':'Wrong assertion','source_quote':'Save all the records.'}]},
            [{'case_id':'save','source_quote':'Save the record.'}],'Save the record.')
