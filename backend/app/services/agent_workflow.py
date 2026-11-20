"""Persist fixed-role activity and authoritative per-run task evidence."""
from datetime import datetime, timezone
import re

ROLES = [
    ('requirements','Requirements Agent'),('planner','Planner Agent'),
    ('prompt-builder','Prompt Builder Agent'),
    ('domain-research','Domain Inspiration Agent'),
    ('standard-ui','Standard UI Agent'),('dbim-ui','DBIM UI Agent'),
    ('generation','Generation Agent'),('review','Review Agent'),
    ('compliance','Compliance Agent'),('correction','Correction Agent')]


def owner(capability,mode):
    return {'static-review':'review','screen-planning':'planner','navigation-planning':'planner','requirements-analysis':'requirements','obligation-repair':'correction','shared-layout':'generation','layout-review':'review','layout-planning':'planner','specification-review':'review','artifact-review':'review','journey-review':'review',
        'prompt-building':'prompt-builder','domain-inspiration':'domain-research',
        'ux-design':'dbim-ui' if mode=='DBIM' else 'standard-ui','mock-data':'generation',
        'screen-implementation':'generation','integration':'generation','verification':'review',
        'codebase-integration':'generation',
        'standards-review':'compliance','packaging':'generation','feedback-planning':'planner',
        'prerequisite-planning':'planner'}.get(capability,'planner')


def now():
    return datetime.now(timezone.utc).isoformat()


def transition_task(task,status,evidence=None):
    stamp=now();previous=task.get('status')
    task['status']=status
    if status=='RUNNING':
        task['attempts']=task.get('attempts',0)+1
        task.setdefault('started_at',stamp)
    if previous!=status or evidence is not None:
        task.setdefault('history',[]).append({'at':stamp,'status':status,'attempt':task.get('attempts',0),
            **({'evidence':evidence} if evidence is not None else {})})
    task['updated_at']=stamp
    if evidence is not None:task.setdefault('evidence',[]).append(evidence)


def sync_workflow(state,step,status,message):
    mode=state.get('ui_mode','STANDARD');stamp=now()
    workflow=state.setdefault('agent_workflow',{'version':1,'roles':[], 'events':[], 'cycles':[], 'task_cursors':{}})
    if not workflow['roles']:
        workflow['roles']=[{'id':key,'name':name,'status':'NOT_APPLICABLE' if (key=='standard-ui' and mode=='DBIM') or (key=='dbim-ui' and mode!='DBIM') else 'PENDING'} for key,name in ROLES]
    phase={'source_inventory':'requirements','screen_contract':'planner','source_interpretation':'requirements',
        'specification_review':'review','specification_correction':'correction','specification_ready':'planner',
        'parse_requirements':'requirements','dbim_retrieve_rules':'compliance','standard_ui_plan':'standard-ui',
        'dbim_ui_plan':'dbim-ui','domain_inspiration':'domain-research','domain_inspiration_complete':'domain-research',
        'generate_application':'generation','generate_screen':'generation','codebase_integration':'generation',
        'build_ui':'generation','preview_ready':'generation','journey_validation':'review','repair_generation':'correction',
        'repair_journeys':'correction','standard_review':'review','dbim_compliance_review':'compliance',
        'package_application':'generation','final_approval':'review','feedback_start':'correction',
        'feedback_applied':'correction','feedback_failed':'correction','approval':'review'}.get(step)
    activity=None
    if step=='source_interpretation':
        if message.startswith(('Repairing screen plan','Repairing conflicting UI/service')) or 'obligation-repair agent' in message:phase='correction'
        elif 'route-planning agent' in message or message.startswith('Repaired ') and 'UI route mappings' in message:phase='planner'
    elif step=='screen_contract' and message.startswith('Prompt builder prepared'):
        phase='prompt-builder'
        activity={'capability':'prompt-building','kind':'ROLE_ACTIVITY','cache_hit':False,'activity_status':'PRODUCED'}
    # Model requests are activity events within a fixed role. They are not
    # additional workers: dynamic workers are represented by task_graph.tasks.
    match=re.match(r'(Running |Cached result reused: |Completed )([a-z-]+) agent',message)
    if match:
        capability=match.group(2)
        phase=owner(capability,mode)
        activity={'capability':capability,'kind':'ROLE_ACTIVITY' if capability=='prompt-building' else 'MODEL_REQUEST','cache_hit':match.group(1).startswith('Cached'),
            'activity_status':'CACHED' if match.group(1).startswith('Cached') else 'PRODUCED' if match.group(1).startswith('Completed') else 'RUNNING'}
    roles={r['id']:r for r in workflow['roles']}
    if status=='FAILED':
        active_request=next((event for event in reversed(workflow['events'])
            if event.get('kind')=='MODEL_REQUEST' and event.get('activity_status')=='RUNNING'),None)
        if active_request:
            active_request['activity_status']='FAILED'
            active_request['completed_at']=stamp
    if state.get('task_graph',{}).get('pipeline')=='SIMPLE_POC':
        for key in ('correction',)+(('compliance',) if mode=='STANDARD' else ()):
            if roles[key]['status']=='PENDING':roles[key]['status']='NOT_APPLICABLE'
    previous=workflow.get('active_role')
    if previous and previous!=phase and roles[previous]['status']=='RUNNING':roles[previous]['status']='PRODUCED'
    if step=='feedback_start':
        token=state.get('feedback_update',{}).get('id',stamp)
        graph=state.setdefault('task_graph',{'tasks':[]})
        graph.setdefault('tasks',[])
        task={'id':'feedback-'+str(token),'agent_id':'agent-feedback-'+str(token),'name':'Feedback update',
            'capability':'feedback-edit','parent_agent':'correction','responsibility':'Apply requested UI feedback within its reviewed dependency scope and preserve prior output on failure.',
            'status':'PENDING','requirement_ids':[],'depends_on':[],'evidence':[],'attempts':0,
            'routes':state.get('refinement',{}).get('routes',[])}
        if not any(t['id']==task['id'] for t in graph['tasks']):
            transition_task(task,'RUNNING');graph['tasks'].append(task)
    if step=='feedback_applied':
        for task in state.get('task_graph',{}).get('tasks',[]):
            if task.get('capability')=='feedback-edit' and task.get('status')=='RUNNING':transition_task(task,'PRODUCED',evidence='Feedback checks completed and publication succeeded; manual obligations remain explicit.')
    if status=='FAILED' or step=='feedback_failed':
        if previous:roles[previous]['status']='FAILED'
        for task in state.get('task_graph',{}).get('tasks',[]):
            if task.get('status')=='RUNNING':transition_task(task,'FAILED')
    elif phase:
        roles[phase]['status']=activity['activity_status'] if activity and activity['activity_status'] in ('CACHED','PRODUCED') else 'APPROVED' if step=='approval' else 'REVIEW_REQUIRED' if step=='final_approval' else 'PRODUCED' if step in ('feedback_applied','parse_requirements','standard_ui_plan','dbim_ui_plan','domain_inspiration_complete','specification_ready','package_application') else 'RUNNING'
        if message.startswith('Cached result reused:'):roles[phase]['status']='CACHED'
        roles[phase]['updated_at']=stamp
        workflow['active_role']=phase
    if step=='feedback_start':workflow['cycles'].append({'id':state.get('feedback_update',{}).get('id',stamp),'kind':'FEEDBACK','started_at':stamp})
    if not workflow['cycles']:workflow['cycles'].append({'id':'generation','kind':'GENERATION','started_at':stamp})
    workflow['events'].append({'id':len(workflow['events'])+1,'at':stamp,'role':phase or previous,'step':step,'status':status,'message':message,'cycle_id':workflow['cycles'][-1]['id'],**(activity or {})})
    for task in state.get('task_graph',{}).get('tasks',[]):
        task.setdefault('parent_agent',owner(task['capability'],mode))
        history=task.get('history',[]);cursor=workflow['task_cursors'].get(task['id'],0)
        for event in history[cursor:]:
            workflow['events'].append({'id':len(workflow['events'])+1,'at':event['at'],'role':task['parent_agent'],
                'task_id':task['id'],'status':event['status'],'message':task.get('name',task['capability'])+' · '+event['status'],
                'attempt':event.get('attempt',0),'cycle_id':workflow['cycles'][-1]['id']})
        workflow['task_cursors'][task['id']]=len(history)
        if task.get('status')=='RUNNING':
            roles[task['parent_agent']]['status']='RUNNING'
            workflow['active_role']=task['parent_agent']
    workflow['updated_at']=stamp
    return workflow

