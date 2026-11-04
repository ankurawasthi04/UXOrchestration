"""POC delivery measures coverage without claiming complete implementation."""
TARGET=80

def criterion_coverage(criteria,review):
    latest={check['criterion_id']:check for check in review.get('checks',[]) if isinstance(check,dict) and 'criterion_id' in check}
    rows=[]
    for criterion in criteria:
        check=latest.get(criterion['id'],{})
        rows.append({'id':criterion['id'],'description':criterion.get('description'),'status':check.get('status','NOT_CHECKED'),'reason':check.get('reason','Independent review did not establish this criterion.')})
    applicable=[row for row in rows if row['status']!='MANUAL_REVIEW']
    passed=sum(row['status']=='SUPPORTED' for row in applicable)
    percent=round(100*passed/len(applicable),1) if applicable else None
    return {'percent':percent,'target_percent':TARGET,'passed':passed,'applicable':len(applicable),'gaps':sum(row['status']=='GAP' for row in applicable),'not_checked':sum(row['status'] not in ('SUPPORTED','GAP') for row in applicable),'manual':len(rows)-len(applicable),'criteria':rows}

def poc_report(reviews,warnings=None,journeys=None,source_coverage=None,plan_review=None,visual_review=None):
    rows=[]
    for item in reviews:
        for row in criterion_coverage(item['criteria'],item.get('review',{}))['criteria']:rows.append({**row,'route':item['route']})
    unique={(row['route'],row['id']):row for row in rows}
    applicable=[row for row in unique.values() if row['status']!='MANUAL_REVIEW']
    passed=sum(row['status']=='SUPPORTED' for row in applicable)
    percent=round(100*passed/len(applicable),1) if applicable else None
    browser=(journeys or {}).get('results',[])
    not_executed=journeys is not None and not journeys.get('executed')
    failed=any(r.get('status')=='FAILED' for r in browser)
    untested=any(r.get('status') in ('MANUAL','NOT_TESTED') for r in browser)
    unfinished=any(w.get('incomplete') for w in (warnings or []) if isinstance(w,dict))
    functional_incomplete=journeys is not None and (not_executed or failed or untested)
    source_incomplete=isinstance(source_coverage,dict) and source_coverage.get('status')=='INCOMPLETE'
    functional_status=('NOT_CHECKED' if not_executed else 'INCOMPLETE' if failed else 'PARTIAL' if untested else 'CHECKED') if journeys is not None else 'NOT_CHECKED'
    return {'policy':'POC','functional_status':functional_status,'source_coverage':source_coverage or {'status':'NOT_ESTABLISHED','note':'Semantic source inventory was unavailable; source completeness is not claimed.'},'plan_review':plan_review or {'status':'NOT_RECORDED'},'visual_review':visual_review or {'status':'NOT_RECORDED','reason':'No visual-review result was saved for this run.'},'status':'POC_TARGET_MET' if percent is not None and percent>=TARGET and not functional_incomplete and not unfinished and not source_incomplete else 'PARTIAL_POC','coverage_percent':percent,'target_percent':TARGET,'coverage_basis':'Independent per-screen code review plus source-derived browser journeys and semantic source-obligation mapping when available; not backend verification or DBIM/GIGW certification. Unchecked criteria are not passed.','passed':passed,'applicable':len(applicable),'not_checked':sum(row['status'] not in ('SUPPORTED','GAP') for row in applicable),'gaps':[row for row in unique.values() if row['status']!='SUPPORTED'],'manual':[row for row in unique.values() if row['status']=='MANUAL_REVIEW'],'warnings':warnings or [],'browser_results':(journeys or {}).get('results',[]),'export_allowed':True}
