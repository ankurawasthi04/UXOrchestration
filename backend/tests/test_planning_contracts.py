import copy
from types import SimpleNamespace
import pytest
from app.services.planning_contracts import compile_plan,normalize_screen,PlanningCheckpoints,PlanningContractError
from app.services.production_pipeline import build_specification,create_task_graph

CASES=[('Public portal','A.7','Users shall search publications.','/search','Search query'),('Inventory workspace','stock:receive','Users shall record received quantities.','/receipts','Quantity'),('Appointments','booking alpha','Users shall reserve an appointment.','/appointments','Appointment date')]


def fixture(identifier,quote,route='/',field='Value'):
    requirement={'id':identifier,'text':quote,'routes':[route],'kind':'UI','source_excerpts':[{'quote':quote,'start':0,'end':len(quote)}]}
    return {'source_text':quote,'source_inventory':{'requirements':{identifier:copy.deepcopy(requirement)}},'requirements':[requirement],
        'screens':[{'title':'Source task','route':route,'fields':[{'label':field,'type':'text','required':'Yes','validation':'Source-defined validation'}],'requirement_ids':[identifier]}],
        'semantic_interpretation':{'requirements':[{'id':identifier,'parts':[{'kind':'UI','description':quote,'source_quote':quote,'routes':[route]}]}]}}


@pytest.mark.parametrize('mode',['STANDARD','DBIM'])
@pytest.mark.parametrize('name,identifier,quote,route,field',CASES)
def test_different_domains_compile_into_source_driven_tasks(mode,name,identifier,quote,route,field):
    plan=fixture(identifier,quote,field=field)
    compiled=compile_plan(plan)
    spec=build_specification(compiled,mode,{'findings':[]})
    graph=create_task_graph(spec)
    assert spec['gate']=='READY'
    assert compiled['screens'][0]['fields']==[field]
    assert compiled['screens'][0]['field_specifications'][0]['required']=='Yes'
    screen_task=next(task for task in graph['tasks'] if task['capability']=='screen-implementation')
    assert screen_task['requirement_ids']==[identifier]
    assert len([t for t in graph['tasks'] if t['capability']=='screen-implementation'])==1
    assert bool([t for t in graph['tasks'] if t['capability']=='standards-review'])==(mode=='DBIM')
    assert plan['screens'][0]['fields'][0]['label']==field  # Input is unchanged.


def test_code_owned_ids_and_paths_survive_order_changes():
    plan=fixture('one','Users shall view records.')
    for route in ('/a-b','/a/b'):
        plan['screens'].append({'route':route,'title':route,'requirement_ids':['one']})
    first=compile_plan(plan)
    plan['screens'].reverse()
    second=compile_plan(plan)
    identities=lambda p:{s['route']:(s['screen_id'],s['path']) for s in p['screens']}
    assert identities(first)==identities(second)
    assert len({s['path'] for s in first['screens']})==3


@pytest.mark.parametrize('violation',['missing_requirement','invented_id','unmapped_ui','external_route','unrelated_quote','unknown_route'])
def test_compiler_rejects_gaps_without_reinterpreting_source(violation):
    plan=fixture('one','Users shall view records.')
    part=plan['semantic_interpretation']['requirements'][0]['parts'][0]
    if violation=='missing_requirement':plan['requirements']=[]
    elif violation=='invented_id':plan['screens'][0]['requirement_ids']=['invented']
    elif violation=='unmapped_ui':part['routes']=[]
    elif violation=='external_route':part['kind']='SERVICE'
    elif violation=='unrelated_quote':part['source_quote']='Unrelated text.'
    else:part['routes']=['/not-registered']
    with pytest.raises(PlanningContractError) as error:compile_plan(plan)
    assert error.value.issues and all(i.get('action') for i in error.value.issues)


def test_source_register_overrides_planner_paraphrases():
    plan=fixture('one','Users shall view records.')
    plan['requirements'][0]['text']='Paraphrased planner summary'
    assert compile_plan(plan)['requirements'][0]['text']=='Users shall view records.'


def test_checkpoint_reuse_invalidates_on_input_or_model_change(tmp_path):
    config=SimpleNamespace(model='model-a',provider='provider')
    first=PlanningCheckpoints(tmp_path,'SRS A',config)
    first.save('screen-plan',{'screens':[]})
    assert first.load('screen-plan')=={'screens':[]}
    assert PlanningCheckpoints(tmp_path,'SRS B',config).load('screen-plan') is None
    assert PlanningCheckpoints(tmp_path,'SRS A',SimpleNamespace(model='model-b',provider='provider')).load('screen-plan') is None
    path=first.root/'screen-plan.json'
    path.write_text('{bad json')
    assert first.load('screen-plan') is None


def test_unlabelled_structured_field_is_not_guessed():
    with pytest.raises(ValueError,match='no inferred labels'):normalize_screen({'fields':[{'type':'number'}]})


def test_generic_audience_labels_and_dynamic_routes_compile_without_losing_source_labels():
    plan=fixture('movies','Users can view a movie record.')
    plan['screens']=[
        {'title':'Catalogue','route':'/','audience':'citizens','requirement_ids':['movies']},
        {'title':'History','route':'/history','audience':'authenticated user','requirement_ids':['movies']},
        {'title':'Profile','route':'/profile','audience':'registered members','requirement_ids':['movies']},
        {'title':'Movie details','route':'/movies/-id','audience':'customer','requirement_ids':['movies']},
    ]
    plan['semantic_interpretation']['requirements'][0]['parts'][0]['routes']=['/movies/-id']
    compiled=compile_plan(plan)
    screens={screen['route']:screen for screen in compiled['screens']}
    assert '/movies/detail' in screens
    assert screens['/history']['audience']=='public'
    assert screens['/history']['audience_label']=='authenticated user'
    assert screens['/profile']['audience']=='public'
    assert screens['/movies/detail']['requirement_ids']==['movies']
    assert compiled['requirements'][0]['routes']==['/movies/detail']


@pytest.mark.parametrize(('raw','expected'),[
    ('/movies/{movie_id}','/movies/detail'),
    ('/movies/:movieId','/movies/detail'),
    ('/User_Profile','/user-profile'),
    ('/movies/-id/edit','/movies/detail/edit'),
])
def test_normalize_route_compiles_common_srs_route_notation(raw,expected):
    assert normalize_screen({'route':raw})['route']==expected


@pytest.mark.parametrize('raw',['/../admin','//evil.example/path','https://example.com/path','/route?query=1','/route\\admin'])
def test_route_normalization_does_not_sanitize_unsafe_route_inputs(raw):
    from app.services.planning_contracts import ROUTE
    normalized=normalize_screen({'route':raw})['route']
    assert not ROUTE.fullmatch(normalized)


@pytest.mark.parametrize('field,value',[('routes',None),('description',None)])
def test_malformed_obligations_return_actionable_contract_issues(field,value):
    plan=fixture('one','Users shall view records.')
    plan['semantic_interpretation']['requirements'][0]['parts'][0][field]=value
    with pytest.raises(PlanningContractError) as error:compile_plan(plan)
    assert error.value.issues[0]['action']


def test_checkpoint_endpoint_change_invalidates_cached_plan(tmp_path):
    a=SimpleNamespace(model='same-model',provider='compatible',api_base_url='https://provider-a.example')
    b=SimpleNamespace(model='same-model',provider='compatible',api_base_url='https://provider-b.example')
    PlanningCheckpoints(tmp_path,'source',a).save('screen-plan',{'screens':[]})
    assert PlanningCheckpoints(tmp_path,'source',b).load('screen-plan') is None
