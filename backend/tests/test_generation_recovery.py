import json
from threading import Barrier
from types import SimpleNamespace
import pytest
from app.services import llm,simple_poc,contract_generation as g
from app.services.generation_recovery import split_screen_request,recoverable,initial_screen_output_budget
from app.services.screen_repairs import remove_forbidden_screen_css,repair_common_javascript_typos,apply_exact_patches
from app.services.poc_acceptance import poc_report


def test_normalize_wrapped_screen_response():
    nested={'html':'<h1>Movies</h1>','css':'.home{color:#123}','javascript':'init();','route':'/','screen_id':'home'}
    assert g.normalize_screen_response({'screen':nested,'meta':{'model':'example'}})=={
        'html':nested['html'],'css':nested['css'],'javascript':nested['javascript']}
    direct={'html':'h','css':'c','javascript':'j','extra':'ignored'}
    assert g.normalize_screen_response(direct)=={'html':'h','css':'c','javascript':'j'}
    assert g.normalize_screen_response({'screen':{'html':'missing styles'}})=={'screen':{'html':'missing styles'}}


def test_timeout_recovers_without_retrying_authentication(monkeypatch):
    calls=[]
    def request(c,m,b,j,t):
        calls.append(t)
        if len(calls)==1:raise RuntimeError('The LLM provider did not finish responding within 180 seconds.')
        return '{}',{}
    monkeypatch.setattr(llm,'_provider_request_once',request)
    from app.services.inference_trace import inference_stage
    with inference_stage('screen-planning'):
        assert llm._provider_request(SimpleNamespace(provider='novita'),[],5000,True,180)[0]=='{}'
    assert calls==[240,360]
    def auth(*args):raise RuntimeError('LLM provider returned HTTP 401')
    monkeypatch.setattr(llm,'_provider_request_once',auth)
    with pytest.raises(RuntimeError,match='401'):llm._provider_request(SimpleNamespace(provider='novita'),[],5000)
    assert not recoverable(RuntimeError('HTTP 401'))


def test_partial_status_cannot_hide_unfinished_generation():
    reviews=[{'route':'/','criteria':[{'id':'1'}],'review':{'checks':[{'criterion_id':'1','status':'SUPPORTED'}]}}]
    result=poc_report(reviews,[{'incomplete':True,'message':'One screen did not finish'}])
    assert result['coverage_percent']==100 and result['status']=='PARTIAL_POC'


def test_slow_planning_splits_without_discarding_any_source(monkeypatch,tmp_path):
    source=('Staff record inventory receipts.\n'*100)
    completed=[]
    def request(c,stage,payload,validate,*args):
        text=payload['source_section']
        if len(text)>1500:raise RuntimeError('The LLM provider did not finish responding within 180 seconds.')
        completed.append(text)
        return {'screens':[{'title':'Receipts','route':'/','fields':['Quantity'],'controls':['Save'],'source_quotes':['Staff record inventory receipts.']}]}
    monkeypatch.setattr(simple_poc,'checked_request',request)
    result=simple_poc.plan_screens(source,None,tmp_path,{})
    assert ''.join(completed)==source
    assert result['screens'][0]['route']=='/' and not result['deferred_source_sections']


def test_split_screen_checkpoints_markup_and_styles_when_behavior_times_out(tmp_path):
    calls=[]
    system_prompts={}
    def request(messages,budget,stage):
        calls.append(stage)
        system_prompts[stage]=messages[0]['content']
        if stage=='screen-section':return {'html':'<section><button id="save">Save</button></section>','css':'','javascript':''}
        if stage=='screen-styles':return {'css':'button{color:currentColor}'}
        if calls.count('screen-behavior')==1:raise RuntimeError('The LLM provider did not finish responding within 180 seconds.')
        return {'javascript':'document.querySelector("#save").onclick=()=>{};'}
    messages=[{'role':'user','content':json.dumps({'screen':{'title':'Save record','route':'/','sections':['Record'],'fields':['Name'],'controls':['Save']}})}]
    with pytest.raises(RuntimeError):split_screen_request(request,messages,tmp_path)
    result=split_screen_request(request,messages,tmp_path)
    assert result['javascript'] and result['css']=='button{color:currentColor}'
    assert calls.count('screen-section')==1 and calls.count('screen-styles')==1
    assert 'semantic HTML fragment' in system_prompts['screen-section']
    assert 'CSS-only screen styling worker' in system_prompts['screen-styles']
    assert 'client-side interaction worker' in system_prompts['screen-behavior']
    assert all('complete website source file map' not in value for value in system_prompts.values())


def test_styles_are_generated_and_cached_per_markup_chunk(tmp_path):
    requests=[]
    def request(messages,budget,stage):
        requests.append((stage,budget,messages[-1]['content']))
        if stage=='screen-section':
            return {'html':'<section><h2>Chunk '+str(sum(s=='screen-section' for s,_,_ in requests))+'</h2></section>','css':'','javascript':''}
        if stage=='screen-styles':return {'css':'.chunk{display:grid}'}
        return {'javascript':''}
    screen={'title':'Catalogue','route':'/catalogue','sections':['Featured','Films','Cinemas','Offers'],
            'fields':[],'controls':[]}
    messages=[{'role':'system','content':'Use design tokens.'},
              {'role':'user','content':json.dumps({'screen':screen,'css_scope':'#main[data-screen="/catalogue"]'})}]
    result=split_screen_request(request,messages,tmp_path)
    style_calls=[item for item in requests if item[0]=='screen-styles']
    assert len(style_calls)==2
    assert all(item[1]==3500 for item in style_calls)
    assert all('source_requirements' not in item[2] for item in style_calls)
    assert all('"html": "<section>' in item[2] for item in style_calls)
    assert result['css']=='.chunk{display:grid}\n.chunk{display:grid}'
    requests.clear()
    cached=split_screen_request(request,messages,tmp_path)
    assert cached==result and not requests


def test_truncated_chunk_styles_split_by_section_instead_of_deferring_screen(tmp_path):
    calls=[]
    def request(messages,budget,stage):
        calls.append((stage,budget))
        if stage=='screen-section':return {'html':'<section><h2>Details</h2></section>','css':'','javascript':''}
        if stage=='screen-styles':
            task=json.loads(messages[-1]['content'].split('\n',1)[1])
            if len(task['sections'])>1:raise ValueError('Provider output was truncated at the output cap.')
            return {'css':'.detail{display:grid}'}
        return {'javascript':''}
    screen={'title':'Booking','route':'/booking','sections':['Show details','Seat details'],
            'fields':[],'controls':[]}
    messages=[{'role':'system','content':'Use supplied tokens.'},
              {'role':'user','content':json.dumps({'screen':screen,'css_scope':'#main[data-screen="/booking"]'})}]
    result=split_screen_request(request,messages,tmp_path)
    assert result['css']=='.detail{display:grid}\n.detail{display:grid}'
    assert [budget for stage,budget in calls if stage=='screen-styles']==[3500,1800,1800]


def test_single_section_styles_truncation_uses_token_fallback(tmp_path):
    calls=[]
    def request(messages,budget,stage):
        calls.append(stage)
        if stage=='screen-section':return {'html':'<section><h2>Details</h2><button>Continue</button></section>','css':'','javascript':''}
        if stage=='screen-styles':raise ValueError('Provider output was truncated at the output cap.')
        return {'javascript':''}
    screen={'title':'Booking','route':'/booking','sections':['Show details'],'fields':[],'controls':['Continue']}
    messages=[{'role':'system','content':'Use supplied tokens.'},
              {'role':'user','content':json.dumps({'screen':screen,'css_scope':'#main[data-screen="/booking"]'})}]
    result=split_screen_request(request,messages,tmp_path)
    assert 'var(--primary)' in result['css'] and 'var(--soft)' in result['css']
    assert calls.count('screen-styles')==1


def test_truncated_markup_recursively_splits_by_planned_sections(tmp_path):
    calls=[]
    def request(messages,budget,stage):
        calls.append(stage)
        if stage=='screen-section' and calls.count(stage)<=2:
            raise ValueError('Provider output was truncated; no partial result accepted.')
        if stage=='screen-section':return {'html':'<section>Completed section</section>','css':'','javascript':''}
        if stage=='screen-styles':return {'css':''}
        return {'javascript':''}
    screen={'title':'Record manager','route':'/','sections':['Overview','Details','History','Actions'],
            'fields':['Name','Status','Date','Action result'],'controls':['Search','Save','View history','Retry']}
    messages=[{'role':'user','content':json.dumps({'screen':screen})}]
    result=split_screen_request(request,messages,tmp_path)
    assert len(calls)==11
    assert calls.count('screen-section')==6
    assert calls.count('screen-styles')==4
    assert result['html'].count('<section>Completed section</section>')==4


def test_truncated_single_section_markup_recursively_splits_fields_and_controls(tmp_path):
    calls=[]
    def request(messages,budget,stage):
        calls.append((stage,budget,messages[-1]['content']))
        if stage=='screen-section':
            task=json.loads(messages[-1]['content'].split(': ',1)[1].split('. Include',1)[0])
            if len(task['fields'])+len(task['controls'])>2:
                raise ValueError('Provider output was truncated; no partial result accepted.')
            labels=task['fields']+task['controls']
            return {'html':'<section>'+''.join('<label data-srs-field="'+label+'">'+label+'</label>' for label in labels)+'</section>','css':'','javascript':''}
        if stage=='screen-styles':return {'css':''}
        return {'javascript':''}
    screen={'title':'Seat selection','route':'/seats','sections':['Choose seats'],
            'fields':['Seat row','Seat number','Accessible seat','Selected seats'],
            'controls':['Select seat','Continue']}
    messages=[{'role':'user','content':json.dumps({'screen':screen})}]
    result=split_screen_request(request,messages,tmp_path)
    markup_calls=[item for item in calls if item[0]=='screen-section']
    assert len(markup_calls)>1 and max(item[1] for item in markup_calls)==7000
    assert all('include_section_heading' in item[2] for item in markup_calls)
    assert result['html'].count('data-srs-field=')==6


def test_truncated_screen_behavior_recovers_as_resumable_interaction_groups(tmp_path):
    calls=[]
    def request(messages,budget,stage):
        calls.append((stage,budget,messages[-1]['content']))
        if stage=='screen-section':return {'html':'<form><input id="query"><button id="search">Search</button><button id="save">Save</button></form>','css':'','javascript':''}
        if stage=='screen-styles':return {'css':'form{display:grid;gap:1rem}'}
        if budget==10000:
            raise ValueError('Provider output was truncated; no partial result accepted.')
        task=json.loads(messages[-1]['content'])
        return {'javascript':"document.getElementById('"+('search' if 'Search records' in task['interactions'][0] else 'save')+"').addEventListener('click',()=>{});"}
    screen={'title':'Record finder','route':'/records','sections':['Records'],'fields':['Search term'],
            'controls':['Search','Save'],'interactions':['Search records','Filter by status','Save selected record','Export results']}
    messages=[{'role':'system','content':'Screen contract'},
              {'role':'user','content':json.dumps({'screen':screen,'fixtures':{'collections':{'records':[{'id':'R1','status':'Open'}]}}})}]
    result=split_screen_request(request,messages,tmp_path)
    behavior=[item for item in calls if item[0]=='screen-behavior']
    assert len(behavior)==3  # One oversized attempt, then two smaller groups.
    assert [item[1] for item in behavior]==[10000,3500,3500]
    assert 'search' in result['javascript'] and 'save' in result['javascript']
    assert any(path.name.endswith('-behavior-g0.json') for path in tmp_path.iterdir())


def test_safe_screen_repairs_remove_forbidden_at_rules_and_fix_unambiguous_typo():
    css='''/* keep @keyframes pulse in this comment */
@import url("https://example.test/font.css");
@font-face { font-family: Example; src: url(example.woff2); }
@keyframes pulse { 0% { opacity: 0; } 100% { opacity: 1; } }
.screen { color: currentColor; }
@media (max-width: 600px) { .screen { display: block; } }
'''
    fixed, removed=remove_forbidden_screen_css(css)
    assert removed==['@import','@font-face','@keyframes']
    assert '@import url' not in fixed and '@font-face {' not in fixed and '@keyframes pulse {' not in fixed
    assert '/* keep @keyframes pulse in this comment */' in fixed
    assert '@media (max-width: 600px)' in fixed and '.screen { color: currentColor; }' in fixed
    javascript,count=repair_common_javascript_typos('if, (!visible) { option.selected = false; }')
    assert count==1 and javascript=='if (!visible) { option.selected = false; }'


def test_screen_correction_patches_are_small_and_require_unique_source():
    candidate={'html':'<h1>Browse</h1>','css':'.x{color:red}','javascript':'if, (!visible) { save(); }'}
    result=apply_exact_patches(candidate,{'patches':[{'field':'javascript','find':'if, (!visible)','replace':'if (!visible)'}]})
    assert result['html']==candidate['html'] and result['css']==candidate['css']
    assert result['javascript']=='if (!visible) { save(); }'
    with pytest.raises(ValueError,match='exactly once'):
        apply_exact_patches({'html':'same same','css':'','javascript':''},{'patches':[{'field':'html','find':'same','replace':'other'}]})
    with pytest.raises(ValueError,match='missing its html field'):
        apply_exact_patches({'css':'','javascript':''},{'patches':[{'field':'html','find':'','replace':'<h1>Recovered</h1>'}]})


def test_novita_screen_generation_starts_with_enough_output_headroom():
    assert initial_screen_output_budget('novita','screen-implementation',10000)==10000
    assert initial_screen_output_budget('novita','screen-layout',10000)==10000
    assert initial_screen_output_budget('novita','screen-section',6000)==6000
    assert initial_screen_output_budget('novita','screen-section',2800)==2800
    assert initial_screen_output_budget('novita','screen-styles',10000)==10000
    assert initial_screen_output_budget('novita','screen-styles',1800)==1800
    assert initial_screen_output_budget('novita','screen-behavior',10000)==10000
    assert initial_screen_output_budget('novita','screen-behavior',1800)==1800
    assert initial_screen_output_budget('novita','screen-correction',4000)==4000
    assert initial_screen_output_budget('custom','screen-implementation',10000)==10000


@pytest.mark.parametrize('mode,technology',[('STANDARD','HTML'),('STANDARD','REACT'),('DBIM','HTML'),('DBIM','REACT')])
@pytest.mark.parametrize('failure',['timeout','malformed_json'])
def test_failed_screen_does_not_discard_other_screens_and_retry_resumes(monkeypatch,tmp_path,mode,technology,failure):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    screens=[{'title':'Task '+str(i),'route':'/' if i==0 else '/task-'+str(i),'path':'index.html' if i==0 else 'task-'+str(i)+'.html','audience':'public','fields':['Value'],'controls':['Save'],'sections':[],'interactions':['Save value'],'requirement_ids':[]} for i in range(3)]
    contract={'pipeline':'SIMPLE_POC','acceptance_policy':'POC','source_fingerprint':'a'*64,'source_text':'Three frontend tasks','screens':screens,'requirements':[]}
    graph=simple_poc.task_graph({'mode':mode,'fingerprint':'x','screens':screens})
    plan={'screen_contract':contract,'mode':mode,'ui_technology':technology,'project_name':'Tasks','page_manifest':screens,'task_graph':graph}
    calls=[];failing=[True]
    def provider(c,messages,*args,**kwargs):
        context=json.loads(messages[1]['content'])
        if 'task_contract' in context:
            return json.dumps({'checks':[{'criterion_id':item['id'],'status':'SUPPORTED','reason':'Source behavior is represented in the screen code'} for item in context['task_contract']['criteria']]}),{}
        if 'screen' not in context:return json.dumps({'collections':{'records':[]},'roles':[]}),{}
        route=context['screen']['route'];calls.append(route)
        if route=='/task-1' and failing[0]:
            if failure=='malformed_json':return '{"html":"text", invalid_property: true}',{}
            raise RuntimeError('The LLM provider did not finish responding within 180 seconds.')
        return json.dumps({'html':'<label data-srs-field="Value">Value<input></label><button data-srs-field="Save">Save</button>','css':'','javascript':''}),{}
    monkeypatch.setattr(g,'_provider_request',provider)
    monkeypatch.setattr('app.services.production_pipeline._provider_request',provider)
    files,_=g.generate_contract_ui('Three frontend tasks',mode,plan,None)
    report=json.loads(files['poc-acceptance.json'])
    assert report['status']=='PARTIAL_POC' and report['gaps']
    assert json.loads(files['generation-recovery.json'])['unfinished_tasks'][0]['route']=='/task-1'
    assert all(t['status']=='ACCEPTED_WITH_WARNINGS' for t in graph['tasks'] if t['route']=='/task-1' and t['capability'] in ('screen-implementation','artifact-review'))
    assert '/task-2' in calls
    calls.clear();failing[0]=False
    files,_=g.generate_contract_ui('Three frontend tasks',mode,plan,None)
    assert calls==['/task-1']
    assert not json.loads(files['generation-recovery.json'])['unfinished_tasks']
    assert json.loads(files['poc-acceptance.json'])['status']=='POC_TARGET_MET'


def test_runtime_recovery_targets_broken_routes_not_checker_outages():
    from app.services.generation_recovery import runtime_failures
    rendered={'executed':True,'status':'COMPLETED','results':[{'page':'/a','console_errors':['bad variable']},{'page':'/b','console_errors':[]},{'page':'/a','console_errors':['bad variable']}]}
    assert runtime_failures(rendered)==[{'route':'/a','errors':['bad variable']}]
    assert runtime_failures({**rendered,'executed':False})==[]
    assert runtime_failures({**rendered,'errors':[{'page':'/a','error':'Browser service unavailable'}]})==[]


def test_novita_requests_disable_optional_thinking_without_changing_other_providers(monkeypatch):
    monkeypatch.setattr(llm,'decrypt_api_key',lambda _: 'test-only-key')
    requests=[]
    class Response:
        is_error=False
        def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]}
    def post(*args,**kwargs):requests.append(kwargs['json']);return Response()
    monkeypatch.setattr(llm.httpx,'post',post)
    for provider in ('novita','custom'):
        llm._provider_request_once(SimpleNamespace(provider=provider,model='example',api_base_url='https://example.invalid',api_key_encrypted='test'),[],100,True)
    assert requests[0]['enable_thinking'] is False
    assert 'enable_thinking' not in requests[1]


def test_malformed_screen_json_is_regenerated_before_acceptance(monkeypatch,tmp_path):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    screen={'title':'Inventory','route':'/','path':'index.html','fields':['Quantity'],'controls':['Save'],'sections':[],'requirement_ids':[]}
    contract={'pipeline':'SIMPLE_POC','acceptance_policy':'POC','source_fingerprint':'b'*64,'source_text':'Record inventory quantity','screens':[screen],'requirements':[]}
    plan={'screen_contract':contract,'mode':'STANDARD','ui_technology':'HTML','project_name':'Inventory','page_manifest':[screen]}
    calls=[]
    def provider(c,messages,*args,**kwargs):
        context=json.loads(messages[1]['content'])
        if 'screen' not in context:return json.dumps({'collections':{'receipts':[]},'roles':[]}),{}
        calls.append(messages)
        if len(calls)==1:return '{"html":"abc",not_quoted:true}',{'total_tokens':3}
        return json.dumps({'html':'<label data-srs-field="Quantity">Quantity<input></label><button data-srs-field="Save">Save</button>','css':'','javascript':''}),{'total_tokens':5}
    monkeypatch.setattr(g,'_provider_request',provider)
    files,usage=g.generate_contract_ui('Record inventory quantity','STANDARD',plan,None)
    assert len(calls)==2 and 'strict JSON' in calls[1][-1]['content']
    assert usage['total_tokens']==8
    assert not json.loads(files['generation-recovery.json'])['unfinished_tasks']
    assert 'not_quoted' not in files['index.html']


def test_screen_with_missing_contract_field_is_fully_regenerated_not_patched(monkeypatch,tmp_path):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    screen={'title':'Inventory','route':'/','path':'index.html','fields':['Quantity'],'controls':['Save'],'sections':[],'requirement_ids':[]}
    contract={'pipeline':'SIMPLE_POC','acceptance_policy':'POC','source_fingerprint':'c'*64,'source_text':'Record inventory quantity','screens':[screen],'requirements':[]}
    plan={'screen_contract':contract,'mode':'STANDARD','ui_technology':'HTML','project_name':'Inventory','page_manifest':[screen]}
    calls=[]
    def provider(c,messages,*args,**kwargs):
        context=json.loads(messages[1]['content'])
        if 'screen' not in context:return json.dumps({'collections':{'receipts':[]},'roles':[]}),{}
        calls.append(messages)
        if len(calls)==1:return json.dumps({'css':'','javascript':''}),{'total_tokens':2}
        return json.dumps({'html':'<label data-srs-field="Quantity">Quantity<input></label><button data-srs-field="Save">Save</button>','css':'','javascript':''}),{'total_tokens':4}
    monkeypatch.setattr(g,'_provider_request',provider)
    files,usage=g.generate_contract_ui('Record inventory quantity','STANDARD',plan,None)
    assert len(calls)==2
    assert 'complete JSON object' in calls[1][-1]['content']
    assert 'patches' not in calls[1][-1]['content']
    assert usage['total_tokens']==6
    assert not json.loads(files['generation-recovery.json'])['unfinished_tasks']


def test_contract_generation_runs_independent_screen_candidates_concurrently_and_merges_in_plan_order(monkeypatch,tmp_path):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    monkeypatch.setattr(settings,'provider_max_concurrency',3)
    screens=[
        {'title':'Home','route':'/','path':'index.html','fields':[],'controls':[],'sections':[],'requirement_ids':['R-HOME']},
        {'title':'Application','route':'/application','path':'application.html','fields':[],'controls':[],'sections':[],'requirement_ids':['R-APP']},
        {'title':'Contact','route':'/contact','path':'contact.html','fields':[],'controls':[],'sections':[],'requirement_ids':['R-CONTACT']},
    ]
    contract={'pipeline':'SIMPLE_POC','acceptance_policy':'POC','source_fingerprint':'d'*64,
              'source_text':'The public can view the home, application and contact pages.',
              'screens':screens,'requirements':[]}
    plan={'screen_contract':contract,'mode':'STANDARD','ui_technology':'HTML','project_name':'Public portal',
          'page_manifest':screens}
    barrier=Barrier(3)
    started=[]

    def provider(configuration,messages,*args,**kwargs):
        context=json.loads(messages[1]['content'])
        if 'screen' not in context:
            return json.dumps({'collections':{},'roles':[]}),{'total_tokens':1}
        route=context['screen']['route']
        started.append(route)
        barrier.wait(timeout=4)
        class_name=context['screen']['title'].lower().replace(' ','-')
        return json.dumps({'html':'<section class="view-'+class_name+'"><h1>'+context['screen']['title']+'</h1></section>',
                           'css':'.view-'+class_name+'{display:block}', 'javascript':''}),{'total_tokens':2}

    monkeypatch.setattr(g,'_provider_request',provider)
    files,usage=g.generate_contract_ui(contract['source_text'],'STANDARD',plan,None)
    pages=json.loads(files['pages.json'])['pages']
    assert [page['route'] for page in pages]==['/','/application','/contact']
    assert set(started)=={'/','/application','/contact'}
    assert all('<h1>'+screen['title']+'</h1>' in files[screen['path']] for screen in screens)
    css=files['styles.css']
    assert css.index('view-home') < css.index('view-application') < css.index('view-contact')
    assert usage['total_tokens']==7
    graph=simple_poc.task_graph({'mode':'STANDARD','fingerprint':'graph','screens':screens})
    assert graph['concurrency_limit']==3 and 'concurrently' in graph['execution_policy']


def test_old_fixture_checkpoint_requires_accepted_screen_compatibility(tmp_path):
    from app.services.generation_recovery import compatible_fixture_checkpoint,screen_cache
    root=tmp_path/'old';accepted=tmp_path/'accepted'
    old=root/'version';old.mkdir(parents=True)
    fixtures={'collections':{'receipts':[]},'roles':[]}
    (old/'fixtures.json').write_text(json.dumps(fixtures))
    screen={'route':'/','fields':['Quantity']}
    contract={'source_fingerprint':'source-a','screens':[screen]}
    plan={'screen_contract':contract,'mode':'STANDARD','ui_technology':'HTML','page_manifest':[screen]}
    assert compatible_fixture_checkpoint(root,accepted,contract,plan) is None
    cache=screen_cache(accepted,screen,plan,fixtures);cache.parent.mkdir();cache.write_text('{}')
    assert compatible_fixture_checkpoint(root,accepted,contract,plan)==fixtures
    changed={**plan,'screen_contract':{**contract,'source_fingerprint':'different-source'}}
    assert compatible_fixture_checkpoint(root,accepted,contract,changed) is None


def test_screen_cache_invalidates_when_shared_or_route_prompt_changes(tmp_path):
    from app.services.generation_recovery import screen_cache
    screen={'route':'/','title':'Portfolio','sections':['Summary']}
    fixtures={'collections':{'projects':[{'id':'p-1','name':'Example'}]},'roles':[]}
    base={'mode':'STANDARD','ui_technology':'HTML','screen_contract':{'source_fingerprint':'source-a'},
          'agent_prompts':{'version':5,'global_brief':{'master_prompt':'shared v5'},
                           'route_prompts':{'/':{'generation_prompt':'route v5'}}}}
    updated={'mode':'STANDARD','ui_technology':'HTML','screen_contract':{'source_fingerprint':'source-a'},
             'agent_prompts':{'version':6,'global_brief':{'master_prompt':'shared v6'},
                              'route_prompts':{'/':{'generation_prompt':'route v6'}}}}
    assert screen_cache(tmp_path,screen,base,fixtures)!=screen_cache(tmp_path,screen,updated,fixtures)
