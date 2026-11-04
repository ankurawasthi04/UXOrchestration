import copy
import pytest
from app.services.agent_workflow import sync_workflow,transition_task
from app.services.production_pipeline import create_task_graph,record_task


@pytest.mark.parametrize('mode',['STANDARD','DBIM'])
@pytest.mark.parametrize('count',[1,5,17])
def test_dynamic_workers_scale_with_source_screens(mode,count):
    spec={'mode':mode,'gate':'READY','fingerprint':'test','screens':[{'route':'/' if i==0 else '/page-'+str(i),'title':'Task '+str(i),'requirement_ids':['REQ-'+str(i)]} for i in range(count)],'obligations':[]}
    graph=create_task_graph(spec)
    assert len([t for t in graph['tasks'] if t['capability']=='screen-implementation'])==count
    assert len([t for t in graph['tasks'] if t['capability']=='artifact-review'])==count
    assert all(t.get('parent_agent') for t in graph['tasks'])
    state={'ui_mode':mode,'task_graph':graph}
    workflow=sync_workflow(state,'generate_application','GENERATING','Generation started')
    assert len(workflow['roles'])==10
    inactive='standard-ui' if mode=='DBIM' else 'dbim-ui'
    assert next(r for r in workflow['roles'] if r['id']==inactive)['status']=='NOT_APPLICABLE'


def test_task_history_preserves_rejected_candidate_and_correction_attempt():
    task={'id':'screen','capability':'screen-implementation','status':'PENDING','attempts':0,'evidence':[]}
    graph={'tasks':[task]}
    record_task(graph,'screen-implementation','RUNNING')
    record_task(graph,'screen-implementation','NEEDS_CORRECTION',evidence='Required field missing')
    record_task(graph,'screen-implementation','RUNNING')
    record_task(graph,'screen-implementation','ACCEPTED',evidence='Corrected field reviewed')
    state={'ui_mode':'STANDARD','task_graph':graph}
    first=sync_workflow(state,'generate_screen','GENERATING','Screen checked')
    task_events=[e for e in first['events'] if e.get('task_id')=='screen']
    assert [e['status'] for e in task_events]==['RUNNING','NEEDS_CORRECTION','RUNNING','ACCEPTED']
    assert task['attempts']==2
    sync_workflow(state,'preview_ready','RENDERING','Preview ready')
    assert len([e for e in first['events'] if e.get('task_id')=='screen'])==4


def test_feedback_adds_cycle_and_failed_worker_without_erasing_generation():
    state={'ui_mode':'STANDARD','feedback_update':{'id':'change-1'}}
    sync_workflow(state,'final_approval','WAITING_FOR_APPROVAL','Review ready')
    original=copy.deepcopy(state['agent_workflow']['events'])
    sync_workflow(state,'feedback_start','CORRECTING','Feedback started')
    sync_workflow(state,'feedback_failed','WAITING_FOR_APPROVAL','Previous output preserved')
    assert state['agent_workflow']['events'][:len(original)]==original
    assert [c['kind'] for c in state['agent_workflow']['cycles']]==['GENERATION','FEEDBACK']
    assert state['task_graph']['tasks'][0]['status']=='FAILED'
    assert next(r for r in state['agent_workflow']['roles'] if r['id']=='correction')['status']=='FAILED'


def test_failure_marks_only_running_workers_not_pending_work_as_executed():
    state={'ui_mode':'STANDARD','task_graph':{'tasks':[{'id':'a','capability':'mock-data','status':'RUNNING'}, {'id':'b','capability':'screen-implementation','status':'PENDING'}]}}
    sync_workflow(state,'generate_application','GENERATING','Starting')
    sync_workflow(state,'fail_run','FAILED','Failure')
    assert [t['status'] for t in state['task_graph']['tasks']]==['FAILED','PENDING']

def test_cached_requirements_are_visible_before_planner():
    state={'ui_mode':'DBIM'}
    sync_workflow(state,'source_inventory','ANALYZING_REQUIREMENTS','Registering source requirements')
    sync_workflow(state,'source_inventory','ANALYZING_REQUIREMENTS','Cached result reused: specification-review agent; validated against current task inputs')
    sync_workflow(state,'screen_contract','ANALYZING_REQUIREMENTS','Reconciling screens')
    assert [e['role'] for e in state['agent_workflow']['events']]==['requirements','review','planner']
    assert next(r for r in state['agent_workflow']['roles'] if r['id']=='requirements')['status']=='PRODUCED'
    assert next(r for r in state['agent_workflow']['roles'] if r['id']=='review')['status']=='CACHED'


def test_checked_request_records_validated_cache_reuse(tmp_path):
    import json
    from types import SimpleNamespace
    from app.services.production_pipeline import checked_request,fingerprint,VERSION
    from app.services.model_routing import routing_fingerprint
    config=SimpleNamespace(model='test',provider='test')
    payload={'output_contract':'Return JSON'}
    key=fingerprint({'version':VERSION,'stage':'specification-review','payload':payload,'routing':routing_fingerprint(config)})
    (tmp_path/(key+'.json')).write_text(json.dumps({'ok':True}))
    messages=[]
    result=checked_request(config,'specification-review',payload,lambda value: value['ok'],tmp_path,{},messages.append)
    assert result=={'ok':True}
    assert messages==['Cached result reused: specification-review agent; validated against current task inputs']

def test_route_repair_activity_uses_correction_and_planner_roles():
    state={'ui_mode':'STANDARD'}
    sync_workflow(state,'source_interpretation','ANALYZING_REQUIREMENTS','Repairing screen plan for 1 unmapped UI obligations; independent source review follows')
    sync_workflow(state,'source_interpretation','ANALYZING_REQUIREMENTS','Running route-planning agent')
    assert [e['role'] for e in state['agent_workflow']['events']]==['correction','planner']

def test_same_status_workflow_updates_mark_json_changed(monkeypatch):
    from sqlalchemy import inspect
    from sqlalchemy.orm.attributes import set_committed_value
    from app.models import Run,RunStatus
    from app.services import workflow as service
    state={'ui_mode':'STANDARD'}
    sync_workflow(state,'source_inventory','ANALYZING_REQUIREMENTS','First event')
    run=Run(state=dict(state),status=RunStatus.ANALYZING_REQUIREMENTS)
    set_committed_value(run,'state',dict(state))
    session=type('Session',(),{'add':lambda self,item:None,'commit':lambda self:None})()
    monkeypatch.setattr(service,'checkpoint',lambda *a:None)
    service._persist(run,state,RunStatus.ANALYZING_REQUIREMENTS,'source_inventory','Second event',session)
    assert inspect(run).attrs.state.history.has_changes()
    assert len(run.state['agent_workflow']['events'])==2


def test_model_activity_is_not_duplicated_as_a_dynamic_worker():
    from app.services.agent_workflow import sync_workflow
    state={'ui_mode':'DBIM'}
    workflow=sync_workflow(state,'source_interpretation','PLANNING','Running route-planning agent')
    event=workflow['events'][0]
    assert event['kind']=='MODEL_REQUEST' and event['capability']=='route-planning'
    assert event['activity_status']=='RUNNING' and event['role']=='planner'
    assert not workflow.get('execution_tasks')
    assert 'task_graph' not in state
    sync_workflow(state,'source_interpretation','PLANNING','Completed route-planning agent')
    assert workflow['events'][1]['activity_status']=='PRODUCED'


def test_prompt_builder_is_recorded_as_its_own_default_agent():
    from app.services.agent_workflow import sync_workflow
    state={'ui_mode':'STANDARD'}
    workflow=sync_workflow(state,'screen_contract','ANALYZING_REQUIREMENTS','Running prompt-building agent for 3 SRS-mapped screen tasks')
    assert workflow['active_role']=='prompt-builder'
    assert next(role for role in workflow['roles'] if role['id']=='prompt-builder')['status']=='RUNNING'


def test_domain_inspiration_agent_is_shown_before_ui_design():
    state={'ui_mode':'STANDARD'}
    workflow=sync_workflow(state,'domain_inspiration','PLANNING','Searching peer websites')
    assert workflow['active_role']=='domain-research'
    assert next(role for role in workflow['roles'] if role['id']=='domain-research')['status']=='RUNNING'
    sync_workflow(state,'domain_inspiration_complete','PLANNING','Inspected 3 same-domain websites')
    assert next(role for role in workflow['roles'] if role['id']=='domain-research')['status']=='PRODUCED'
    sync_workflow(state,'screen_contract','ANALYZING_REQUIREMENTS','Prompt builder prepared route-specific design, implementation and review briefs')
    assert next(role for role in state['agent_workflow']['roles'] if role['id']=='prompt-builder')['status']=='PRODUCED'


def test_model_request_activity_uses_the_actual_fixed_capability_owner():
    state={'ui_mode':'STANDARD'}
    workflow=sync_workflow(state,'generate_screen','GENERATING','Running ux-design agent')
    event=workflow['events'][0]
    assert event['role']=='standard-ui' and event['capability']=='ux-design'
    workflow=sync_workflow(state,'generate_screen','GENERATING','Completed ux-design agent')
    assert workflow['events'][-1]['role']=='standard-ui'
    assert workflow['events'][-1]['activity_status']=='PRODUCED'


def test_observed_request_failure_is_retained():
    from app.services.agent_workflow import sync_workflow
    state={'ui_mode':'STANDARD'}
    sync_workflow(state,'source_interpretation','PLANNING','Running route-planning agent')
    sync_workflow(state,'failed','FAILED','Provider failed')
    assert state['agent_workflow']['events'][0]['activity_status']=='FAILED'
    assert next(role for role in state['agent_workflow']['roles'] if role['id']=='planner')['status']=='FAILED'


def test_role_guidance_combines_fixed_prompt_and_child_specialization():
    from app.services.workflow import guidance_by_role
    result=guidance_by_role([
        {'agent_key':'generation','agent_name':'Generation Agent','prompt':'Build accessible UI.'},
        {'agent_key':'generation','profile_of':'generation','agent_name':'Accessibility specialist','prompt':'Check keyboard paths.'},
    ])
    assert 'Build accessible UI.' in result['generation']
    assert 'Check keyboard paths.' in result['generation']
