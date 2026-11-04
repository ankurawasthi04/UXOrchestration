import copy
import json
import pytest
from app.services import journey_setup as setup


def test_setup_repair_preserves_outcomes_and_unrelated_cases(monkeypatch,tmp_path):
    original={'schema_version':2,'journeys':[{'case_id':'O/view','obligation_id':'O','route':'/records','status':'AUTOMATED','steps':[{'action':'expect_text','selector':'#record','value':'Example','expected_behavior':'Show record'}]},
        {'case_id':'other','route':'/','status':'MANUAL','reason':'Review'}]}
    snapshot=copy.deepcopy(original)
    def checked(config,stage,payload,validate,*args,**kwargs):
        assert stage=='prerequisite-planning'
        result={'setup':{'route':'/create','source_quote':'Create a record.', 'steps':[{'action':'fill','selector':'#name','value':'Example'}, {'action':'click','selector':'#save'}, {'action':'expect_url','value':'records.html','expected_behavior':'Navigate to record'}]}}
        validate(result);return result
    monkeypatch.setattr(setup,'checked_request',checked)
    updated=setup.add_missing_setup(original,ValueError('Case O/view: the asserted mock collection starts empty.'),'Create a record.',{}, {},None,tmp_path,{})
    assert original==snapshot
    assert updated['journeys'][0]['steps'][-1]==original['journeys'][0]['steps'][0]
    assert updated['journeys'][0]['route']=='/create'
    assert updated['journeys'][1]==original['journeys'][1]


def test_unrelated_validation_error_never_triggers_paid_setup(monkeypatch,tmp_path):
    monkeypatch.setattr(setup,'checked_request',lambda *a,**k:pytest.fail('Should not request a model'))
    with pytest.raises(ValueError,match='wrong source'):
        setup.add_missing_setup({},ValueError('wrong source'),'',{}, {},None,tmp_path,{})


def test_existing_creation_steps_are_bound_without_duplicate_setup(monkeypatch,tmp_path):
    monkeypatch.setattr(setup,'checked_request',lambda *a,**k:pytest.fail('Existing source steps need no extra model call'))
    steps=[{'action':'fill','selector':'#name','value':'Example'},{'action':'click','selector':'#save'}, {'action':'expect_url','value':'records.html'}, {'action':'expect_text','selector':'#record','value':'Example'}]
    plan={'journeys':[{'case_id':'O/view','route':'/records','steps':steps}]}
    forms={'/create':[{'fields':[{'selector':'#name'}],'buttons':['#save']}],'/records':[]}
    result=setup.add_missing_setup(plan,ValueError('Case O/view: the asserted mock collection starts empty.'),'',forms,{},None,tmp_path,{})
    assert result['journeys'][0]['route']=='/create'
    assert result['journeys'][0]['steps']==steps
    assert plan['journeys'][0]['route']=='/records'


def test_wrong_creation_route_is_repaired_before_setup_is_cached(monkeypatch,tmp_path):
    source='Create a record. Show records.'
    case={'case_id':'O/view','obligation_id':'O','route':'/records','status':'AUTOMATED','scenario':'NAVIGATION','source_quote':'Show records.',
          'steps':[{'action':'expect_mock_state','path':['collections','records'],'value':{'name':'Example'},'expected_behavior':'Show records.'}]}
    files={'pages.json':json.dumps({'pages':[{'route':'/create','path':'create.html'},{'route':'/records','path':'records.html'}]}),
           'create.html':'<form><input id="name" required><button id="save">Save</button></form>', 'records.html':'<p id="records">Records</p>',
           'mock-data.json':'{"collections":{"records":[]}}'}
    spec={'screens':[{'route':'/create','path':'create.html'},{'route':'/records','path':'records.html'}],
          'obligations':[{'id':'O','verification':'USER_JOURNEY','routes':['/records']}]}
    steps=[{'action':'fill','selector':'#name','value':'Example'},{'action':'click','selector':'#save'},
           {'action':'click','selector':'a[href="records.html"]'}, {'action':'expect_url','value':'records.html','expected_behavior':'Show records.'}]
    replies=iter([{'setup':{'route':route,'source_quote':'Create a record.','steps':steps}} for route in ('/records','/create')]);calls=[]
    def request(*args,**kwargs):
        calls.append(1);return json.dumps(next(replies)),{}
    monkeypatch.setattr('app.services.production_pipeline._provider_request',request)
    compiled=setup.add_missing_setup({'journeys':[case]},ValueError('Case O/view: the asserted mock collection starts empty.'),source,{},files,None,tmp_path,{},specification=spec)
    assert len(calls)==2
    assert compiled['journeys'][0]['route']=='/create'
    assert compiled['journeys'][0]['steps'][-1]==case['steps'][0]
