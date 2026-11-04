import copy
import json
import pytest
from app.services import srs_contract


def test_distinct_tasks_with_same_route_are_not_silently_merged():
    screens=[{'route':'/catalogue','title':'Catalogue','fields':['Name']},
             {'route':'/catalogue','title':'Directory','fields':['Contact']}]
    original=copy.deepcopy(screens)
    with pytest.raises(ValueError,match='Conflicting route') as error:
        srs_contract.validate_reconciled_screens(screens)
    assert 'Catalogue' in str(error.value) and 'Directory' in str(error.value)
    assert screens==original


def test_exact_duplicate_is_removed_without_losing_requirements():
    screen={'route':'/','title':'Catalogue','requirement_ids':['REQ-1','REQ-2']}
    assert srs_contract.validate_reconciled_screens([screen,copy.deepcopy(screen)])==[screen]


@pytest.mark.parametrize('title',[None,'','   '])
def test_missing_title_has_route_specific_error(title):
    with pytest.raises(ValueError,match='at /directory needs'):
        srs_contract.validate_reconciled_screens([{'route':'/directory','title':title}])


def test_route_conflict_is_repaired_before_omitted_requirement_batches(tmp_path,monkeypatch):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    requirements=[{'id':'REQ-1','text':'Show catalogue','kind':'UI','routes':['/']},
                  {'id':'REQ-2','text':'Show directory','kind':'UI','routes':['/directory']}]
    initial={'screens':[{'route':'/','title':'Catalogue'},{'route':'/directory','title':'Directory'}],
             'requirements':requirements}
    bad={'screens':[{'route':'/','title':'Catalogue'},{'route':'/','title':'Directory'}],
         'requirements':[requirements[0]]}
    calls=[]
    def provider(configuration,messages,*args,**kwargs):
        calls.append(messages)
        return json.dumps([initial,bad,initial][len(calls)-1]),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    progress=[]
    result=srs_contract.build_contract('REQ-1 Show catalogue\nREQ-2 Show directory',None,progress.append)
    assert {s['route'] for s in result['screens']}=={'/','/directory'}
    assert {r['id'] for r in result['requirements']}=={'REQ-1','REQ-2'}
    assert not any('omitted source requirements' in p for p in progress)
    assert 'Conflicting route' in calls[-1][-1]['content']


def test_missing_entry_route_is_repaired_before_mapping_batches(tmp_path,monkeypatch):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    initial={'screens':[{'route':'/catalogue','title':'Catalogue','requirement_ids':['REQ-1']},{'route':'/directory','title':'Directory','requirement_ids':['REQ-2']}],
             'requirements':[{'id':'REQ-1','text':'Show catalogue','kind':'UI','routes':['/catalogue']},
                             {'id':'REQ-2','text':'Show directory','kind':'UI','routes':['/directory']}]}
    invalid=copy.deepcopy(initial);invalid['requirements']=[]
    repaired=copy.deepcopy(initial)
    repaired['screens'][0]['route']='/'
    repaired['requirements'][0]['routes']=['/']
    calls=[]
    def provider(configuration,messages,*args,**kwargs):
        calls.append(messages)
        return json.dumps([initial,invalid,repaired][len(calls)-1]),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    progress=[]
    result=srs_contract.build_contract('REQ-1 Show catalogue\nREQ-2 Show directory',None,progress.append)
    assert {s['route'] for s in result['screens']}=={'/','/directory'}
    assert next(r for r in result['requirements'] if r['id']=='REQ-1')['routes']==['/']
    assert not any('omitted source requirements' in p for p in progress)
    assert len(calls)==2  # Entry compilation needs no additional paid model call.


def test_entry_restores_prior_source_linked_root_without_dropping_current_tasks():
    root={'route':'/','title':'Booking list','requirement_ids':['REQ-1'],'fields':['Reference']}
    audited={'screens':[{'route':'/edit','title':'Edit booking','requirement_ids':['REQ-2']}],'requirements':[]}
    srs_contract.establish_entry_route(audited,{'REQ-1':{'text':'List bookings'},'REQ-2':{'text':'Edit booking'}},[root])
    assert {s['route'] for s in audited['screens']}=={'/','/edit'}
    assert audited['screens'][1]['fields']==['Reference']


def test_entry_compilation_updates_mappings_without_inventing_content():
    audited={'screens':[{'route':'/edit','title':'Edit','requirement_ids':['REQ-2'],'audience':'staff'},
                        {'route':'/records','title':'Records','requirement_ids':['REQ-1'],'fields':['Name']}],
             'requirements':[{'id':'REQ-1','kind':'UI','routes':['/records']}]}
    srs_contract.establish_entry_route(audited,{'REQ-1':{'text':'List records'},'REQ-2':{'text':'Edit records'}},[])
    assert audited['screens'][1]['route']=='/' and audited['screens'][1]['fields']==['Name']
    assert audited['requirements'][0]['routes']==['/']
    assert audited['route_aliases']=={'/records':'/'}


def test_unlinked_screen_cannot_be_promoted_to_entry():
    with pytest.raises(ValueError,match='no public screen is linked'):
        srs_contract.establish_entry_route({'screens':[{'route':'/made-up','title':'Unknown'}],'requirements':[]},{'REQ-1':{'text':'Required task'}},[])


def test_targeted_mapping_retains_valid_ids_and_repairs_only_unknown_route(monkeypatch):
    requirements={'REQ-1':{'id':'REQ-1','text':'Display records'},
                  'REQ-2':{'id':'REQ-2','text':'Authorised users configure menus'}}
    audited={'screens':[{'route':'/','title':'Records'},{'route':'/editor','title':'Administration'}],'requirements':[]}
    calls=[]
    def provider(configuration,messages,*args,**kwargs):
        calls.append(messages)
        if len(calls)==1:
            return json.dumps({'mappings':[{'id':'REQ-1','kind':'UI','screen_ids':['screen_0']},
                                         {'id':'REQ-2','kind':'UI','routes':['/invented']}]}),{}
        payload=json.loads(messages[-1]['content'])
        assert [r['id'] for r in payload['requirements']]==['REQ-2']
        assert payload['accepted_mappings']==[{'id':'REQ-1','kind':'UI','routes':['/']}]
        return json.dumps({'mappings':[{'id':'REQ-2','kind':'UI','screen_ids':['screen_1']}]}),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    srs_contract.reconcile_missing_requirements(audited,requirements,None,{},semantic=True)
    assert audited['requirements']==[{'id':'REQ-1','kind':'UI','routes':['/']},{'id':'REQ-2','kind':'UI','routes':['/editor']}]
    assert len(calls)==2


def test_unknown_screen_id_is_never_treated_as_a_route(monkeypatch):
    monkeypatch.setattr(srs_contract,'_provider_request',lambda *a,**k:(json.dumps({'mappings':[{'id':'REQ-1','kind':'UI','screen_ids':['made-up']}]}),{}))
    audited={'screens':[{'route':'/','title':'Records'}],'requirements':[]}
    with pytest.raises(ValueError,match='Unknown registered screen_id'):
        srs_contract.reconcile_missing_requirements(audited,{'REQ-1':{'id':'REQ-1','text':'Display records'}},None,{},semantic=True)
    assert audited['requirements']==[]


def test_omitted_source_linked_chunk_screen_is_restored_with_all_tasks(monkeypatch):
    candidate={'route':'/editor','title':'Content editor','audience':'staff',
               'sections':['Records'],'fields':['Title'],'controls':['Save'],
               'interactions':['Save records'],'states':['Invalid title'],'requirement_ids':['REQ-2']}
    requirements={'REQ-2':{'id':'REQ-2','text':'Staff edit records','routes':['/editor']}}
    audited={'screens':[{'route':'/','title':'Records'}],'requirements':[]}
    calls=[]
    def provider(config,messages,*args,**kwargs):
        calls.append(messages)
        assert json.loads(messages[-1]['content'])['source_screen_candidates']==[candidate]
        return json.dumps({'mappings':[{'id':'REQ-2','kind':'UI','routes':['/editor']}]}),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    srs_contract.reconcile_missing_requirements(audited,requirements,None,{},semantic=True,candidate_screens=[candidate])
    assert audited['screens'][1]=={**candidate,'recovered_from_chunk_plan':True}
    assert audited['requirements'][0]['routes']==['/editor']
    assert len(calls)==1


def test_unlinked_candidate_cannot_make_an_invented_route_valid(monkeypatch):
    candidate={'route':'/editor','title':'Editor','requirement_ids':['REQ-1']}
    monkeypatch.setattr(srs_contract,'_provider_request',lambda *a,**k:(json.dumps({'mappings':[{'id':'REQ-1','kind':'UI','routes':['/editor']}]}),{}))
    audited={'screens':[{'route':'/','title':'Records'}],'requirements':[]}
    with pytest.raises(ValueError,match='unknown routes'):
        srs_contract.reconcile_missing_requirements(audited,{'REQ-1':{'id':'REQ-1','text':'Display records','routes':['/']}},None,{},semantic=True,candidate_screens=[candidate])
    assert len(audited['screens'])==1 and audited['requirements']==[]


def test_targeted_failure_does_not_restart_full_plan(tmp_path,monkeypatch):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    initial={'screens':[{'route':'/','title':'Records','requirement_ids':['REQ-1']}],
             'requirements':[{'id':'REQ-1','text':'List records','kind':'UI','routes':['/']},
                             {'id':'REQ-2','text':'Edit records','kind':'UI','routes':[]}]}
    audit={'screens':initial['screens'],'requirements':[initial['requirements'][0]]}
    calls=[]
    def provider(config,messages,*args,**kwargs):
        calls.append(messages)
        output=initial if len(calls)==1 else audit if len(calls)==2 else {'mappings':[{'id':'REQ-2','kind':'UI','routes':['/invented']}]}
        return json.dumps(output),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    with pytest.raises(ValueError,match='unknown routes'):
        srs_contract.build_contract('REQ-1 List records\nREQ-2 Edit records',None)
    assert len(calls)==5  # Chunk + full plan + 3 targeted attempts, no second full plan.


def test_present_mapping_recovers_omitted_source_screen_without_model_call(monkeypatch):
    candidate={'route':'/start','title':'Start','requirement_ids':['REQ-1'],'fields':['Query']}
    audited={'screens':[{'route':'/','title':'Records'}],
             'requirements':[{'id':'REQ-1','kind':'UI','routes':['/start']}]}
    def forbidden(*a,**k):raise AssertionError('Valid source-linked recovery needs no model request')
    monkeypatch.setattr(srs_contract,'_provider_request',forbidden)
    srs_contract.reconcile_missing_requirements(audited,{'REQ-1':{'id':'REQ-1','text':'Search on start screen','routes':['/start']}},None,{},semantic=True,candidate_screens=[candidate])
    assert audited['requirements'][0]['routes']==['/start']
    assert audited['screens'][1]['fields']==['Query']


def test_present_invalid_mapping_is_repaired_while_valid_mapping_is_retained(monkeypatch):
    audited={'screens':[{'route':'/','title':'Records'}],
             'requirements':[{'id':'REQ-1','kind':'UI','routes':['/']},{'id':'REQ-2','kind':'UI','routes':['/missing']}]}
    def provider(config,messages,*a,**k):
        payload=json.loads(messages[-1]['content'])
        assert [r['id'] for r in payload['requirements']]==['REQ-2']
        assert payload['rejected_existing_mappings'][0]['routes']==['/missing']
        return json.dumps({'mappings':[{'id':'REQ-2','kind':'UI','screen_ids':['screen_0']}]}),{}
    monkeypatch.setattr(srs_contract,'_provider_request',provider)
    requirements={i:{'id':i,'text':'Display records','routes':['/']} for i in ('REQ-1','REQ-2')}
    srs_contract.reconcile_missing_requirements(audited,requirements,None,{},semantic=True)
    assert audited['requirements']==[{'id':'REQ-1','kind':'UI','routes':['/']},{'id':'REQ-2','kind':'UI','routes':['/']}]
