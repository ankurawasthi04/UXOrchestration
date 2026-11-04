import json
from app.services.compatibility import compatibility_report, RULES

def state(markup,tech='HTML'):
 files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),'styles.css':':root{--primary:#162F6A}body{font-family:"Noto Sans"}'}
 if tech=='REACT':files['src/main.jsx']='const pages='+json.dumps([{'route':'/','content':markup}])+';'
 else:files['index.html']=markup
 return {'generated_files':files,'findings':[]}

def test_react_pages_are_inspected_and_missing_elements_are_named():
 r=compatibility_report(state('<html lang="en"><header></header><main><img src="a.png"></main><footer></footer></html>','REACT'),'REACT','DBIM')
 assert r['inspected_page_count']==1
 assert any(f['status']=='NON_COMPLIANT' and f['clause']=='5.2.1' for f in r['findings'])
 assert any(f['status']=='MISSING' and f['title']=='Footer: Privacy policy' for f in r['findings'])
 assert any(f['status']=='PASSED' and f['title']=='Header presence' for f in r['findings'])
 assert all(f['source_url'].startswith('https://dbimtoolkit.') and f['source_pages'] for f in r['findings'])
 assert not r['complete_compliance_verified']
 assert any(f['status']=='NOT_CHECKED' and f['title']=='Rendered text contrast' for f in r['findings'])

def test_react_shared_shell_is_included_in_each_route_compatibility_check():
 files={'pages.json':json.dumps({'pages':[{'route':'/','path':'index.html'}]}),
        'src/main.jsx':'const pages='+json.dumps([{'route':'/','content':'<main><h1>Home</h1></main>'}])+';const sharedShell='+json.dumps({'before':'<header><nav aria-label="Main navigation"></nav></header>','after':'<footer><a href="privacy-policy.html">Privacy policy</a></footer>'})+';'}
 result=compatibility_report({'generated_files':files,'findings':[]},'REACT','DBIM')
 assert next(f for f in result['findings'] if f['title']=='Header presence')['status']=='PASSED'
 assert next(f for f in result['findings'] if f['title']=='Footer presence')['status']=='PASSED'
 assert next(f for f in result['findings'] if f['title']=='Footer: Privacy policy')['status']=='PASSED'

def test_reports_are_recomputed_from_source_and_standard_has_no_dbim_results():
 a=compatibility_report(state('<html><main></main></html>'),'HTML','STANDARD')
 b=compatibility_report(state('<html lang="en"><main></main></html>'),'HTML','STANDARD')
 assert a['source_fingerprint']!=b['source_fingerprint']
 assert not a['summaries']['DBIM']
 assert {f['clause'] for f in a['findings']}=={r['reference'] for r in RULES.values() if r.get('standard')=='gigw'}
 assert next(f for f in a['findings'] if f['title']=='Declared page language')['status']=='MISSING'
 assert next(f for f in b['findings'] if f['title']=='Declared page language')['status']=='PASSED'

def test_unknown_react_layout_is_not_silently_passed():
 data=state('','REACT');data['generated_files']['src/main.jsx']='export default function App(){return <div/>}'
 r=compatibility_report(data,'REACT','DBIM')
 assert r['inspected_page_count']==0
 assert not any(f['status']=='PASSED' and f['page']=='/' for f in r['findings'])


def test_react_language_uses_the_shared_document():
    data=state('<header></header><main></main>','REACT')
    data['generated_files']['index.html']='<html lang="en"><div id="root"></div></html>'
    r=compatibility_report(data,'REACT','DBIM')
    assert next(f for f in r['findings'] if f['title']=='Declared page language')['status']=='PASSED'


def test_font_alias_is_resolved_from_selected_assets():
    data=state('<html lang="en"><main></main></html>')
    data['assets']=[{'filename':'NotoSans-Regular.ttf','path':'assets/font.ttf'}]
    data['generated_files']['styles.css']='@font-face{font-family:ProjectFont;src:url(assets/font.ttf)}body{font-family:ProjectFont}'
    r=compatibility_report(data,'HTML','DBIM')
    assert next(f for f in r['findings'] if f['title']=='Noto Sans font declaration')['status']=='PASSED'


def test_clause_counts_do_not_certify_repeated_source_subchecks():
    data=state('<html lang="en"><header></header><main></main><footer></footer></html>')
    r=compatibility_report(data,'HTML','DBIM')
    assert r['clause_summaries']['DBIM'].get('PASSED',0)==0
    clause=next(c for c in r['clauses'] if c['standard']=='DBIM' and c['clause']=='5.4')
    assert clause['status']=='PARTLY_CHECKED' and clause['passed_subchecks']==1
    assert not r['runtime_validation_executed']
    assert any(f['title']=='Rendered text contrast' for f in r['priority_review'])


def test_website_scope_excludes_other_platforms_but_keeps_responsive_rules():
    data=state('<html lang="en"><header></header><main></main><footer></footer></html>')
    data['execution_plan']={'identity':{'organisation_type':'central'}}
    r=compatibility_report(data,'HTML','DBIM')
    refs={f['clause'] for f in r['findings'] if f['standard']=='DBIM'}
    assert '4.3.2' in refs and '7.2.1' in refs
    assert not any(ref=='C' or ref.startswith(('C.','D.')) or ref=='D' for ref in refs)
    assert '3.0' not in refs
    assert '5.4.1' in refs and '5.4.2' not in refs and '5.4.3' not in refs
    assert any(x['clause']=='D.1.1' and x['reason'] for x in r['excluded_rules'])
    assert any(f['clause']=='5.3.2' and f['status']=='MANUAL_REVIEW' for f in r['findings'])
    assert any(f['clause']=='E' and f['status']=='MANUAL_REVIEW' for f in r['findings'])


def test_unknown_identity_retains_conditional_ministry_requirements():
    r=compatibility_report(state('<html lang="en"><main></main></html>'),'HTML','DBIM')
    f=next(f for f in r['findings'] if f['clause']=='A.4.1.2')
    assert f['applicability']=='CONDITIONAL'
    assert all(any(f['clause']==ref for f in r['findings']) for ref in ['5.4.1','5.4.2','5.4.3'])
