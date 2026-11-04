import copy,hashlib,json
import pytest
from app.services.ui_bindings import binding_registry,compile_bound_actions


def artifacts():
    manifest={'pages':[{'route':'/','path':'index.html'},{'route':'/detail','path':'detail.html'}]}
    nav='<nav aria-label="Main navigation"><a href="index.html">List</a><a href="detail.html">Detail</a></nav>'
    marker=hashlib.sha256('/detail'.encode()).hexdigest()[:16]
    return {'pages.json':json.dumps(manifest),'index.html':nav+'<main><button id="create">Create</button></main>',
        'detail.html':nav+'<main><input id="code" data-srs-field="Code" readonly></main>',
        'app.js':'/*SCREEN_START:'+marker+'*/const selected=params.get("record");const item=data.records.find(row=>row.code===selected);/*SCREEN_END:'+marker+'*/'}


def test_navigation_compiles_to_actual_unique_link():
    registry=binding_registry(artifacts())
    result=compile_bound_actions({'journeys':[{'route':'/','steps':[{'action':'navigate','route':'/detail'}]}]},registry)
    step=result['journeys'][0]['steps'][0]
    assert step['action']=='click' and 'detail.html' in step['selector'] and step['binding_id'].startswith('navigation:')


def test_declared_reload_destination_becomes_real_navigation_without_changing_outcome():
    plan={'journeys':[{'route':'/','steps':[{'action':'reload'}, {'action':'expect_url','value':'detail.html','expected_behavior':'Required target'}]}]}
    result=compile_bound_actions(plan,binding_registry(artifacts()))
    assert result['journeys'][0]['steps'][0]['action']=='click'
    assert result['journeys'][0]['steps'][1]==plan['journeys'][0]['steps'][1]
    assert plan['journeys'][0]['steps'][0]['action']=='reload'


def test_generic_detail_link_cannot_establish_record_identity():
    plan={'journeys':[{'route':'/detail','steps':[{'action':'expect_value','selector':'#code','value':'R-1'}]}]}
    with pytest.raises(ValueError,match='no selected record'):compile_bound_actions(plan,binding_registry(artifacts()))


def test_typed_record_binding_preserves_required_outcome():
    step={'action':'expect_value','selector':'#code','value':'R-1'}
    plan={'journeys':[{'route':'/','steps':[{'action':'open_record','route':'/detail','record_query':{'record':['records',0,'code']}},step]}]}
    result=compile_bound_actions(plan,binding_registry(artifacts()))
    assert result['journeys'][0]['steps'][0]['record_query']=={'record':['records',0,'code']}
    assert result['journeys'][0]['steps'][1]['value']=='R-1'


@pytest.mark.parametrize('path',[['records',0,'name'],['__proto__','code'],['records',True,'code']])
def test_record_bindings_reject_wrong_identity_or_unsafe_paths(path):
    plan={'journeys':[{'route':'/','steps':[{'action':'open_record','route':'/detail','record_query':{'record':path}}]}]}
    with pytest.raises(ValueError):compile_bound_actions(plan,binding_registry(artifacts()))


def test_control_binding_cannot_be_used_on_another_page():
    registry=binding_registry(artifacts())
    identifier=next(key for key,c in registry['controls'].items() if c['selector']=='#code')
    with pytest.raises(ValueError,match='another route'):
        compile_bound_actions({'journeys':[{'route':'/','steps':[{'action':'fill','control_id':identifier,'value':'R-1'}]}]},registry)


def test_controls_compile_to_registered_selectors():
    registry=binding_registry(artifacts())
    identifier=next(key for key,c in registry['controls'].items() if c['selector']=='#create')
    result=compile_bound_actions({'journeys':[{'route':'/','steps':[{'action':'click','control_id':identifier}]}]},registry)
    assert result['journeys'][0]['steps'][0]['selector']=='#create'


def test_literal_record_value_has_actionable_path_correction():
    plan={'journeys':[{'route':'/','steps':[{'action':'open_record','route':'/detail','record_query':{'record':'R-1'}}]}]}
    with pytest.raises(ValueError,match='JSON array of literal mock property keys') as error:
        compile_bound_actions(plan,binding_registry(artifacts()))
    assert 'R-1' in str(error.value) and 'code' in str(error.value)


def test_unknown_direct_control_is_rejected_before_browser_execution():
    plan={'journeys':[{'route':'/','steps':[{'action':'click','selector':'#invented-filter'}]}]}
    with pytest.raises(ValueError,match='Unknown UI control') as error:
        compile_bound_actions(plan,binding_registry(artifacts()))
    assert '#create' in str(error.value) and 'Preserve the expected outcome' in str(error.value)


def test_reload_retains_record_context_and_is_not_navigation():
    plan={'journeys':[{'route':'/detail','query':{'record':'R-1'},'steps':[{'action':'reload'},{'action':'expect_value','selector':'#code','value':'R-1'}]}]}
    assert compile_bound_actions(plan,binding_registry(artifacts()))['journeys'][0]['steps'][0]['action']=='reload'


def test_registry_uses_react_hash_routes():
    files=artifacts();files['src/main.jsx']='export default {};'
    assert binding_registry(files)['pages'][1]['preview_path']=='index.html#/detail'
