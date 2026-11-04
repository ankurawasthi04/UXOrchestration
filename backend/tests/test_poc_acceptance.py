from app.services.poc_acceptance import criterion_coverage,poc_report

def criteria():return [{'id':str(i),'description':'Source behavior '+str(i)} for i in range(10)]

def test_eighty_percent_qualifies_but_gaps_are_preserved():
 review={'checks':[{'criterion_id':str(i),'status':'SUPPORTED' if i<8 else 'GAP','reason':'Evidence'} for i in range(10)]}
 result=poc_report([{'route':'/','criteria':criteria(),'review':review}])
 assert result['coverage_percent']==80 and result['status']=='POC_TARGET_MET'
 assert len(result['gaps'])==2 and result['export_allowed']

def test_unknown_criteria_are_not_passed_and_partial_still_exports():
 result=poc_report([{'route':'/','criteria':criteria(),'review':{'checks':[]}}])
 assert result['coverage_percent']==0 and result['not_checked']==10
 assert result['status']=='PARTIAL_POC' and result['export_allowed']

def test_external_evidence_is_separate_from_applicable_frontend_score():
 review={'checks':[{'criterion_id':str(i),'status':'SUPPORTED' if i<8 else 'MANUAL_REVIEW'} for i in range(10)]}
 result=criterion_coverage(criteria(),review)
 assert result['percent']==100 and result['applicable']==8 and result['manual']==2

def test_latest_screen_review_replaces_old_outcome():
 initial={'route':'/','criteria':[{'id':'A'}],'review':{'checks':[{'criterion_id':'A','status':'GAP'}]}}
 fixed={'route':'/','criteria':[{'id':'A'}],'review':{'checks':[{'criterion_id':'A','status':'SUPPORTED'}]}}
 assert poc_report([initial,fixed])['passed']==1


def test_high_code_support_cannot_hide_failed_browser_behavior():
 review={'checks':[{'criterion_id':str(i),'status':'SUPPORTED'} for i in range(10)]}
 result=poc_report([{'route':'/','criteria':criteria(),'review':review}],journeys={'executed':True,'results':[{'status':'FAILED'}]})
 assert result['coverage_percent']==100 and result['status']=='PARTIAL_POC'
 assert result['functional_status']=='INCOMPLETE' and result['export_allowed']


def test_browser_planning_failure_remains_unknown_partial_not_success():
 result=poc_report([{'route':'/','criteria':criteria(),'review':{'checks':[{'criterion_id':str(i),'status':'SUPPORTED'} for i in range(10)]}}],journeys={'executed':False,'results':[]})
 assert result['status']=='PARTIAL_POC' and result['functional_status']=='NOT_CHECKED'
 assert result['export_allowed']

def test_unmapped_source_ui_obligations_keep_poc_label_partial():
 coverage={'status':'INCOMPLETE','registered_requirements':4,'unmapped_ui_obligations':[{'requirement_id':'FR-4','description':'Filter records'}]}
 result=poc_report([{'route':'/','criteria':criteria(),'review':{'checks':[{'criterion_id':str(i),'status':'SUPPORTED'} for i in range(10)]}}],source_coverage=coverage)
 assert result['status']=='PARTIAL_POC'
 assert result['source_coverage']['unmapped_ui_obligations'][0]['requirement_id']=='FR-4'


def test_visual_review_skipped_or_missing_state_is_explicit_in_run_summary():
 skipped=poc_report([],visual_review={'status':'SKIPPED','reason':'Configured model does not accept screenshots.','routes':[]})
 assert skipped['visual_review']['status']=='SKIPPED'
 assert 'screenshots' in skipped['visual_review']['reason']
 assert poc_report([])['visual_review']['status']=='NOT_RECORDED'
