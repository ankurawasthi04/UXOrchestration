import copy
import pytest
from app.services.journey_compiler import compile_journeys,merge_targeted_cases


def recipe_plan():
    return {'schema_version':2,'setup_library':[{'setup_id':'create','route':'/create','source_quote':'Users can create a record.',
        'steps':[{'action':'fill','selector':'#name','value':'Example'},{'action':'click','selector':'#save'}]}],
        'journeys':[{'case_id':'view','obligation_id':'O1','status':'AUTOMATED','route':'/records','setup_id':'create',
            'steps':[{'action':'expect_url','value':'records.html'},{'action':'expect_text','selector':'#record','value':'Example'}]},
            {'case_id':'delete','obligation_id':'O2','status':'AUTOMATED','route':'/records','setup_id':'create',
            'steps':[{'action':'click','selector':'#delete'},{'action':'expect_hidden','selector':'#record'}]}]}


def test_each_case_gets_independent_source_backed_setup():
    original=recipe_plan();snapshot=copy.deepcopy(original)
    compiled=compile_journeys(original,'Users can create a record. Users can view and delete records.')
    assert original==snapshot
    first,second=compiled['journeys']
    assert first['route']==second['route']=='/create'
    assert first['outcome_route']=='/records' and len(first['steps'])==4
    first['steps'][0]['value']='Changed'
    assert second['steps'][0]['value']=='Example'
    assert second['setup_evidence']['source_quote']=='Users can create a record.'


def test_invented_setup_source_rejected():
    with pytest.raises(ValueError,match='verbatim'):compile_journeys(recipe_plan(),'Different source.')


def test_unknown_setup_rejected():
    plan=recipe_plan();plan['journeys'][0]['setup_id']='unknown'
    with pytest.raises(ValueError,match='known setup_id'):compile_journeys(plan,'Users can create a record.')


def test_detail_route_preserves_record_parameters_separately():
    plan={'journeys':[{'route':'/detail?record_id=R-001&name=A%26B','steps':[]}]}
    compiled=compile_journeys(plan,'')
    assert compiled['journeys'][0]['route']=='/detail'
    assert compiled['journeys'][0]['query']=={'record_id':'R-001','name':'A&B'}
    assert plan['journeys'][0]['route'].endswith('A%26B')


def test_source_reference_resolves_only_linked_verbatim_evidence():
    from app.services.journey_oracle import bind_linked_source_evidence
    plan={'journeys':[{'obligation_id':'O','source_ref':'O/source/0'}]}
    bind_linked_source_evidence(plan,{'O':['Show the record.']},'Show the record.')
    assert plan['journeys'][0]['source_quote']=='Show the record.'
    plan['journeys'][0]['source_ref']='OTHER/source/0'
    with pytest.raises(ValueError,match='linked'):
        bind_linked_source_evidence(plan,{'O':['Show the record.']},'Show the record.')


@pytest.mark.parametrize('route',['https://example.com/detail','//example.com/detail','/detail#fragment','/detail?id=1&id=2'])
def test_unsafe_or_ambiguous_detail_context_rejected(route):
    with pytest.raises(ValueError):compile_journeys({'journeys':[{'route':route}]},'')


def test_setup_does_not_send_outcome_record_query_to_creation_page():
    plan=recipe_plan();plan['journeys'][0]['query']={'id':'record'}
    result=compile_journeys(plan,'Users can create a record.')
    assert 'query' not in result['journeys'][0]
    assert result['journeys'][0]['outcome_query']=={'id':'record'}


def test_setup_assertions_cannot_replace_target_outcome():
    plan=recipe_plan();plan['journeys'][0]['steps']=[{'action':'click','selector':'#open'}]
    with pytest.raises(ValueError,match='own outcome'):compile_journeys(plan,'Users can create a record.')


def test_targeted_repair_preserves_accepted_cases():
    previous={'journeys':[{'case_id':'accepted','obligation_id':'O1','steps':[{'action':'expect_text','value':'required'}]},
                          {'case_id':'rejected','obligation_id':'O2','steps':[]}]}
    replacement={'journeys':[{'case_id':'rejected','obligation_id':'O2','steps':[{'action':'expect_visible','selector':'#outcome'}]}]}
    result=merge_targeted_cases(previous,replacement,{'rejected'})
    assert result['journeys'][0]==previous['journeys'][0]
    assert result['journeys'][1]==replacement['journeys'][0]
    result['journeys'][0]['steps'][0]['value']='changed'
    assert previous['journeys'][0]['steps'][0]['value']=='required'
    with pytest.raises(ValueError,match='exactly once'):merge_targeted_cases(previous,{'journeys':[]},{'rejected'})
    replacement['journeys'][0]['obligation_id']='O1'
    with pytest.raises(ValueError,match='source obligation'):merge_targeted_cases(previous,replacement,{'rejected'})


def test_source_review_repairs_only_rejected_cases(monkeypatch,tmp_path):
    from app.services.journey_oracle import plan_batch
    source='Show the required result.'
    obligations=[{'id':key,'verification':'USER_JOURNEY','routes':['/'],'description':source,'source_reference':{}} for key in ('O1','O2')]
    spec={'screens':[{'route':'/'}],'obligations':obligations}
    cases=[{'case_id':'c'+str(i),'obligation_id':key,'route':'/','source_quote':source,'status':'AUTOMATED','scenario':'NAVIGATION',
            'steps':[{'action':'expect_text','selector':'#result','value':'required','expected_behavior':source}]} for i,key in enumerate(('O1','O2'),1)]
    stages=[];reviews=[]
    def checked(config,stage,payload,validate,*args,**kwargs):
        stages.append(stage)
        if stage=='verification':
            if len(stages)==1:result={'schema_version':2,'journeys':copy.deepcopy(cases)}
            else:
                assert [o['id'] for o in payload['obligations']]==['O2']
                result={'schema_version':2,'journeys':[copy.deepcopy(cases[1])]}
        else:
            ids=[c['case_id'] for c in payload['test_plan']['journeys']];reviews.append(ids)
            result={'cases':[{'case_id':key,'decision':'REVISE' if len(reviews)==1 and key.startswith('O2/') else 'APPROVE',
                'issue_kind':'SOURCE_OUTCOME' if len(reviews)==1 and key.startswith('O2/') else 'NONE','source_quote':source,'reason':'Source outcome review'} for key in ids]}
        validate(result);return result
    monkeypatch.setattr('app.services.journey_oracle.checked_request',checked)
    result=plan_batch(spec,{'source_text':source},{},None,tmp_path,{})
    assert result['oracle_status']=='APPROVED'
    assert reviews==[['O1/c1','O2/c2'],['O2/c2']]
    assert len(result['oracle_review']['cases'])==2
    assert result['journeys'][0]['steps']==cases[0]['steps']


def test_saved_input_references_preserve_punctuation_and_numeric_types():
    plan={'journeys':[{'route':'/','steps':[{'action':'fill','control_id':'message','value':'Example.'},
        {'action':'fill','selector':'#quantity','value':'50'},
        {'action':'expect_mock_state','value':{'message':{'$input_value':'message'},'quantity':{'$input_value':'#quantity','as':'number'}}}]}]}
    compiled=compile_journeys(plan,'')
    assert compiled['journeys'][0]['steps'][-1]['value']=={'message':'Example.','quantity':50}
    assert plan['journeys'][0]['steps'][-1]['value']['message']=={'$input_value':'message'}


def test_input_reference_cannot_read_a_different_case():
    plan={'journeys':[{'route':'/','steps':[{'action':'expect_mock_state','value':{'$input_value':'unknown'}}]}]}
    with pytest.raises(ValueError,match='previously entered'):compile_journeys(plan,'')
