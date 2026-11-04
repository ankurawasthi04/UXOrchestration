import json
import pytest
from app.services import simple_poc as p
from app.services.contract_generation import repair_undefined_css_variables,undefined_css_variables


def test_undefined_css_repair_is_generic_and_retains_valid_tokens():
 css='a{color:var(--brand-new)}div{background:var(--missing);width:var(--size-new);border:1px solid var(--edge)}p{color:var(--ink)}'
 fixed,changes=repair_undefined_css_variables(css,':root{--ink:#111;--surface:#fff;--muted:#777}')
 assert not undefined_css_variables(fixed,':root{--ink:#111;--surface:#fff;--muted:#777}')
 assert 'width:initial' in fixed and 'border:1px solid var(--muted)' in fixed
 assert len(changes)==4
 assert repair_undefined_css_variables(fixed,':root{--ink:#111;--surface:#fff;--muted:#777}')[1]==[]


@pytest.mark.parametrize('title,field,quote',[('Booking','Patient name','Users can book appointments.'),('Inventory','Received quantity','Staff record inventory receipts.'),('Analytics','Metric','Users inspect metric charts.')])
def test_direct_plan_is_domain_independent_and_ids_are_code_owned(monkeypatch,tmp_path,title,field,quote):
 seen=[]
 def checked(config,stage,payload,validate,*args):
  seen.append(payload)
  result={'public_title':title,'screens':[{'title':title,'route':'/task route?','sections':['Summary'],'fields':[field],'controls':['Save'],'interactions':['Save record'],'states':['Empty'],'source_quotes':[quote],'requirement_ids':['INVENTED-MODEL-ID']}]}
  validate(result);return result
 monkeypatch.setattr(p,'checked_request',checked)
 role_guidance={'requirements':'Preserve source language.','planner':'Use task-centered routes.'}
 c=p.plan_screens(quote,None,tmp_path,{},agent_role_guidance=role_guidance)
 assert c['screens'][0]['route']=='/' and c['screens'][0]['origin']=='LANDING'
 task=c['screens'][1]
 assert task['route']=='/'+title.lower() and task['fields']==[field]
 assert 'INVENTED-MODEL-ID' not in task['requirement_ids']
 assert c['pipeline']=='SIMPLE_POC' and c['acceptance_policy']=='POC' and c['questions']==[]
 assert set(c['agent_prompts']['route_prompts'])=={'/',task['route']}
 assert c['agent_prompts']['route_prompts'][task['route']]['task_brief']['planned_fields']==[field]
 assert c['agent_prompts']['route_prompts']['/']['task_brief']['page_archetype']['id']=='landing'
 assert seen[0]['agent_role_guidance']==role_guidance
 assert c['agent_role_guidance']==role_guidance


def test_simple_graph_scales_screen_workers_and_adds_one_shared_browser_review():
 spec={'mode':'STANDARD','fingerprint':'abc','screens':[{'route':'/'+str(i)} for i in range(7)]}
 graph=p.task_graph(spec)
 assert len([t for t in graph['tasks'] if t['capability']=='screen-implementation'])==7
 assert len([t for t in graph['tasks'] if t['capability']=='ux-design'])==7
 assert len([t for t in graph['tasks'] if t['capability']=='artifact-review'])==7
 journey=next(t for t in graph['tasks'] if t['capability']=='journey-review')
 integration=next(t for t in graph['tasks'] if t['capability']=='integration')
 packaging=next(t for t in graph['tasks'] if t['capability']=='packaging')
 assert journey['id'] in packaging['depends_on'] and integration['id'] in journey['depends_on']
 assert set(integration['depends_on'])=={t['id'] for t in graph['tasks'] if t['capability']=='artifact-review'}
 for screen_task in [t for t in graph['tasks'] if t['capability']=='screen-implementation']:
  assert any(t['id'] in screen_task['depends_on'] for t in graph['tasks'] if t['capability']=='ux-design' and t['route']==screen_task['route'])


def test_prompt_builder_is_a_visible_prerequisite_for_dynamic_screen_workers():
 spec={'mode':'STANDARD','fingerprint':'abc','screens':[{'route':'/'+str(i)} for i in range(3)],
       'agent_prompts':{'route_prompts':{'/0':{},'/1':{},'/2':{}}}}
 graph=p.task_graph(spec)
 builder=next(t for t in graph['tasks'] if t['capability']=='prompt-building')
 workers=[t for t in graph['tasks'] if t['capability']=='screen-implementation']
 designers=[t for t in graph['tasks'] if t['capability']=='ux-design']
 assert builder['parent_agent']=='prompt-builder'
 assert builder['status']=='ACCEPTED'
 assert all(builder['id'] in t['depends_on'] for t in workers)
 assert all(builder['id'] in t['depends_on'] for t in designers)


def test_active_plan_maps_semantic_source_obligations_to_exact_screen_evidence(monkeypatch,tmp_path):
 source='Users can search records by title.'
 requirement={'id':'REQ-1','text':source,'priority':'Unspecified','kind':'UNCLASSIFIED','routes':[],
              'source_start':0,'source_end':len(source),'source_chunks':[],
              'source_excerpts':[{'quote':source,'start':0,'end':len(source)}],
              'obligation_parts':[{'kind':'UI','scope':'INTERACTION','description':'Search records by title','source_quote':source}]}
 inventory={'requirements':{'REQ-1':requirement},'blocks':[{'id':'block-0','start':0,'end':len(source),'disposition':'REQUIREMENTS','reason':'Contains a user-facing search task.'}],
            'method':'test-inventory','interpretations':[{'id':'REQ-1','parts':requirement['obligation_parts']}]}
 monkeypatch.setattr('app.services.source_interpretation.register_source',lambda *args,**kwargs:inventory)
 monkeypatch.setattr('app.services.source_interpretation.classify_inventory',lambda value,*args,**kwargs:value)
 def planning(config,stage,payload,validate,*args,**kwargs):
  if stage=='screen-planning':
   output={'public_title':'Records','screens':[{'title':'Record search','route':'/','sections':['Results'],'fields':['Search by title'],
       'controls':['Search'],'interactions':['Filter records by title'],'states':['No records found'],'source_quotes':[source]}]}
   validate(output);return output
  raise AssertionError('Only screen planning is expected through this import')
 monkeypatch.setattr(p,'checked_request',planning)
 def navigation(config,stage,payload,validate,*args,**kwargs):
  if stage=='specification-review':
   output={'findings':[],'roles':[],'data_entities':[],'workflows':[]}
   validate(output);return output
  output={'primary_navigation':[{'route':'/','label':'Record search'}],'secondary_navigation':[],'journeys':[]}
  validate(output);return output
 monkeypatch.setattr('app.services.production_pipeline.checked_request',navigation)
 contract=p.plan_screens(source,object(),tmp_path,{},mode='STANDARD')
 task=next(screen for screen in contract['screens'] if screen.get('origin')!='LANDING')
 assert task['route']=='/record-search' and contract['screens'][0]['origin']=='LANDING'
 assert task['requirement_ids']==['REQ-1'], {'screen':task,'inventory':contract['source_inventory'],'warnings':contract['poc_planning_warnings']}
 assert contract['semantic_interpretation']['requirements'][0]['parts'][0]['routes']==['/record-search']
 assert contract['source_coverage']['status']=='MAPPED_REVIEW_REQUIRED'
 assert contract['source_coverage']['unmapped_ui_obligations']==[]


def test_mixed_requirement_maps_only_ui_parts_to_screens(monkeypatch,tmp_path):
 source='Users can submit a request; the service guarantees delivery within one day.'
 requirement={'id':'REQ-MIXED','text':source,'priority':'Unspecified','kind':'UNCLASSIFIED','routes':[],
              'source_start':0,'source_end':len(source),'source_chunks':[],
              'source_excerpts':[{'quote':source,'start':0,'end':len(source)}],
              'obligation_parts':[
               {'kind':'UI','scope':'INTERACTION','description':'Submit a request','source_quote':source},
               {'kind':'SERVICE','scope':'EXTERNAL','description':'Guarantee delivery within one day','source_quote':source}]}
 inventory={'requirements':{'REQ-MIXED':requirement},'blocks':[{'id':'block-0','start':0,'end':len(source),'disposition':'REQUIREMENTS','reason':'Contains a UI task and external service guarantee.'}],
            'method':'test-inventory','interpretations':[{'id':'REQ-MIXED','parts':requirement['obligation_parts']}]}
 monkeypatch.setattr('app.services.source_interpretation.register_source',lambda *args,**kwargs:inventory)
 monkeypatch.setattr('app.services.source_interpretation.classify_inventory',lambda value,*args,**kwargs:value)
 def planning(config,stage,payload,validate,*args,**kwargs):
  if stage=='screen-planning':
   output={'public_title':'Requests','screens':[{'title':'Submit request','route':'/','sections':['Request form'],
       'fields':['Request details'],'controls':['Submit'],'interactions':['Submit a request'],
       'states':['Submission received'],'source_quotes':[source]}]}
   validate(output);return output
  raise AssertionError('Only screen planning is expected')
 monkeypatch.setattr(p,'checked_request',planning)
 def pipeline_request(config,stage,payload,validate,*args,**kwargs):
  output={'findings':[],'roles':[],'data_entities':[],'workflows':[]} if stage=='specification-review' else {
      'primary_navigation':[{'route':'/','label':'Submit request'}],'secondary_navigation':[],'journeys':[]}
  validate(output);return output
 monkeypatch.setattr('app.services.production_pipeline.checked_request',pipeline_request)

 contract=p.plan_screens(source,object(),tmp_path,{},mode='STANDARD')
 parts=contract['semantic_interpretation']['requirements'][0]['parts']
 assert parts[0]['kind']=='UI' and parts[0]['routes']==['/submit-request']
 assert parts[1]['kind']=='SERVICE' and parts[1]['routes']==[]
 assert contract['requirements'][0]['routes']==['/submit-request']


def test_same_title_with_distinct_source_tasks_is_not_merged_and_primary_entry_wins(monkeypatch,tmp_path):
 first='Users search the archive by title.'
 filler='Background context without a page task. '*220
 second='Editors review archived records in a separate queue.'
 source=first+'\n'+filler+'\n'+second
 def planning(config,stage,payload,validate,*args):
  text=payload['source_section']
  if first in text:
   screen={'title':'Records','route':'/records','sections':['Search results'],'fields':['Title'],'controls':['Search'],'interactions':['Search by title'],'states':['No results'],'source_quotes':[first]}
  else:
   screen={'title':'Records','route':'/records','sections':['Review queue'],'fields':['Review status'],'controls':['Approve'],'interactions':['Approve archived record'],'states':['Pending review'],'source_quotes':[second],'is_primary_entry':True}
  output={'public_title':'Archive','screens':[screen]};validate(output);return output
 monkeypatch.setattr(p,'checked_request',planning)
 contract=p.plan_screens(source,None,tmp_path,{},mode='STANDARD')
 assert len(contract['screens'])==3 and contract['screens'][0]['origin']=='LANDING'
 assert contract['screens'][1]['route']=='/records-2'
 assert contract['screens'][1]['interactions']==['Approve archived record']
 assert contract['information_architecture']['landing']['moved_root_task_to']=='/records-2'
 assert contract['entry_route_assumption']['task']=='Records'
 assert contract['entry_route_assumption']['source_quote']==second
 assert contract['entry_route_assumption']['previous_route']=='/records-2'


def test_equivalent_task_from_repeated_source_evidence_is_merged(monkeypatch,tmp_path):
 quote='Users search the archive by title.'
 source=quote+'\n'+'Filler context. '*600+quote
 calls=[]
 def planning(config,stage,payload,validate,*args):
  calls.append(payload['source_section'])
  screen={'title':'Archive search','route':'/','sections':['Results'],'fields':['Title'],'controls':['Search'],'interactions':['Search by title'],'states':['No results'],'source_quotes':[quote]}
  output={'public_title':'Archive','screens':[screen]};validate(output);return output
 monkeypatch.setattr(p,'checked_request',planning)
 contract=p.plan_screens(source,None,tmp_path,{},mode='STANDARD')
 assert len(calls)>1
 assert [screen['route'] for screen in contract['screens']]==['/','/archive-search']


def test_edited_requirements_are_added_as_separate_supplemental_source_context(monkeypatch,tmp_path):
 source='Users can search records by title.'
 overlay='Please include a compact saved-search control.'
 seen=[]
 def planning(config,stage,payload,validate,*args):
  seen.append(payload['source_section'])
  output={'public_title':'Records','screens':[{'title':'Record search','route':'/','sections':['Results'],'fields':['Title'],'controls':['Search'],'interactions':['Search records'],'states':['No results'],'source_quotes':[source]}]}
  validate(output);return output
 monkeypatch.setattr(p,'checked_request',planning)
 contract=p.plan_screens(source,None,tmp_path,{},user_requirements_overlay=overlay)
 assert overlay in seen[0]
 assert contract['authoritative_source_text']==source
 assert contract['source_origins'][0]['kind']=='UPLOADED_SRS'
 assert contract['source_origins'][1]['kind']=='USER_REQUIREMENTS_OVERLAY'
 assert contract['user_requirements_overlay']==overlay


def test_runtime_recovery_includes_visible_broken_images_as_screen_findings():
 from app.services.generation_recovery import runtime_failures
 rendered={'executed':True,'status':'COMPLETED','errors':[],'results':[{'page':'/catalogue','console_errors':[],
     'snapshot':{'images':[{'selector':'img.poster','src':'/assets/missing.jpg','loaded':False},
                           {'selector':'img.logo','src':'/assets/logo.svg','loaded':True}]}}]}
 failures=runtime_failures(rendered)
 assert failures==[{'route':'/catalogue','errors':['Visible image did not load at img.poster: /assets/missing.jpg']}]


def test_feedback_incomplete_coverage_is_advisory_only_for_poc():
 from app.services.refinement import feedback_coverage_findings
 assert feedback_coverage_findings({'acceptance_policy':'POC'},{'status':'INCOMPLETE'})[0]['status']=='MANUAL_REVIEW_REQUIRED'
 assert feedback_coverage_findings({}, {'status':'COMPLETE'})==[]
 with pytest.raises(ValueError,match='previous output is preserved'):
  feedback_coverage_findings({}, {'status':'INCOMPLETE'})


def test_poc_functional_status_distinguishes_passed_manual_and_failed_journeys():
 from app.services.poc_acceptance import poc_report
 complete={'executed':True,'results':[{'status':'PASSED'}]}
 manual={'executed':True,'results':[{'status':'MANUAL'}]}
 failed={'executed':True,'results':[{'status':'FAILED'}]}
 assert poc_report([],journeys=complete)['functional_status']=='CHECKED'
 assert poc_report([],journeys=manual)['functional_status']=='PARTIAL'
 assert poc_report([],journeys=failed)['functional_status']=='INCOMPLETE'
