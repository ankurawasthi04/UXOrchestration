import json,copy,re
import pytest
from app.services.feedback_dependencies import changed_impact,regression_plan,validate_mock_changes,plan_feedback
from app.services.generation import generate_project


def dependency():
    return {'affected_routes':['/contact'],'allowed_main_routes':['/contact'],'requested_routes':['/contact']}


@pytest.mark.parametrize('technology',['HTML','REACT'])
def test_local_edit_preserves_scope_but_shared_styles_expand_regressions(technology):
    from app.services.refinement import embedded_pages
    before=generate_project('Pages: Contact','STANDARD',{'ui_technology':technology});after=dict(before)
    if technology=='HTML':after['contact.html']=re.sub(r'(<main\b[^>]*>)',r'\1<p>New local content</p>',after['contact.html'],count=1)
    else:
        pages,s,e=embedded_pages(before['src/main.jsx'])
        page=next(p for p in pages if p['route']=='/contact');page['content']=re.sub(r'(<main\b[^>]*>)',r'\1<p>New local content</p>',page['content'],count=1)
        after['src/main.jsx']=before['src/main.jsx'][:s]+json.dumps(pages)+before['src/main.jsx'][e:]
    result=changed_impact(before,after,dependency())
    assert result['directly_changed_routes']==['/contact']
    assert result['affected_routes']==['/contact'] and not result['expanded_for_shared_code']
    after['styles.css']+='\nbutton{border-radius:8px}'
    result=changed_impact(before,after,dependency())
    assert set(result['affected_routes'])=={'/','/contact'} and result['expanded_for_shared_code']


def test_unrelated_body_edit_rejected_even_when_shared_css_changes():
    before=generate_project('Pages: Contact','STANDARD',{'ui_technology':'HTML'});after=dict(before)
    after['index.html']=re.sub(r'(<main\b[^>]*>)',r'\1<p>Unrelated</p>',after['index.html'],count=1)
    after['styles.css']+='body{margin:2px}'
    with pytest.raises(ValueError,match='unrelated page'):changed_impact(before,after,dependency())


def test_original_assertions_are_retained_and_only_new_cases_planned(monkeypatch,tmp_path):
    from app.services import journey_validation as j
    old={'obligation_id':'original','route':'/','status':'AUTOMATED','source_quote':'Confirm saved','steps':[{'action':'expect_text','selector':'#status','value':'Saved','expected_behavior':'Confirm saved'}]}
    new={'obligation_id':'feedback:new','route':'/','status':'MANUAL','source_quote':'Round corners','reason':'Review visual shape'}
    seen=[]
    def planner(spec,*args):seen.extend(o['id'] for o in spec['obligations']);return {'journeys':[new]}
    monkeypatch.setattr(j,'plan_journeys',planner)
    spec={'obligations':[{'id':identifier,'routes':['/'],'verification':'USER_JOURNEY'} for identifier in ('original','feedback:new')]}
    original={'journeys':[old]};before=copy.deepcopy(original)
    result=regression_plan(original,spec,{}, {},None,tmp_path,{})
    assert result['journeys'][0]==old and original==before and seen==['feedback:new']
    assert result['retained_regression_count']==1


def test_mock_state_changes_preserve_source_records_and_match_runtime():
    from app.services.contract_generation import mock_runtime
    fixture={'collections':{'items':[{'id':'Z1','title':'Item'}]},'roles':[]}
    revised={'collections':{'items':[{'id':'Z1','title':'Item'},{'id':'Z2','title':'Mock added'}]},'roles':[]}
    before={'mock-data.json':json.dumps(fixture),'app.js':mock_runtime(fixture,'test')}
    after={**before,'mock-data.json':json.dumps(revised)}
    contract={'semantic_interpretation':{'records':[{'id':'Z1','fields':{'title':'Item'}}]}}
    with pytest.raises(ValueError,match='runtime initial'):validate_mock_changes(before,after,contract)
    after['app.js']=mock_runtime(revised,'test');validate_mock_changes(before,after,contract)
    revised['collections']['items']=[];after['mock-data.json']=json.dumps(revised)
    with pytest.raises(ValueError,match='omitted'):validate_mock_changes(before,after,contract)


def test_feedback_planner_cannot_invent_dependent_routes(monkeypatch,tmp_path):
    from app.services import production_pipeline as p
    output={'method':'SOURCE_PATCHES','affected_routes':['/','/contact','/invented'],'reason':'Invented dependency'}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**k:(json.dumps(output),{}))
    files=generate_project('Pages: Contact','STANDARD',{'ui_technology':'HTML'})
    with pytest.raises(ValueError,match='existing dependent routes'):plan_feedback(files,{'feedback':'Add working control','routes':['/contact']},None,tmp_path,{})


def test_new_automatic_standards_failures_are_distinguished_from_existing_issues():
    from app.services.feedback_dependencies import new_standards_failures
    old={'id':'contrast','standard':'GIGW','clause':'accessibility','page':'/','status':'NON_COMPLIANT','title':'Contrast'}
    new={**old,'page':'/contact'}
    assert new_standards_failures({'findings':[old]},{'findings':[old,new]})==[new]
    assert new_standards_failures({'findings':[old]},{'findings':[old]})==[]


def test_provider_usage_metadata_is_not_added_to_numeric_counters():
    from app.services.refinement import merge_usage
    total={'input_tokens':7}
    merge_usage(total,{'input_tokens':5,'output_tokens':3,'details':{'cached_tokens':2},'model':'gpt-4o'})
    assert total=={'input_tokens':12,'output_tokens':3}
