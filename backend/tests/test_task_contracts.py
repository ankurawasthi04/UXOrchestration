import json
import pytest
from app.services.task_contracts import screen_task_contract,review_screen_artifacts
from app.services import production_pipeline as p


def specification():
    return {'fingerprint':'source','gate':'READY','mode':'STANDARD','screens':[{'route':'/','fields':['Name'],'controls':['Save'],'requirement_ids':['R1']}],
        'obligations':[{'id':'R1:UI','requirement_id':'R1','kind':'UI','routes':['/'],'description':'Save the entered name.','source_reference':{'quote':'Save the entered name.'}}]}


def test_tasks_have_source_contracts_and_independent_review_dependencies():
    spec=specification();graph=p.create_task_graph(spec)
    implementation=next(t for t in graph['tasks'] if t['capability']=='screen-implementation')
    reviewer=next(t for t in graph['tasks'] if t['capability']=='artifact-review')
    integration=next(t for t in graph['tasks'] if t['capability']=='integration')
    assert implementation['task_contract']['criteria'][0]['requirement_id']=='R1'
    assert reviewer['agent_id']!=implementation['agent_id']
    assert reviewer['depends_on']==[implementation['id']]
    assert integration['depends_on']==[reviewer['id']]
    with pytest.raises(ValueError,match='independent artifact reviews'):p.record_task(graph,'integration','ACCEPTED')
    p.record_task(graph,'artifact-review','ACCEPTED','/',evidence='Reviewed source and code')
    p.record_task(graph,'integration','ACCEPTED')


def test_artifact_review_cannot_approve_missing_or_failed_criteria(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    bad={'decision':'APPROVE','checks':[{'criterion_id':c['id'],'status':'GAP','reason':'Missing handler'} for c in task['criteria']]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(bad),{}))
    result=review_screen_artifacts(task,{}, {},{},None,tmp_path,{})
    assert result['decision']=='REVISE'
    assert result['reported_decision']=='APPROVE'


def test_artifact_review_returns_specific_source_gap_without_accepting_it(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    reply={'decision':'REVISE','checks':[{'criterion_id':c['id'],'status':'GAP','reason':'Persist the entered name in shared mock state.'} for c in task['criteria']]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(reply),{}))
    assert review_screen_artifacts(task,{}, {},{},None,tmp_path,{})['decision']=='REVISE'


def test_artifact_review_missing_criterion_is_still_rejected(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    reply={'checks':[]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(reply),{}))
    with pytest.raises(ValueError):review_screen_artifacts(task,{}, {},{},None,tmp_path,{})


def test_artifact_review_summary_is_derived_from_complete_checks(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    reply={'decision':'REVISE','checks':[{'criterion_id':c['id'],'status':'SUPPORTED','reason':'Source interaction and handler are present.'} for c in task['criteria']]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(reply),{}))
    result=review_screen_artifacts(task,{}, {},{},None,tmp_path,{})
    assert result['decision']=='APPROVE'
    assert result['reported_decision']=='REVISE'


def test_artifact_review_receives_fixed_review_role_guidance(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    task['reviewer_guidance']='Report only source-grounded code gaps.'
    captured={}
    def checked(config,stage,payload,validate,*args,**kwargs):
        captured.update(payload)
        result={'checks':[{'criterion_id':c['id'],'status':'SUPPORTED','reason':'The source behavior is present in this candidate.'} for c in payload['task_contract']['criteria']]}
        validate(result)
        return result
    monkeypatch.setattr(p,'checked_request',checked)
    result=review_screen_artifacts(task,{}, {},{},None,tmp_path,{})
    assert result['decision']=='APPROVE'
    assert captured['reviewer_role_guidance']==task['reviewer_guidance']


def test_incomplete_review_is_split_until_each_criterion_is_checked(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    calls=[]
    def checked(configuration,stage,payload,validate,*args,**kwargs):
        criteria=payload['task_contract']['criteria'];calls.append(len(criteria))
        if len(criteria)>1:raise ValueError('artifact-review agent failed validation: omitted criteria')
        result={'check':{'status':'GAP' if criteria[0]['id']=='R1:UI' else 'SUPPORTED','reason':'Specific code evidence'}}
        validate(result);return result
    monkeypatch.setattr(p,'checked_request',checked)
    result=review_screen_artifacts(task,{},{},{},None,tmp_path,{})
    assert len(result['checks'])==len(task['criteria']) and result['decision']=='REVISE'
    assert calls.count(1)==len(task['criteria'])


def test_external_evidence_does_not_force_backend_code_or_disappear(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    for criterion in task['criteria']:criterion['review_scope']='SHARED_CONSTRAINT'
    reply={'checks':[{'criterion_id':c['id'],'status':'MANUAL_REVIEW','reason':'Shared or external evidence must be reviewed separately; not certified.'} for c in task['criteria']]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(reply),{}))
    result=review_screen_artifacts(task,{},{},{},None,tmp_path,{})
    assert result['decision']=='APPROVE'
    assert all(c['status']=='MANUAL_REVIEW' for c in result['checks'])


def test_manual_review_cannot_hide_missing_screen_behavior(monkeypatch,tmp_path):
    task=screen_task_contract(specification()['screens'][0],specification())
    task['criteria']=task['criteria'][:1]
    reply={'checks':[{'criterion_id':c['id'],'status':'MANUAL_REVIEW','reason':'Deferred'} for c in task['criteria']]}
    monkeypatch.setattr(p,'_provider_request',lambda *args,**kwargs:(json.dumps(reply),{}))
    with pytest.raises(ValueError,match='Required screen behavior'):
        review_screen_artifacts(task,{},{},{},None,tmp_path,{})
