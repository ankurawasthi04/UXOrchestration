from app.services.compatibility_actions import build_action_plan


def finding(title,clause,viewport,status='NON_COMPLIANT',elements=None,page='/'):
    return {'title':title+' · '+viewport,'standard':'DBIM','clause':clause,'page':page,
            'viewport':viewport,'status':status,'observed':'Measured mismatch','suggestion':'Correct the measurement',
            'source_url':'https://example.test/source','elements':elements or []}


def test_sizes_are_grouped_across_pages_and_viewports_with_exact_scoped_feedback():
    findings=[finding('Desktop typography sizes','4.3.1','desktop',elements=[{'text':'Explore','size':16,'expected_px':24}]),
              finding('Mobile typography sizes','4.3.2','mobile',elements=[{'text':'Explore','size':16,'expected_px':20}],page='/help')]
    state={'generated_files':{'index.html':'<footer><h2>Explore</h2></footer>'}}
    plan=build_action_plan(findings,{'entries':[]},state,'current',True)
    assert plan['detected_problem_count']==1
    issue=plan['issues'][0]
    assert issue['title']=='Footer headings use the wrong text size'
    assert issue['pages']==['/','/help']
    assert '16px to 24px' in issue['feedback'] and '16px to 20px' in issue['feedback']
    assert 'Affected routes: /, /help' in issue['feedback']


def test_accessible_name_fix_uses_actual_visible_label_and_current_name():
    f=finding('Accessibility: Label in name','5.2.36','desktop',elements=[{'html':'<button aria-label="Increase text size">A+</button>'}])
    f['standard']='GIGW'
    issue=build_action_plan([f],{'entries':[]},{},'current',True)['issues'][0]
    assert 'A+ Increase text size' in issue['feedback']


def test_disappearing_failure_does_not_resolve_without_current_positive_evidence():
    failed=finding('Desktop typography sizes','4.3.1','desktop')
    initial=build_action_plan([failed],{'entries':[]},{},'old',True)
    state={'compatibility_baseline':{'source_fingerprint':'old','issues':initial['issues']}}
    untested=build_action_plan([],{'entries':[]},state,'new',False)
    assert untested['resolved_issues'][0]['status']=='AWAITING_RECHECK'
    passed={**failed,'status':'PASSED'}
    resolved=build_action_plan([passed],{'entries':[]},state,'new',True)
    assert resolved['resolved_issues'][0]['status']=='RESOLVED'
    again=build_action_plan([failed],{'entries':[]},state,'new',True)
    assert again['issues'][0]['status']=='RECHECKED'
    pending=build_action_plan([],{'entries':[]},{**state,'rendered_validation':{'status':'RUNNING'}},'old',False)
    assert pending['issues'][0]['status']=='RECHECKING'
    assert not pending['resolved_issues']


def test_missing_content_date_requests_real_information_not_an_invented_date():
    issue=build_action_plan([finding('Footer: last updated information','5.6','source','MISSING')],{'entries':[]},{},'current',True)['issues'][0]
    assert issue['category']=='PROVIDE_INFORMATION'
    assert 'actual content-update date' in issue['feedback']
    assert 'Do not use today' in issue['feedback']
