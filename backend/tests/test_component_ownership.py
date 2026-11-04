import copy
import hashlib
import json
import pytest
from app.services import component_ownership as c
from app.services.task_contracts import screen_task_contract
from app.services.srs_contract import coverage_report


def screen():
 return {'route':'/','path':'index.html','title':'Landing','sections':['Brand block','Account details'],'fields':['Email'],'controls':[],'interactions':[],'requirement_ids':['source-X'],'element_ownership':[{'element_ref':'identity-1','route':'/','collection':'sections','index':0,'label':'Brand block','owner':'SHARED_LAYOUT','region':'header','source_quote':'Show the supplied brand mark in the header.','required_behavior':'Display supplied brand identity in header.'}]}


def test_shared_and_body_contracts_use_same_owner_without_special_label():
 original=screen();body=c.page_body_contract(original)
 assert body['sections']==['Account details'] and body['fields']==['Email']
 assert original['sections']==['Brand block','Account details']
 task=screen_task_contract(original,{'obligations':[]})
 assert not any(item['description']=='Brand block' for item in task['criteria'])
 assert c.shared_task_contract(original)['criteria'][0]['description']=='Display supplied brand identity in header.'


def test_shared_patches_preserve_body_and_require_unique_fragments():
 html='<header>Old brand</header><main><form>Email</form></main><footer>Contact</footer>'
 revised=c.apply_shared_patches(html,[{'old':'Old brand','new':'Approved brand'}])
 assert c.split_page_shell(revised)[1]==c.split_page_shell(html)[1]
 assert c.apply_shared_patches(html,[{'old':'<header>Old brand</header>','new':'<header>New brand</header>'}])=='<header>New brand</header><main><form>Email</form></main><footer>Contact</footer>'
 with pytest.raises(ValueError,match='outside main'):c.apply_shared_patches(html,[{'old':'Email','new':'Changed'}])
 with pytest.raises(ValueError):c.apply_shared_patches(html,[{'old':'missing','new':'changed'}])
 with pytest.raises(ValueError,match='nested site landmarks'):
  c.apply_shared_patches(html,[{'old':'Old brand','new':'<header>Nested brand</header>'}])
 with pytest.raises(ValueError,match='scripts or style blocks'):
  c.apply_shared_patches(html,[{'old':'Old brand','new':'<script>bad()</script>'}])


def test_coverage_uses_bound_shared_evidence_not_abstract_visible_label():
 s=screen();markup='<header>Example Authority</header><main>Account details Email</main><footer>Contact</footer>'
 before,_,after=c.split_page_shell(markup)
 evidence={'/':{'decision':'APPROVE','checks':[{'criterion_id':'identity-1','status':'SUPPORTED'}],'shell_fingerprint':hashlib.sha256((before+after).encode()).hexdigest()}}
 files={'index.html':markup,'shared-layout-review.json':json.dumps(evidence)}
 contract={'screens':[s],'requirements':[]}
 assert coverage_report(contract,files)['screens'][0]['missing_expected_labels']==[]
 files['index.html']=markup.replace('Example Authority','')
 assert 'Brand block' in coverage_report(contract,files)['screens'][0]['missing_expected_labels']


def test_react_shared_shell_is_recomposed_for_ownership_coverage():
 s=screen();before='<header>Example Authority</header>';after='<footer>Contact</footer>';main='<main>Account details Email</main>'
 markup=before+main+after
 evidence={'/':{'decision':'APPROVE','checks':[{'criterion_id':'identity-1','status':'SUPPORTED'}],'shell_fingerprint':hashlib.sha256((before+after).encode()).hexdigest()}}
 source='const pages='+json.dumps([{'route':'/','content':main}])+';const sharedShell='+json.dumps({'before':before,'after':after})+';'
 report=coverage_report({'screens':[s],'requirements':[]},{'src/main.jsx':source,'shared-layout-review.json':json.dumps(evidence)})
 assert report['screens'][0]['missing_expected_labels']==[]


def test_ownership_requires_exact_source_and_complete_element_coverage(monkeypatch,tmp_path):
 original=screen();original.pop('element_ownership')
 contract={'screens':[original],'requirements':[{'id':'source-X','text':'Show the supplied brand mark in the header.'}],'source_text':'Show the supplied brand mark in the header.'}
 def checked(config,stage,payload,validate,*args):
  assignments=[{'element_ref':e['element_ref'],'owner':'PAGE_BODY'} for e in payload['elements']]
  assignments[0].update(owner='SHARED_LAYOUT',region='header',source_quote=contract['source_text'],required_behavior='Display supplied mark')
  output={'assignments':assignments};validate(output);return output
 monkeypatch.setattr(c,'checked_request',checked)
 fixed=c.plan_component_ownership(contract,None,tmp_path,{})
 assert len(fixed['screens'][0]['element_ownership'])==3
 assert c.page_body_contract(fixed['screens'][0])['sections']==['Account details']
