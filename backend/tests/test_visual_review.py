import json
from types import SimpleNamespace

from app.services import visual_review


def test_visual_review_sends_desktop_and_mobile_screenshots_to_vision_model(monkeypatch, tmp_path):
    calls=[]
    def request(configuration, messages, budget, json_output=False, read_timeout=90):
        calls.append((messages,budget,json_output,read_timeout))
        return json.dumps({'score':2,'findings':[{'priority':'HIGH','area':'Hierarchy','problem':'The primary task is visually buried.','fix':'Promote the task form above secondary content.'}],'strengths':['Clear page title.']}), {'visual-review':3}
    monkeypatch.setattr('app.services.llm._provider_request',request)
    report=visual_review.review_visual_output(
        {'results':[{'page':'/','viewport':'desktop','visual_screenshot':'data:image/jpeg;base64,AAA'},
                    {'page':'/','viewport':'mobile','visual_screenshot':'data:image/jpeg;base64,BBB'}]},
        {'mode':'STANDARD','ui_technology':'HTML','screen_contract':{'screens':[{'route':'/','title':'Landing'}]},
         'agent_prompts':{'global_brief':{'visual_system':{}},'route_prompts':{}}},
        SimpleNamespace(provider='novita',model='vision-model'),{},
    )
    assert report['status']=='COMPLETED'
    assert report['actionable_findings']==1
    assert report['routes'][0]['score']==2
    image_parts=[part for part in calls[0][0][1]['content'] if part['type']=='image_url']
    assert [part['image_url']['url'] for part in image_parts]==['data:image/jpeg;base64,AAA','data:image/jpeg;base64,BBB']
    assert visual_review.repair_tasks(report)==[{'route':'/','findings':report['routes'][0]['findings']}]


def test_screenshot_payloads_are_removed_before_persisting_render_results():
    rendered={'status':'COMPLETED','results':[{'page':'/','visual_screenshot':'data:image/jpeg;base64,secret','snapshot':{'overflow':False}}]}
    cleaned=visual_review.without_screenshot_payloads(rendered)
    assert 'visual_screenshot' not in cleaned['results'][0]
    assert cleaned['results'][0]['snapshot']=={'overflow':False}


def test_visual_findings_are_persisted_before_correction_attempt():
    state={'generated_files':{}}
    report={'status':'COMPLETED','routes':[{'route':'/','status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Mobile hero','problem':'Search controls overflow.','fix':'Stack the controls.'}]}]}
    saved=visual_review.persist_review(state,report,1,['/'])
    assert state['visual_review']==saved
    assert saved['remaining_actionable_findings']==1
    assert saved['quality_status']=='NEEDS_IMPROVEMENT'
    assert json.loads(state['generated_files']['visual-review.json'])==saved


def test_non_openai_vision_adapter_skips_without_failing_generation():
    result=visual_review.review_visual_output({'results':[]},{'mode':'STANDARD'},
        SimpleNamespace(provider='anthropic',model='claude'),{})
    assert result['status']=='SKIPPED'
    assert 'does not support screenshot' in result['reason']


def test_visual_repair_loop_is_bounded_even_when_quality_improves(monkeypatch):
    previous={'status':'COMPLETED','routes':[{'route':'/','score':2,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    improved={'status':'COMPLETED','actionable_findings':1,'routes':[{'route':'/','score':3,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    assert visual_review.should_repair(improved,0,previous)
    assert visual_review.should_repair(improved,1,previous)
    assert not visual_review.should_repair(improved,2,previous)
    assert visual_review.should_repair(improved,2,previous,max_passes=3)
    monkeypatch.setenv('VISUAL_REPAIR_MAX_PASSES','0')
    assert not visual_review.should_repair(improved,0,previous)
    assert visual_review.quality_status(improved)=='NEEDS_IMPROVEMENT'


def test_visual_correction_stops_when_review_stops_improving():
    previous={'status':'COMPLETED','routes':[{'route':'/','score':3,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    unchanged={'status':'COMPLETED','routes':[{'route':'/','score':3,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    improved={'status':'COMPLETED','routes':[{'route':'/','score':4,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    assert not visual_review.should_repair(unchanged,1,previous)
    assert visual_review.should_repair(improved,1,previous)


def test_visual_correction_stops_when_rendered_artifact_did_not_change():
    previous={'status':'COMPLETED','routes':[{'route':'/','artifact_fingerprint':'same','score':3,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    noisy_score={'status':'COMPLETED','routes':[{'route':'/','artifact_fingerprint':'same','score':4,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    assert not visual_review.should_repair(noisy_score,12,previous)


def test_visual_correction_counts_removed_findings_as_progress():
    previous={'status':'COMPLETED','routes':[{'route':'/','score':3,'status':'REVIEWED','findings':[
        {'priority':'HIGH','area':'Hero spacing','problem':'Overlaps','fix':'Add separation'}]}]}
    corrected={'status':'COMPLETED','routes':[{'route':'/','score':3,'status':'REVIEWED','findings':[]}]}
    assert visual_review.review_progressed(previous,corrected)
    assert not visual_review.should_repair(corrected,1,previous)
    assert visual_review.improved_routes(previous,corrected)==['/']


def test_low_priority_polish_findings_are_automatically_corrected():
    report={'status':'COMPLETED','actionable_findings':1,'routes':[{'route':'/','findings':[
        {'priority':'LOW','area':'Implementation copy','problem':'Visible text describes an in-page drawer.','fix':'Rewrite it as useful customer-facing guidance.'}]}]}
    assert visual_review.repair_tasks(report)==[{'route':'/','findings':report['routes'][0]['findings']}]
    assert visual_review.should_repair(report,0)
    assert visual_review.quality_status(report)=='NEEDS_IMPROVEMENT'


def test_shared_shell_findings_are_routed_to_shared_layout_repair():
    findings=[{'priority':'MEDIUM','scope':'SHARED_SHELL','area':'Navigation','problem':'The primary menu is not visible on mobile.','fix':'Expose a keyboard-operable menu toggle.'}]
    report={'status':'COMPLETED','actionable_findings':2,'routes':[
        {'route':'/','findings':findings},
        {'route':'/movies','findings':[dict(findings[0])]}
    ]}
    assert visual_review.repair_tasks(report)==[
        {'route':'/','scope':'SHARED_SHELL','findings':findings}
    ]


def test_clear_visual_review_has_distinct_quality_status():
    assert visual_review.quality_status({'status':'COMPLETED','actionable_findings':0})=='VISUAL_CHECKS_CLEAR'
    assert visual_review.quality_status({'status':'PARTIAL','actionable_findings':0})=='REVIEW_INCOMPLETE'
