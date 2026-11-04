import json
import pytest
from app.services import production_pipeline as p
from app.services import contract_generation as g


def contract():
    return {'source_fingerprint':'a'*64,'source_text':'REQ-1 Book appointment with Patient name.','planner_usage':{},
        'screens':[{'title':'Booking','route':'/','path':'index.html','fields':['Patient name'],'controls':['Book appointment'],
                    'sections':[],'interactions':['Create booking and show confirmation'],'states':['Validation error'],'requirement_ids':['REQ-1']}],
        'requirements':[{'id':'REQ-1','text':'Book appointment with Patient name.','kind':'UI','routes':['/'],'source_start':0,'source_end':45}],
        'questions':[]}


def review():return {'findings':[],'roles':[],'data_entities':[],'workflows':[]}


def test_design_task_receives_mode_specific_fixed_role_guidance(monkeypatch,tmp_path):
    captured={}
    def checked(config,stage,payload,validate,*args,**kwargs):
        captured.update(payload)
        result={'layout':'task-focused','composition':'Search above results','visual_hierarchy':'Title then results','component_treatment':'Compact list','image_plan':'Use available poster asset','mobile_reflow':'Stack filters','sections':[],'interaction_design':[],'responsive':[],'accessibility':[],'asset_roles':[]}
        validate(result)
        return result
    monkeypatch.setattr(p,'checked_request',checked)
    p.design_screen({'route':'/','title':'Catalogue'},{'mode':'STANDARD','agent_role_guidance':{'standard-ui':'Use a task-focused layout.'},'domain_inspiration':{'common_patterns':[{'pattern':'search_and_discovery'}]}},None,tmp_path,{},None)
    assert captured['design_role_guidance']=='Use a task-focused layout.'
    assert captured['domain_inspiration']['common_patterns'][0]['pattern']=='search_and_discovery'


def test_dbim_design_does_not_receive_domain_inspiration(monkeypatch,tmp_path):
    captured={}
    monkeypatch.setattr(p,'checked_request',lambda config,stage,payload,validate,*a,**k:(captured.update(payload) or {'layout':'task-focused','composition':'','visual_hierarchy':'','component_treatment':'','image_plan':'','mobile_reflow':'','sections':[],'interaction_design':[],'responsive':[],'accessibility':[],'asset_roles':[]}))
    p.design_screen({'route':'/','title':'Catalogue'},{'mode':'DBIM','domain_inspiration':{'common_patterns':[{'pattern':'search_and_discovery'}]}},None,tmp_path,{},None)
    assert captured['domain_inspiration']=={}


def test_review_repair_can_omit_optional_enrichment_without_inventing_roles(monkeypatch,tmp_path):
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:('{"findings":[]}',{}))
    assert p.review_specification(contract(),None,tmp_path,{})==review()


def test_review_still_rejects_inferred_role_as_source_evidence(monkeypatch,tmp_path):
    bad={**review(),'roles':[{'name':'public','source_quote':'audience: public'}]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(bad),{}))
    with pytest.raises(ValueError,match='Invalid quote'):
        p.review_specification(contract(),None,tmp_path,{})


def test_review_findings_cannot_be_omitted(monkeypatch,tmp_path):
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:('{}',{}))
    with pytest.raises(ValueError,match='findings list'):
        p.review_specification(contract(),None,tmp_path,{})


def test_shared_source_workflow_retains_all_participating_routes():
    data=contract();first=data['screens'][0]
    data['screens'].append({**first,'route':'/detail','path':'detail.html'})
    spec=p.build_specification(data,'STANDARD',review())
    journeys=[o for o in spec['obligations'] if o['verification']=='USER_JOURNEY']
    assert len(journeys)==1 and journeys[0]['routes']==['/','/detail']
    data['screens'][1]['requirement_ids']=['REQ-2']
    data['requirements'].append({'id':'REQ-2','text':'Show booking details.','kind':'UI','routes':['/detail']})
    data['source_text']+=' Show booking details.'
    spec=p.build_specification(data,'STANDARD',review())
    assert len([o for o in spec['obligations'] if o['verification']=='USER_JOURNEY'])==2


def test_verification_tasks_follow_source_not_duplicate_planned_interactions():
    data=contract();data['screens'][0]['interactions']=['Submit the booking.','Save a booking.','Retain fields after reload.']
    spec=p.build_specification(data,'STANDARD',review())
    tasks=[o for o in spec['obligations'] if o['verification']=='USER_JOURNEY']
    assert len(tasks)==1
    assert tasks[0]['description']=='Book appointment with Patient name.'
    assert tasks[0]['source_reference']['requirement_ids']==['REQ-1']


def test_source_requirement_is_checked_even_if_screen_plan_omits_interactions():
    data=contract();data['screens'][0]['interactions']=[]
    spec=p.build_specification(data,'STANDARD',review())
    assert any(o['verification']=='USER_JOURNEY' and o['description']=='Book appointment with Patient name.' for o in spec['obligations'])

def blueprint():return {'layout':'Focused booking form','composition':'Form first, support below','visual_hierarchy':'Heading then primary form action','component_treatment':'Grouped labeled fields with one emphasized submit action','image_plan':'No imagery needed for this focused form','mobile_reflow':'Single-column fields and full-width submit action','sections':[],'interaction_design':[],'responsive':[],'accessibility':[],'asset_roles':[]}


def test_truncated_agent_output_is_retried_boundedly_without_partial_cache(monkeypatch,tmp_path):
    budgets=[]
    def provider(configuration,messages,budget,**kwargs):
        budgets.append(budget)
        if len(budgets)==1:raise ValueError('Provider output was truncated; no partial result accepted.')
        return '{"complete":true}',{}
    monkeypatch.setattr(p,'_provider_request',provider)
    result=p.checked_request(None,'verification',{'output_contract':'Return complete JSON'},lambda value:None,tmp_path,{})
    assert result=={'complete':True} and budgets==[6000,12000]
    assert len(list(tmp_path.glob('*.json')))==1


def test_mode_independent_specification_and_dynamic_tasks():
    standard=p.build_specification(contract(),'STANDARD',review());dbim=p.build_specification(contract(),'DBIM',review())
    assert standard['screens']==dbim['screens'] and standard['scope']=='FRONTEND_ONLY'
    a=p.create_task_graph(standard);b=p.create_task_graph(dbim)
    assert 'standards-review' not in {t['capability'] for t in a['tasks']}
    assert 'standards-review' in {t['capability'] for t in b['tasks']}
    assert {t['capability'] for t in p.ready_tasks(a)}=={'mock-data','ux-design'}
    assert all(t['permissions']==['local-frontend-artifacts'] for t in a['tasks'])


def test_blocking_source_review_blocks_downstream_tasks():
    result=review();result['findings']=[{'severity':'BLOCKING','message':'Missing mandatory control'}]
    spec=p.build_specification(contract(),'STANDARD',result)
    assert spec['gate']=='BLOCKED' and not p.ready_tasks(p.create_task_graph(spec))


def test_report_never_certifies_journeys_from_source_presence():
    spec=p.build_specification(contract(),'STANDARD',review())
    result=p.verification_report(spec,{'status':'NEEDS_REVIEW','screens':[{'route':'/','missing_expected_labels':[]}]},{'status':'COMPLETED'})
    assert result['fully_verified'] is False
    assert {o['status'] for o in result['obligations']}=={'NOT_TESTED','PARTLY_CHECKED'}
    failed=p.verification_report(spec,{'status':'INCOMPLETE','screens':[{'route':'/','missing_expected_labels':['Patient name']}]},{})
    assert failed['release_status']=='BLOCKED'


def test_review_requires_source_evidence_and_repairs_invalid_result(monkeypatch,tmp_path):
    responses=iter([{'findings':[{'severity':'BLOCKING','message':'Invented','source_quote':'not in document'}],'roles':[],'data_entities':[],'workflows':[]},review()])
    calls=[]
    def provider(*args,**kwargs):calls.append(1);return json.dumps(next(responses)),{}
    monkeypatch.setattr(p,'_provider_request',provider)
    assert p.review_specification(contract(),None,tmp_path,{})==review()
    assert p.review_specification(contract(),None,tmp_path,{})==review()
    assert len(calls)==2


@pytest.mark.parametrize('mode',['STANDARD','DBIM'])
@pytest.mark.parametrize('technology',['HTML','REACT'])
def test_agent_blueprint_drives_frontend_generation(monkeypatch,tmp_path,mode,technology):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    c=contract();spec=p.build_specification(c,mode,review());graph=p.create_task_graph(spec)
    plan={'screen_contract':c,'specification':spec,'task_graph':graph,'mode':mode,'ui_technology':technology,'project_name':'Booking',
          'page_manifest':[{'title':'Booking','route':'/','path':'index.html','audience':'public'}]}
    def agent_provider(config,messages,*a,**k):
        payload=json.loads(messages[1]['content'])
        if 'task_contract' in payload:
            return json.dumps({'decision':'APPROVE','checks':[{'criterion_id':c['id'],'status':'SUPPORTED','reason':'Supported by test artifact'} for c in payload['task_contract']['criteria']]}),{}
        return json.dumps(blueprint()),{}
    monkeypatch.setattr(p,'_provider_request',agent_provider)
    replies=iter([{'collections':{'bookings':[]},'roles':[]},
        {'html':'<h1>Booking</h1><form><label data-srs-field="Patient name">Patient name<input required></label><button data-srs-field="Book appointment">Book appointment</button></form>',
         'css':'#main[data-screen="/"] form{color:var(--ink)}',
         'javascript':'document.querySelector("form").onsubmit=e=>{e.preventDefault();const d=window.PortalMock.read();d.collections.bookings.push({id:"1"});window.PortalMock.write(d);};'}])
    contexts=[]
    def provider(config,messages,*a,**k):
        contexts.append(json.loads(messages[1]['content']));return json.dumps(next(replies)),{}
    monkeypatch.setattr(g,'_provider_request',provider)
    files,_=g.generate_contract_ui('Book appointment',mode,plan,None)
    assert contexts[0]['illustrative_source_records']==[]
    assert 'source_requirements' not in contexts[0]
    assert contexts[-1]['ux_blueprint']['layout']=='Focused booking form'
    assert contexts[-1]['agent_task']['capability']=='screen-implementation'
    assert all(t['status']=='ACCEPTED' for t in graph['tasks'] if t['capability'] in ('mock-data','ux-design','screen-implementation'))
    assert not any('server' in name or name.endswith('.py') for name in files)
    assert 'mock-data.json' in files


def test_fingerprint_ignores_usage_accounting():
    a=contract();b=contract();b['planner_usage']={'input_tokens':999}
    assert p.build_specification(a,'STANDARD',review())['fingerprint']==p.build_specification(b,'STANDARD',review())['fingerprint']


def test_independent_task_gap_returns_to_coder_before_acceptance(monkeypatch,tmp_path):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    c=contract();spec=p.build_specification(c,'STANDARD',review());graph=p.create_task_graph(spec)
    plan={'screen_contract':c,'specification':spec,'task_graph':graph,'mode':'STANDARD','ui_technology':'HTML','project_name':'Booking',
          'page_manifest':[{'title':'Booking','route':'/','path':'index.html','audience':'public'}]}
    def agent(config,messages,*a,**k):
        payload=json.loads(messages[1]['content'])
        if 'task_contract' not in payload:return json.dumps(blueprint()),{}
        saved='PortalMock.write' in payload['implementation']['javascript']
        return json.dumps({'decision':'APPROVE' if saved else 'REVISE','checks':[{'criterion_id':item['id'],'status':'SUPPORTED' if saved else 'GAP','reason':'Saved name is supported' if saved else 'Persist the entered Patient name in shared state'} for item in payload['task_contract']['criteria']]}),{}
    monkeypatch.setattr(p,'_provider_request',agent)
    screen={'html':'<h1>Booking</h1><form><label data-srs-field="Patient name">Patient name<input id="name" required></label><button data-srs-field="Book appointment">Book appointment</button></form>',
            'css':'','javascript':'const data=window.PortalMock.read();'}
    fixed={**screen,'javascript':'document.querySelector("form").onsubmit=e=>{e.preventDefault();const data=window.PortalMock.read();data.collections.bookings.push({name:document.querySelector("#name").value});window.PortalMock.write(data);};'}
    replies=iter([{'collections':{'bookings':[]},'roles':[]},screen,fixed]);messages_seen=[]
    def coder(config,messages,*a,**k):
        messages_seen.append(messages);return json.dumps(next(replies)),{}
    monkeypatch.setattr(g,'_provider_request',coder)
    files,_=g.generate_contract_ui('Book appointment','STANDARD',plan,None)
    assert 'PortalMock.write' in files['app.js']
    assert 'Independent task review found gaps' in messages_seen[-1][-1]['content']
    task=next(t for t in graph['tasks'] if t['capability']=='artifact-review')
    assert task['status']=='ACCEPTED' and task['attempts']==2
    assert [item['decision'] for item in task['evidence']]==['REVISE','APPROVE']


def test_feedback_keeps_original_specification_and_invalidates_only_selected_pages():
    spec=p.build_specification(contract(),'STANDARD',review());graph=p.create_task_graph(spec)
    updated,updated_graph=p.revise_for_feedback(spec,graph,'Add a date selector',['/'])
    assert 'changes' not in spec
    assert updated['changes'][0]['routes']==['/']
    assert updated['obligations'][-1]['verification']=='USER_JOURNEY'
    assert all(t['status']=='NEEDS_REVIEW' for t in updated_graph['tasks'] if t['capability']=='verification')
    with pytest.raises(ValueError,match='unknown'):
        p.revise_for_feedback(spec,graph,'Change',['/missing'])


def test_review_rejects_blocking_design_default(monkeypatch,tmp_path):
    bad={'findings':[{'severity':'BLOCKING','category':'DESIGN_DEFAULT','message':'Pick button shape','source_quote':'Book appointment','routes':['/']}],
         'roles':[],'data_entities':[],'workflows':[]}
    replies=iter([bad,review()])
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(next(replies)),{}))
    assert p.review_specification(contract(),None,tmp_path,{})==review()


def test_review_does_not_block_a_behavior_already_in_plan(monkeypatch,tmp_path):
    c=contract();c['screens'][0]['interactions']=['Book appointment with Patient name.']
    bad={'findings':[{'severity':'BLOCKING','category':'MISSING_BEHAVIOR','required_behavior':'Book appointment',
         'message':'Missing wording','source_quote':'Book appointment','routes':['/']}],'roles':[],'data_entities':[],'workflows':[]}
    replies=iter([bad,review()])
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(next(replies)),{}))
    result=p.review_specification(c,None,tmp_path,{})
    assert result['findings'][0]['severity']=='REVIEW'
    assert result['findings'][0]['planning_evidence'][0]['route']=='/'


def test_review_ignores_articles_and_plural_label_wording_not_negation(monkeypatch,tmp_path):
    c=contract();c['source_text']='Save the preference to browser mock state.'
    c['screens'][0]['interactions']=["Click Save Preferences to save data to browser mock state."]
    bad={'findings':[{'severity':'BLOCKING','category':'MISSING_BEHAVIOR','required_behavior':'Save the preference to browser mock state',
        'message':'Alleged omission','source_quote':c['source_text'],'routes':['/']}],'roles':[],'data_entities':[],'workflows':[]}
    responses=iter([bad,review()]);monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(next(responses)),{}))
    result=p.review_specification(c,None,tmp_path,{})
    assert result['findings'][0]['severity']=='BLOCKING'  # Similar words are not proof of the same behavior.


def test_repeated_feedback_has_distinct_obligations_and_keeps_old_expectations():
    spec=p.build_specification(contract(),'STANDARD',review())
    first,graph=p.revise_for_feedback(spec,{},'Round corners',['/'])
    second,_=p.revise_for_feedback(first,graph,'Round corners',['/'])
    assert first['obligations'][-1]['id']!=second['obligations'][-1]['id']

def test_review_canonicalizes_terminal_punctuation_without_inventing_words(monkeypatch,tmp_path):
    c=contract();c['source_text']='Booking shall provide a Delivery channel select with Email and SMS options; Email is selected initially.'
    missing={'severity':'BLOCKING','category':'MISSING_BEHAVIOR','required_behavior':'Delivery channel select with Email and SMS options.',
        'message':'Missing channel','source_quote':c['source_text'],'routes':['/']}
    result={**review(),'findings':[missing]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(result),{}))
    accepted=p.review_specification(c,None,tmp_path,{})
    assert accepted['findings'][0]['required_behavior']=='Delivery channel select with Email and SMS options'

def test_quote_binding_preserves_original_words_and_rejects_paraphrases():
    assert p.bind_source_quote('Name and channel; Email is selected.','name and channel.')=='Name and channel'
    with pytest.raises(ValueError,match='Invalid quote'):
        p.bind_source_quote('Name and channel; Email is selected.','Name plus channel')
    with pytest.raises(ValueError):p.bind_source_quote('Patient name','Pat')


def test_planned_behavior_on_other_route_does_not_discharge_omission(monkeypatch,tmp_path):
    c=contract();c['source_text']='Book appointment'
    c['screens'].append({**c['screens'][0],'route':'/other','interactions':['Book appointment']})
    for key in ('sections','fields','controls','states','interactions'):c['screens'][0][key]=[]
    missing={'severity':'BLOCKING','category':'MISSING_BEHAVIOR','required_behavior':'Book appointment',
        'message':'Missing action on entry screen','source_quote':'Book appointment','routes':['/']}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps({**review(),'findings':[missing]}),{}))
    assert p.review_specification(c,None,tmp_path,{})['findings'][0]['severity']=='BLOCKING'


def test_global_scope_constraint_is_preserved_without_invented_user_journey():
    c=contract();c['source_text']='Book appointment. No administration screen is required.'
    c['semantic_interpretation']={'requirements':[{'id':c['requirements'][0]['id'],'parts':[
        {'kind':'UI','scope':'INTERACTION','description':'Book appointment','source_quote':'Book appointment','routes':['/']},
        {'kind':'UI','scope':'GLOBAL_CONSTRAINT','description':'Exclude administration screens','source_quote':'No administration screen is required.','routes':['/']}]}]}
    spec=p.build_specification(c,'STANDARD',review())
    constraint=next(o for o in spec['obligations'] if o.get('scope')=='GLOBAL_CONSTRAINT')
    assert constraint['verification']=='FRONTEND_CONSTRAINT_REVIEW'
    assert len([o for o in spec['obligations'] if o['verification']=='USER_JOURNEY'])==1
    from app.services.task_contracts import screen_task_contract
    assert any(item['id']==constraint['id'] for item in screen_task_contract(spec['screens'][0],spec)['criteria'])


def test_shared_requirement_id_does_not_spread_part_tasks_to_other_routes():
    c=contract();c['source_text']='Create records. Display records.'
    c['screens'].append({**c['screens'][0],'route':'/records','path':'records.html'})
    c['semantic_interpretation']={'requirements':[{'id':c['requirements'][0]['id'],'parts':[
        {'kind':'UI','scope':'INTERACTION','description':'Create records','source_quote':'Create records.','routes':['/']},
        {'kind':'UI','scope':'INTERACTION','description':'Display records','source_quote':'Display records.','routes':['/records']}]}]}
    spec=p.build_specification(c,'STANDARD',review())
    journeys=[o for o in spec['obligations'] if o['verification']=='USER_JOURNEY']
    assert {o['description']:o['routes'] for o in journeys}=={'Create records':['/'],'Display records':['/records']}
    from app.services.task_contracts import screen_task_contract
    criteria=screen_task_contract(spec['screens'][1],spec)['criteria']
    descriptions=[item['description'] for item in criteria if item.get('requirement_id')]
    assert descriptions==['Display records']


def test_large_review_preserves_all_source_requirements_in_bounded_batches(monkeypatch,tmp_path):
    c=contract(); c['source_text']='Source context. '*14000
    c['requirements']=[dict(c['requirements'][0],id='R'+str(i)) for i in range(4)]
    c['screens'][0]['requirement_ids']=[row['id'] for row in c['requirements']]
    seen=[]
    def request(configuration,stage,payload,validate,*args,**kwargs):
        seen.extend(row['id'] for row in payload['requirements'])
        assert all(row['text'] in payload['source'] for row in payload['requirements'])
        assert len(payload['source'])<len(c['source_text'])
        assert 'checkpoint_history' not in payload['screens'][0]
        output=review();validate(output);return output
    c['screens'][0]['checkpoint_history']='duplicated'*100000
    monkeypatch.setattr(p,'checked_request',request)
    assert p.review_specification(c,None,tmp_path,{})==review()
    assert sorted(seen)==['R0','R1','R2','R3']


def test_exact_external_obligation_remains_manual_evidence_not_frontend_block(monkeypatch,tmp_path):
    c=contract();text='Capture analytics without storing personal data.'
    c['source_text']=text
    c['semantic_interpretation']={'requirements':[{'id':'REQ-1','parts':[{'kind':'SERVICE','source_quote':text,'routes':[]}]}]}
    finding={'severity':'BLOCKING','category':'MISSING_BEHAVIOR','requirement_id':'REQ-1','required_behavior':text,'source_quote':text,'routes':[],'message':'Missing analytics mechanism'}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps({**review(),'findings':[finding]}),{}))
    result=p.review_specification(c,None,tmp_path,{})['findings'][0]
    assert result['severity']=='REVIEW' and result['category']=='EXTERNAL_EVIDENCE'
    assert result['reported_severity']=='BLOCKING'


def test_specification_correction_repeats_when_review_discovers_another_gap(monkeypatch,tmp_path):
    c=contract(); c['source_text']+=' Show confirmation. Preserve draft.'
    def omission(text):return {'findings':[{'severity':'BLOCKING','category':'MISSING_BEHAVIOR','required_behavior':text,'routes':['/'],'message':'Missing source behavior'}]}
    calls=[]
    def reviewer(c,*args):
        calls.append(c)
        return omission('Preserve draft.') if len(calls)==1 else review()
    monkeypatch.setattr(p,'review_specification',reviewer)
    from app.services import planning_contracts
    monkeypatch.setattr(planning_contracts,'compile_plan',lambda c:c)
    fixed,result=p.resolve_specification_gaps(c,None,tmp_path,{},initial_review=omission('Show confirmation.'))
    assert len(calls)==2
    assert 'Show confirmation.' in fixed['screens'][0]['interactions']
    assert 'Preserve draft.' in fixed['screens'][0]['interactions']
    assert result['findings']==[]


def test_specification_correction_stops_without_progress_and_preserves_real_questions(monkeypatch,tmp_path):
    c=contract(); question={'findings':[{'severity':'BLOCKING','category':'MISSING_REQUIRED_INPUT','required_behavior':'Approved eligibility rules','routes':['/'],'message':'Provide approved rules'}]}
    monkeypatch.setattr(p,'review_specification',lambda *args:pytest.fail('No correction should fabricate missing rules'))
    fixed,result=p.resolve_specification_gaps(c,None,tmp_path,{},initial_review=question)
    assert result==question and fixed==c


def test_missing_approved_input_is_recorded_without_blocking_generation(monkeypatch,tmp_path):
    c=contract()
    finding={'severity':'BLOCKING','category':'MISSING_REQUIRED_INPUT','requirement_id':'REQ-1','source_quote':'Patient name','routes':['/'],'message':'Approved names unavailable'}
    monkeypatch.setattr(p,'_provider_request',lambda *args,**kwargs:(json.dumps({**review(),'findings':[finding]}),{}))
    result=p.review_specification(c,None,tmp_path,{})
    assert result['findings'][0]['severity']=='REVIEW'
    assert 'without asking for clarification' in result['findings'][0]['resolution']
    assert p.build_specification(c,'STANDARD',result)['gate']=='READY'


def test_review_cannot_spread_a_scoped_workflow_back_to_unrelated_pages(monkeypatch,tmp_path):
    c=contract();c['source_text']='Publish approved content.'
    c['screens'].append({**c['screens'][0],'route':'/editor'})
    c['semantic_interpretation']={'requirements':[{'id':'REQ-1','parts':[{'kind':'UI','source_quote':c['source_text'],'routes':['/editor'],'applicability_reason':'Publishing belongs to editor'}]}]}
    finding={'severity':'BLOCKING','category':'MISSING_BEHAVIOR','required_behavior':c['source_text'],'requirement_id':'REQ-1','source_quote':c['source_text'],'routes':['/'],'message':'Missing publishing'}
    monkeypatch.setattr(p,'_provider_request',lambda *args,**kwargs:(json.dumps({**review(),'findings':[finding]}),{}))
    result=p.review_specification(c,None,tmp_path,{})['findings'][0]
    assert result['routes']==['/editor'] and result['reported_routes']==['/']


@pytest.mark.parametrize('mode',['STANDARD','DBIM'])
@pytest.mark.parametrize('technology',['HTML','REACT'])
def test_poc_preserves_usable_partial_screen_when_review_cannot_be_satisfied(monkeypatch,tmp_path,mode,technology):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    c=contract();c['acceptance_policy']='POC'
    spec=p.build_specification(c,mode,review());graph=p.create_task_graph(spec)
    plan={'screen_contract':c,'specification':spec,'task_graph':graph,'mode':mode,'ui_technology':technology,'project_name':'Booking','page_manifest':[{'title':'Booking','route':'/','path':'index.html','audience':'public'}]}
    def independent(config,messages,*args,**kwargs):
        payload=json.loads(messages[1]['content'])
        if 'task_contract' in payload:
            return json.dumps({'checks':[{'criterion_id':item['id'],'status':'GAP','reason':'Source-required confirmation is missing'} for item in payload['task_contract']['criteria']]}),{}
        return json.dumps(blueprint()),{}
    monkeypatch.setattr(p,'_provider_request',independent)
    candidate={'html':'<h1>Booking</h1><label>Patient name<input></label>','css':'#main[data-screen="/"] label{color:var(--ink)}','javascript':'const state=window.PortalMock.read();'}
    calls=[]
    def coder(config,messages,*args,**kwargs):
        calls.append(1)
        return json.dumps({'collections':{'bookings':[]},'roles':[]} if len(calls)==1 else candidate),{}
    monkeypatch.setattr(g,'_provider_request',coder)
    files,_=g.generate_contract_ui('Book appointment',mode,plan,None)
    result=json.loads(files['poc-acceptance.json'])
    assert result['status']=='PARTIAL_POC' and result['export_allowed']
    assert result['passed']==0 and result['gaps']
    assert len(calls)==3
    assert any(t['status']=='ACCEPTED_WITH_WARNINGS' for t in graph['tasks'] if t['capability']=='artifact-review')
    p.record_task(graph,'integration','ACCEPTED',evidence='Usable partial POC; code gaps disclosed')
    assert files['screen-contract.json'] and files['poc-reviews.json']
