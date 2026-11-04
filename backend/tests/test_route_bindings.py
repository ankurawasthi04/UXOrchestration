import json
from app.services.contract_generation import bind_screen_query_parser
from app.services.generation import generate_project
from app.services.refinement import embedded_pages
from app.services.journey_oracle import bind_assertions


def test_nested_react_route_uses_manifest_destination_from_its_task_entry():
    manifest=[{'title':'Home','route':'/','path':'index.html'},{'title':'Record','route':'/records/detail','path':'record.html'}]
    files=generate_project('Show records.','STANDARD',{'ui_technology':'REACT','page_manifest':manifest})
    pages,_,_=embedded_pages(files['src/main.jsx'])
    home=next(page for page in pages if page['route']=='/')
    assert 'href="#/records/detail"' in home['content']
    assert all('href="#/record"' not in page['content'] for page in pages)


def test_react_query_parser_keeps_html_and_explicit_hash_parsing_unchanged():
    code='const p=new URLSearchParams(window.location.search);'
    assert bind_screen_query_parser(code,'HTML')==code
    assert "location.hash.split('?')[1]" in bind_screen_query_parser(code,'REACT')
    hash_code="new URLSearchParams(location.hash.split('?')[1] || '')"
    assert bind_screen_query_parser(hash_code,'REACT')==hash_code


def test_html_path_assertion_binds_to_react_route_without_losing_record_id():
    plan={'journeys':[{'route':'/records/detail','steps':[{'action':'expect_url','value':'record.html?id=R-001'}]}]}
    files={'pages.json':json.dumps({'technology':'REACT','pages':[{'route':'/records/detail','path':'record.html'}]}),'record.html':'<p>Record</p>'}
    bind_assertions(plan,files)
    assert plan['journeys'][0]['steps'][0]['value']=='index.html#/records/detail?id=R-001'


def test_unsupported_text_selector_preserves_the_expected_literal():
    plan={'journeys':[{'route':'/','steps':[{'action':'expect_visible','selector':'td:contains("Example record")'}]}]}
    bind_assertions(plan,{})
    assert plan['journeys'][0]['steps'][0]['selector']=='td:has-text("Example record")'


def test_generated_identifier_expectation_cannot_be_invented():
    import pytest
    from app.services.journey_oracle import validate_scenarios
    files={'app.js':'const record={id:Date.now(),name:input.value};','mock-data.json':'{"collections":{"records":[]}}'}
    plan={'journeys':[{'case_id':'view','status':'AUTOMATED','scenario':'SUCCESS','source_quote':'Create a record and show its reference.',
                      'steps':[{'action':'expect_mock_state','path':['collections','records'],'value':{'id':123456}}]}]}
    with pytest.raises(ValueError,match='invented fixed literal'):
        validate_scenarios(plan,files)


def test_reload_cannot_disguise_cross_page_navigation():
    import pytest
    from app.services.journey_validation import validate_plan
    spec={'obligations':[{'id':'O','verification':'USER_JOURNEY','routes':['/']}],'screens':[{'route':'/'}]}
    plan={'journeys':[{'obligation_id':'O','route':'/','status':'AUTOMATED','steps':[{'action':'reload','selector':'/other'}, {'action':'expect_visible','selector':'#record','expected_behavior':'Show record'}]}]}
    with pytest.raises(ValueError,match='reload refreshes'):
        validate_plan(plan,spec)


def test_generated_id_binding_keeps_required_field_values_and_source_ids():
    files={'app.js':'const record={id:Date.now(),name:input.value};','mock-data.json':'{"records":[]}','pages.json':'{"pages":[]}'}
    plan={'journeys':[{'route':'/','source_quote':'Create a record.','steps':[{'action':'expect_mock_state','path':['records'],'value':{'id':123456,'name':'Required name'}}]}]}
    bind_assertions(plan,files,'Create a record.')
    assert plan['journeys'][0]['steps'][0]['value']=={'id':{'$generated_scalar':True},'name':'Required name'}
    explicit={'journeys':[{'route':'/','source_quote':'Record id 123456.','steps':[{'action':'expect_mock_state','path':['records'],'value':{'id':123456}}]}]}
    bind_assertions(explicit,files,'Record id 123456.')
    assert explicit['journeys'][0]['steps'][0]['value']=={'id':123456}


def test_generated_marker_cannot_replace_source_input_assertions():
    import pytest
    from app.services.journey_oracle import validate_scenarios
    plan={'journeys':[{'case_id':'c','status':'AUTOMATED','scenario':'SUCCESS','steps':[{'action':'expect_mock_state','path':['records'],'value':{'name':{'$generated_scalar':True}}}]}]}
    with pytest.raises(ValueError,match='only for runtime-generated'):
        validate_scenarios(plan,{'app.js':'const r={id:Date.now()};'})


def test_ambiguous_header_footer_link_uses_unique_main_navigation():
    html='<nav aria-label="Main navigation"><a href="#/">Home</a></nav><nav aria-label="Footer navigation"><a href="#/">Home</a></nav>'
    plan={'journeys':[{'route':'/','steps':[{'action':'click','selector':'a[href="#/"]'}]}]}
    files={'pages.json':'{"pages":[{"route":"/","path":"index.html"}]}','index.html':html}
    bind_assertions(plan,files)
    assert plan['journeys'][0]['steps'][0]['selector']=='nav[aria-label="Main navigation"] a[href="#/"]'


def test_whole_object_expectation_does_not_hide_empty_record_prerequisite():
    import pytest
    from app.services.journey_oracle import validate_form_inventory
    files={'mock-data.json':'{"roles":[],"collections":{"records":[]}}'}
    plan={'journeys':[{'case_id':'view','route':'/records','status':'AUTOMATED','steps':[{'action':'expect_mock_state','path':[], 'value':{'collections':{'records':[{'name':'Required name'}]}}}]}]}
    with pytest.raises(ValueError,match='starts empty'):
        validate_form_inventory(plan,files)
