import json
import pytest
from app.services import production_pipeline as p
from app.services.source_interpretation import table_candidates,interpret_source


def contract():
    text='Show submission status. Deliver messages securely.'
    return {'source_text':text,'source_layout':'','screens':[{'route':'/','interactions':[]}],
            'requirements':[{'id':'X-1','text':text,'kind':'UI','routes':['/']}]}


def parts():
    return {'requirements':[{'id':'X-1','parts':[
        {'kind':'UI','description':'Show status','source_quote':'Show submission status.','routes':['/']},
        {'kind':'SERVICE','description':'Secure real delivery','source_quote':'Deliver messages securely.','routes':[]}]}]}


def provider(monkeypatch,responses):
    responses=iter(responses)
    monkeypatch.setattr(p,'_provider_request',lambda *a,**kw:(json.dumps(next(responses)),{}))


def test_mixed_requirement_preserves_frontend_and_external_obligations(monkeypatch,tmp_path):
    c=contract();provider(monkeypatch,[parts()]);c['semantic_interpretation']=interpret_source(c,None,tmp_path,{})
    spec=p.build_specification(c,'STANDARD',{'findings':[]})
    assert [(o['requirement_id'],o['kind']) for o in spec['obligations'] if o['requirement_id'] is not None]==[('X-1','UI'),('X-1','SERVICE')]
    journeys=[o for o in spec['obligations'] if o['verification']=='USER_JOURNEY']
    assert len(journeys)==1 and journeys[0]['source_reference']['source_obligation_id']=='X-1:part-1'
    assert spec['obligations'][1]['routes']==[]


def test_part_cannot_cite_unrelated_source_requirement(monkeypatch,tmp_path):
    c=contract();c['source_text']+=' Unrelated text.'
    invalid=parts();invalid['requirements'][0]['parts'][0]['source_quote']='Unrelated text.'
    provider(monkeypatch,[invalid,invalid])
    with pytest.raises(ValueError,match='referenced source requirement'):interpret_source(c,None,tmp_path,{})


def test_table_candidates_do_not_depend_on_specific_headers_or_id_prefixes():
    text='Reference | Label | Amount\nXYZ | Some record | 7\n\nID | Expected result\nT-1 | Required error'
    found=table_candidates(text)
    assert len(found)==2 and found[0]['source_quote'].startswith('Reference')


def test_semantic_domain_records_exclude_governance(monkeypatch,tmp_path):
    c=contract();c['source_layout']='Code | Name\nQZ | Widget\n\nCode | Decision\nR-01 | Owner to approve'
    tables=table_candidates(c['source_layout'])
    classified={'tables':[
        {'id':tables[0]['id'],'kind':'DOMAIN_RECORDS','identity_column':'Code','reason':'Supplied item','records':[{'id':'QZ','fields':{'Name':'Widget'}}]},
        {'id':tables[1]['id'],'kind':'GOVERNANCE','reason':'Owner decision','records':[]}]}
    provider(monkeypatch,[parts(),classified])
    result=interpret_source(c,None,tmp_path,{})
    assert [r['id'] for r in result['records']]==['QZ']


def test_uncertain_extraction_blocks_instead_of_inventing_records(monkeypatch,tmp_path):
    c=contract();c['source_layout']='Label | Value\nUnknown | Truncated'
    table=table_candidates(c['source_layout'])[0]
    provider(monkeypatch,[parts(),{'tables':[{'id':table['id'],'kind':'UNCERTAIN','reason':'Review truncated original table','records':[]}]}])
    with pytest.raises(ValueError,match='requires review'):interpret_source(c,None,tmp_path,{})


def test_identity_column_can_appear_anywhere():
    from app.services.source_interpretation import exact_table_records
    candidate=table_candidates('Name | Ref | Quantity\nWidget | Z7 | 5')[0]
    assert exact_table_records(candidate,'Ref')==[{'id':'Z7','fields':{'Name':'Widget','Quantity':'5'}}]


def test_semantic_classifier_cannot_omit_a_domain_record(monkeypatch,tmp_path):
    c=contract();c['source_layout']='Code | Name\nQZ | Widget\nQY | Another'
    table=table_candidates(c['source_layout'])[0]
    invalid={'tables':[{'id':table['id'],'kind':'DOMAIN_RECORDS','identity_column':'Code','reason':'Items','records':[{'id':'QZ','fields':{'Name':'Widget'}}]}]}
    provider(monkeypatch,[parts(),invalid])
    result=interpret_source(c,None,tmp_path,{})
    assert result['records']==[{'id':'QZ','fields':{'Name':'Widget'}},{'id':'QY','fields':{'Name':'Another'}}]


def test_source_blocks_cover_non_whitespace_without_cutting_normal_lines():
    from app.services.source_interpretation import source_blocks
    source='First requirement.\nSecond requirement.\n  \nLast requirement.'
    blocks=source_blocks(source,25)
    covered={i for b in blocks for i in range(b['start'],b['end'])}
    assert all(i in covered for i,c in enumerate(source) if not c.isspace())
    assert all(source[b['start']:b['end']]==b['text'] for b in blocks)


def test_semantic_register_keeps_unusual_ids_and_unnumbered_requirements(monkeypatch,tmp_path):
    from app.services.source_interpretation import register_source
    source='A.7 Show items.\nAllow filtering.\nSample P-001 Widget.'
    provider(monkeypatch,[{'disposition':'MIXED','reason':'Behaviours and sample record','requirements':[
        {'source_id':'A.7','source_quote':'Show items.'},{'source_id':None,'source_quote':'Allow filtering.'}]}])
    result=register_source(source,None,tmp_path,{})
    assert 'A.7' in result['requirements'] and 'P-001' not in result['requirements']
    anonymous=next(r for key,r in result['requirements'].items() if key!='A.7')
    assert source[anonymous['source_start']:anonymous['source_end']]=='Allow filtering.'


def test_semantic_register_rejects_invented_quote_and_uncertainty(monkeypatch,tmp_path):
    from app.services.source_interpretation import register_source
    invalid={'disposition':'REQUIREMENTS','reason':'Behaviour','requirements':[{'source_id':None,'source_quote':'Invented behaviour.'}]}
    provider(monkeypatch,[invalid,invalid,invalid])
    with pytest.raises(ValueError,match='continuous source excerpt'):register_source('Show items.',None,tmp_path,{})
    provider(monkeypatch,[{'disposition':'UNCERTAIN','reason':'Truncated extraction','requirements':[]}])
    with pytest.raises(ValueError,match='requires review'):register_source('Truncated',None,tmp_path,{})


def test_traceability_blocks_omitted_inventory_requirement():
    c=contract();c['source_inventory']={'requirements':{'X-1':{},'Unnumbered-2':{}},'blocks':[]}
    spec=p.build_specification(c,'DBIM',{'findings':[]})
    assert spec['gate']=='BLOCKED'
    assert 'Source requirement omitted from plan: Unnumbered-2' in spec['traceability']['issues']


def test_traceability_blocks_missing_disposition_and_unknown_ui_route():
    c=contract();c['semantic_interpretation']={'requirements':[]}
    c['requirements'][0]['routes']=['/invented']
    spec=p.build_specification(c,'STANDARD',{'findings':[]})
    assert spec['gate']=='BLOCKED'
    assert any('semantic disposition' in issue for issue in spec['traceability']['issues'])
    assert any('valid implementing screens' in issue for issue in spec['traceability']['issues'])


def test_source_quote_whitespace_is_rematerialized_from_original(monkeypatch,tmp_path):
    from app.services.source_interpretation import register_source
    source='A.7 Show\n   inventory items.'
    provider(monkeypatch,[{'disposition':'REQUIREMENTS','reason':'List behaviour','requirements':[{'source_id':'A.7','source_quote':'Show inventory items.'}]}])
    row=register_source(source,None,tmp_path,{})['requirements']['A.7']
    assert row['text']=='Show\n   inventory items.'
    assert source[row['source_start']:row['source_end']]==row['text']


def test_source_quote_paraphrase_still_rejected():
    from app.services.source_interpretation import exact_excerpt
    with pytest.raises(ValueError,match='paraphrases'):exact_excerpt('Display the inventory.','Show the inventory.')

def test_unmapped_ui_is_repaired_to_existing_screen_without_dropping_service(monkeypatch,tmp_path):
    c=contract();draft=parts();draft['requirements'][0]['parts'][0]['routes']=[]
    repair={'screens':[],'mappings':[{'id':'X-1','part_index':0,'routes':['/'],'reason':'Existing status screen supports this obligation'}]}
    provider(monkeypatch,[draft,repair])
    result=interpret_source(c,None,tmp_path,{})
    assert result['requirements'][0]['parts'][0]['routes']==['/']
    assert result['requirements'][0]['parts'][1]['kind']=='SERVICE'
    assert len(c['screens'])==1
    assert c['screens'][0]['requirement_ids']==['X-1']
    assert c['source_route_repairs'][0]==repair


def test_unmapped_ui_can_add_complete_source_backed_screen(monkeypatch,tmp_path):
    c=contract();draft=parts();draft['requirements'][0]['parts'][0]['routes']=[]
    screen={'title':'Submission status','route':'/status','audience':'public','sections':['Status'],'fields':[],'controls':['View status'],'interactions':['Show submission status.'],'states':['Status available'],'requirement_ids':['X-1'],'source_evidence':[{'requirement_id':'X-1','source_quote':'Show submission status.'}]}
    repair={'screens':[screen],'mappings':[{'id':'X-1','part_index':0,'routes':['/status'],'reason':'Missing source-required status task'}]}
    provider(monkeypatch,[draft,repair])
    original=c['screens'][0].copy()
    result=interpret_source(c,None,tmp_path,{})
    assert c['screens'][0]==original
    assert c['screens'][1]['path']=='status.html'
    assert result['requirements'][0]['parts'][0]['routes']==['/status']
    assert set(c['requirements'][0]['routes'])=={'/','/status'}


def test_route_repair_rejects_unregistered_routes_and_preserves_contract(monkeypatch,tmp_path):
    import copy
    c=contract();original=copy.deepcopy(c);draft=parts();draft['requirements'][0]['parts'][0]['routes']=[]
    invalid={'screens':[],'mappings':[{'id':'X-1','part_index':0,'routes':['/invented'],'reason':'Unsupported'}]}
    provider(monkeypatch,[draft,invalid,invalid,invalid])
    with pytest.raises(ValueError,match='registered implementing routes'):interpret_source(c,None,tmp_path,{})
    assert c==original


def test_route_repair_cannot_drop_ui_part(monkeypatch,tmp_path):
    c=contract();draft=parts();draft['requirements'][0]['parts'][0]['routes']=[]
    invalid={'screens':[],'mappings':[]}
    provider(monkeypatch,[draft,invalid,invalid,invalid])
    with pytest.raises(ValueError,match='every unresolved UI part'):interpret_source(c,None,tmp_path,{})

def test_external_route_conflict_is_semantically_split_not_silently_dropped(monkeypatch,tmp_path):
    c=contract();draft=parts();draft['requirements'][0]['parts']=[{'kind':'SERVICE','description':'Mixed obligation','source_quote':c['source_text'],'routes':['/']}]
    repaired={'parts':[
        {'kind':'UI','description':'Show status','source_quote':'Show submission status.','routes':['/'],'reason':'Visible status'},
        {'kind':'SERVICE','description':'Secure delivery','source_quote':'Deliver messages securely.','routes':[],'reason':'Real delivery guarantee'}]}
    provider(monkeypatch,[draft,repaired])
    result=interpret_source(c,None,tmp_path,{})
    assert [(p['kind'],p['routes']) for p in result['requirements'][0]['parts']]==[('UI',['/']),('SERVICE',[])]
    assert c['source_classification_repairs'][0]['original_part_index']==0


def test_service_only_repair_preserves_unaffected_ui_in_code(monkeypatch,tmp_path):
    import copy
    c=contract();draft=parts();original_ui=copy.deepcopy(draft['requirements'][0]['parts'][0]);draft['requirements'][0]['parts'][1]['routes']=['/']
    repaired={'parts':[{**draft['requirements'][0]['parts'][1],'routes':[],'reason':'Real secure delivery requires service evidence'}]}
    provider(monkeypatch,[draft,repaired])
    result=interpret_source(c,None,tmp_path,{})
    assert result['requirements'][0]['parts'][0]==original_ui
    assert result['requirements'][0]['parts'][1]['routes']==[]


def test_external_repair_cannot_cite_unrelated_requirement(monkeypatch,tmp_path):
    c=contract();draft=parts();draft['requirements'][0]['parts'][1]['routes']=['/']
    invalid={'parts':[{**draft['requirements'][0]['parts'][0],'source_quote':'Invented source requirement.','reason':'Unrelated source'}]}
    provider(monkeypatch,[draft,invalid,invalid,invalid])
    with pytest.raises(ValueError,match='paraphrases'):interpret_source(c,None,tmp_path,{})


def test_repair_can_use_another_exact_clause_of_same_requirement(monkeypatch,tmp_path):
    c=contract();draft=parts();draft['requirements'][0]['parts']=[{**draft['requirements'][0]['parts'][0],'kind':'SERVICE'}]
    repaired={'parts':[
        {'kind':'UI','description':'Status','source_quote':'Show submission status.','routes':['/'],'reason':'Visible UI'},
        {'kind':'SERVICE','description':'Delivery','source_quote':'Deliver messages securely.','routes':[],'reason':'Another exact clause of the same requirement'}]}
    provider(monkeypatch,[draft,repaired])
    result=interpret_source(c,None,tmp_path,{})
    assert len(result['requirements'][0]['parts'])==2

def test_operational_gap_correction_does_not_invent_admin_screen(monkeypatch,tmp_path):
    c=contract();c['source_text']='Recovery exercises meet approved targets.';c['requirements'][0]['text']=c['source_text']
    draft={'requirements':[{'id':'X-1','parts':[{'kind':'UI','description':'Recovery guarantees','source_quote':c['source_text'],'routes':[]}]}]}
    repair={'screens':[],'mappings':[{'id':'X-1','part_index':0,'kind':'MANUAL','routes':[],'reason':'Recovery exercise evidence is an operational obligation without a source-required UI'}]}
    provider(monkeypatch,[draft,repair])
    result=interpret_source(c,None,tmp_path,{})
    assert result['requirements'][0]['parts'][0]['kind']=='MANUAL'
    assert len(c['screens'])==1
    assert c['source_route_repairs'][0]==repair

def test_classification_precedes_routes_and_preserves_global_constraints(monkeypatch,tmp_path):
    from app.services.source_interpretation import classify_inventory
    inventory={'requirements':{'task':{'id':'task','text':'Users enter a name.'},'scope':{'id':'scope','text':'No staff administration screens are required.'}}}
    classified={'requirements':[
        {'id':'task','parts':[{'kind':'UI','scope':'INTERACTION','description':'Enter name','source_quote':'Users enter a name.','routes':['/invented']}]},
        {'id':'scope','parts':[{'kind':'UI','scope':'GLOBAL_CONSTRAINT','description':'Exclude staff screens','source_quote':'No staff administration screens are required.'}]}]}
    provider(monkeypatch,[classified])
    result=classify_inventory(inventory,None,tmp_path,{})
    assert result['requirements']['task']['kind']=='UI'
    assert 'routes' not in result['interpretations'][0]['parts'][0]
    assert result['requirements']['scope']['obligation_parts'][0]['scope']=='GLOBAL_CONSTRAINT'


def test_preclassified_global_constraint_binds_existing_screens_without_model(monkeypatch,tmp_path):
    c=contract();c['source_inventory']={'interpretations':[{'id':'X-1','parts':[{'kind':'UI','scope':'GLOBAL_CONSTRAINT','description':'Existing screen restriction','source_quote':c['source_text']}]}]}
    monkeypatch.setattr(p,'_provider_request',lambda *a,**kw:pytest.fail('No screen-planning request is needed for a global constraint'))
    result=interpret_source(c,None,tmp_path,{})
    assert result['requirements'][0]['parts'][0]['routes']==['/']
    assert len(c['screens'])==1


def test_failed_batch_splits_into_code_owned_single_obligation_bindings(monkeypatch,tmp_path):
    from app.services.source_interpretation import repair_ui_routes
    from app.services import production_pipeline as pipeline
    c=contract();c['source_text']='Show submission status. Show its timestamp.';c['requirements'][0]['text']=c['source_text']
    rows=[{'id':'X-1','parts':[
        {'kind':'UI','description':'Show status','source_quote':'Show submission status.','routes':[]},
        {'kind':'UI','description':'Show timestamp','source_quote':'Show its timestamp.','routes':[]}]}]
    counts=[]
    def provider(configuration,messages,*a,**k):
        payload=json.loads(messages[1]['content']);counts.append(len(payload['unmapped_ui_parts']))
        if len(payload['unmapped_ui_parts'])>1:return json.dumps({'screens':[],'mappings':[]}),{}
        return json.dumps({'screens':[],'mapping':{'kind':'UI','routes':['/'],'reason':'The existing screen implements this original obligation'}}),{}
    monkeypatch.setattr(pipeline,'_provider_request',provider)
    repair_ui_routes(c,rows,None,tmp_path,{})
    assert counts==[2,2,2,1,1]
    assert [part['routes'] for part in rows[0]['parts']]==[['/'],['/']]
    assert [part['description'] for part in rows[0]['parts']]==['Show status','Show timestamp']
    assert len(c['source_route_repairs'])==2


def test_part_reference_is_bound_to_original_index_by_code(monkeypatch,tmp_path):
    from app.services.source_interpretation import repair_ui_routes
    from app.services import production_pipeline as pipeline
    c=contract();rows=[{'id':'X-1','parts':[{'kind':'SERVICE','description':'Delivery','source_quote':'Deliver messages securely.','routes':[]},
        {'kind':'UI','description':'Status','source_quote':'Show submission status.','routes':[]}]}]
    def provider(configuration,messages,*a,**k):
        payload=json.loads(messages[1]['content']);reference=payload['unmapped_ui_parts'][0]['part_ref']
        return json.dumps({'screens':[],'mappings':[{'part_ref':reference,'routes':['/'],'reason':'Existing status screen'}]}),{}
    monkeypatch.setattr(pipeline,'_provider_request',provider)
    repair_ui_routes(c,rows,None,tmp_path,{})
    assert rows[0]['parts'][0]['routes']==[]
    assert rows[0]['parts'][1]['routes']==['/']
    assert c['source_route_repairs'][0]['mappings'][0]['part_index']==1


def test_shared_workflow_is_assigned_to_its_owner_not_every_page(monkeypatch,tmp_path):
    from app.services import source_interpretation as module
    c={'screens':[{'route':'/','title':'Public home','interactions':['Publish approved content.','Search services']},{'route':'/editor','title':'Content editor','interactions':['Publish approved content.']}], 'semantic_interpretation':{'requirements':[{'id':'SOURCE-ANY','parts':[{'scope':'GLOBAL_CONSTRAINT','kind':'UI','description':'Publish approved content.','source_quote':'Publish approved content.','routes':['/','/editor']}]}]}}
    def checked(config,stage,payload,validate,*args):
        output={'mappings':[{'part_ref':'0','kind':'UI','routes':['/editor'],'reason':'The source publishing task belongs to the editor.'}]};validate(output);return output
    monkeypatch.setattr(module,'checked_request',checked)
    revised=module.refine_shared_applicability(c,None,tmp_path,{})
    assert revised['semantic_interpretation']['requirements'][0]['parts'][0]['routes']==['/editor']
    assert revised['screens'][0]['interactions']==['Search services']
    assert c['screens'][0]['interactions']==['Publish approved content.','Search services']
