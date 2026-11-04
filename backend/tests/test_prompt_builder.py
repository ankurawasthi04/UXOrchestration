from app.services.prompt_builder import build_agent_prompts


def test_prompt_builder_compiles_srs_scoped_briefs_for_any_route_count():
    contract={'screens':[
        {'route':'/inventory','title':'Inventory','audience':'staff','requirement_ids':['INV-01'],
         'sections':['Current stock'],'fields':['Quantity'],'controls':['Save receipt'],
         'interactions':['Record receipt'],'states':['Saved']},
        {'route':'/reports','title':'Reports','audience':'staff','requirement_ids':['REP-02'],
         'sections':['Monthly summary'],'fields':['Period'],'controls':['Export'],
         'interactions':['Filter by period'],'states':['No results']},
    ],'requirements':[
        {'id':'INV-01','text':'Staff can record received quantities.','routes':['/inventory']},
        {'id':'REP-02','text':'Staff can filter reports by period.','routes':['/reports']},
    ]}
    package=build_agent_prompts(contract,'STANDARD','HTML','Keep prompts concise.')
    assert package['builder']=='Prompt Builder Agent'
    assert set(package['route_prompts'])=={'/inventory','/reports'}
    assert package['route_prompts']['/inventory']['task_brief']['source_requirements']==[
        {'id':'INV-01','source_excerpt':'Staff can record received quantities.'}]
    assert 'Keep prompts concise.' in package['global_brief']['agent_builder_guidance']
    assert 'movie' not in str(package).lower()


def test_prompt_builder_uses_mode_specific_visual_direction_without_changing_srs_scope():
    contract={'public_title':'A portal','source_text':'A public portal for citizens.','screens':[{'route':'/','title':'Portal','requirement_ids':[]}], 'requirements':[]}
    standard=build_agent_prompts(contract,'STANDARD')
    dbim=build_agent_prompts(contract,'DBIM')
    assert 'modern product UI' in standard['global_brief']['visual_direction']
    assert 'DBIM/GIGW constraints' in dbim['global_brief']['visual_direction']
    assert standard['route_prompts']['/']['task_brief']['planned_fields']==[]
    assert standard['global_brief']['visual_system']['theme_tokens']['name'] in {'Afterglow','Clearwater','Civic Blue','Orchard','Indigo Current'}
    assert len(standard['global_brief']['visual_system']['visual_acceptance'])>=6
    assert 'inline SVG' in standard['global_brief']['visual_system']['design_tokens']['imagery_and_icons']
    assert 'HTTPS CDN resources' in standard['global_brief']['asset_policy']
    assert 'Do not use remote CDNs' in dbim['global_brief']['asset_policy']


def test_standard_theme_selection_is_stable_for_product_identity_not_domain_keywords():
    first=build_agent_prompts({'public_title':'Service Portal','source_text':'A booking service for a hospital.'},'STANDARD')
    second=build_agent_prompts({'public_title':'Service Portal','source_text':'A banking and payment service.'},'STANDARD')
    assert first['global_brief']['visual_system']['theme_tokens']==second['global_brief']['visual_system']['theme_tokens']


def test_prompt_builder_keeps_large_source_chunks_bounded_and_relevant():
    huge=' '.join(['Section 8.1 operational procedures and unrelated details.']*300+
                  ['The inventory page lets staff search products and save stock quantities.'])
    screen={'route':'/inventory','title':'Inventory','sections':['Stock levels'],'fields':['Quantity'],
            'controls':['Save quantity'],'interactions':['Update stock'],'requirement_ids':['INV-01']}
    package=build_agent_prompts({'screens':[screen],'requirements':[{'id':'INV-01','text':huge,'routes':['/inventory']}]},'STANDARD')
    excerpt=package['route_prompts']['/inventory']['task_brief']['source_requirements'][0]['source_excerpt']
    assert len(excerpt)<=700
    assert 'inventory page' in excerpt.lower() or 'stock' in excerpt.lower()


def test_homepage_keeps_context_selection_inside_primary_discovery_task():
    contract={'public_title':'Movie booking','scope':'Discover and book movies.','source_text':'Customers select a city to browse movies.',
        'screens':[
            {'route':'/','title':'Home / city selection','audience':'public','sections':['City selection','Movie listing'],
             'fields':['City'],'controls':['Choose city'],'interactions':['Select a city to view movies'],'requirement_ids':['HOME-01']},
            {'route':'/movies','title':'Movie discovery','audience':'public','sections':['Movie results'],'fields':['Search'],'controls':['Filter results'],'requirement_ids':['MOV-01']},
        ],'requirements':[]}
    package=build_agent_prompts(contract,'STANDARD','HTML')
    root=package['route_prompts']['/']
    assert 'do not let the selector become the whole page' in root['design'].lower()
    assert 'curated overview or entry point' in root['generation_prompt'].lower()
    assert 'do not let the selector become the whole page' not in package['route_prompts']['/movies']['generation_prompt'].lower()


def test_standalone_selector_screen_is_preserved_when_no_primary_browse_task_exists():
    contract={'screens':[{'route':'/','title':'Choose a region','sections':['Region selection'],'fields':['Region'],
                           'controls':['Continue'],'interactions':['Choose your region'],'requirement_ids':['REG-01']}],
              'requirements':[]}
    package=build_agent_prompts(contract,'STANDARD')
    assert 'do not let the selector become the whole page' not in package['route_prompts']['/']['generation_prompt'].lower()


def test_prompt_builder_creates_full_generic_master_and_route_prompts_from_srs_plan():
    contract={
        'public_title':'Community Grants Portal',
        'scope':'Help applicants submit and track grant requests.',
        'roles':[{'name':'Applicant','description':'Submits applications'},{'name':'Reviewer'}],
        'workflows':[{'title':'Draft, submit, review, and track an application'}],
        'data_entities':['Application','Review decision'],
        'source_text':'Applicants can save and edit grant drafts before submitting a complete request. Finance reports are visible to auditors.',
        'screens':[{'route':'/applications','title':'Applications','audience':'public',
            'requirement_ids':['APP-01'],'fields':['Project summary'],'controls':['Save draft','Submit'],
            'interactions':['Save a draft','Submit a completed application'],'states':['Draft','Submitted']}],
        'requirements':[{'id':'APP-01','text':'Applicants can save a draft and submit a complete application.','routes':['/applications']}],
        'obligations':[{'id':'OB-1','route':'/applications','description':'A submitted application receives a tracking reference.'}],
    }
    package=build_agent_prompts(contract,'STANDARD','HTML')
    global_prompt=package['global_brief']['master_prompt']
    route=package['route_prompts']['/applications']
    assert package['version']==6
    assert 'senior product designer' in global_prompt
    assert 'Community Grants Portal' in global_prompt
    assert 'Movie' not in global_prompt
    assert 'Applicant — Submits applications' in package['global_brief']['product_inventory']['roles']
    assert 'Draft, submit, review, and track an application' in package['global_brief']['product_inventory']['workflows']
    assert 'Applicant' in route['generation_prompt']
    assert 'Save a draft' in route['generation_prompt']
    assert route['task_brief']['source_obligation_parts'][0]['source_quote']=='A submitted application receives a tracking reference.'
    assert any('grant drafts' in row['quote'] for row in route['task_brief']['related_source_passages'])
    assert 'useful on first load' in package['global_brief']['mock_data_policy'].lower()
    assert 'never present synthetic facts as real' in package['global_brief']['mock_data_policy'].lower()
    assert 'initial view feel complete' in route['design'].lower()
    assert 'populated first render' in route['implementation'].lower()
    assert 'generic placeholder records' in route['review'].lower()
    assert 'movie' not in package['global_brief']['mock_data_policy'].lower()


def test_page_specific_prompts_infer_distinct_task_compositions_from_any_srs():
    contract={'screens':[
        {'route':'/','title':'Discover services','audience':'public','sections':['Featured services'],'fields':['Search'],'controls':['Find service']},
        {'route':'/staff/users','title':'Manage user accounts','audience':'staff','sections':['User queue'],'fields':['Status'],'controls':['Suspend account']},
        {'route':'/application','title':'Submit application','audience':'applicant','sections':['Applicant details'],'fields':['Name','Address'],'controls':['Save draft','Submit']},
    ],'requirements':[]}
    package=build_agent_prompts(contract,'STANDARD')
    routes=package['route_prompts']
    assert routes['/']['task_brief']['page_archetype']['id']=='search-discovery'
    assert routes['/staff/users']['task_brief']['page_archetype']['id']=='table-workspace'
    assert routes['/application']['task_brief']['page_archetype']['id']=='workflow'
    assert 'VISUAL CRAFT' in routes['/application']['generation_prompt']
    assert 'task-specific composition' in package['global_brief']['master_prompt']


def test_standard_prompt_requires_relevant_current_domain_patterns_and_modern_task_fit():
    contract={'screens':[{'route':'/','title':'Discover services','sections':['Search','Featured services']}], 'requirements':[]}
    standard=build_agent_prompts(contract,'STANDARD','HTML')
    dbim=build_agent_prompts(contract,'DBIM','HTML')
    prompt=standard['route_prompts']['/']['generation_prompt']
    assert 'domain_inspiration report' in prompt
    assert 'Prefer patterns observed across multiple references' in prompt
    assert 'Do not force a pattern' in prompt
    assert 'task-fit composition' in prompt
    assert 'relevant version-pinned CDN' in standard['global_brief']['implementation_style']
    assert 'not used in DBIM flow' in dbim['global_brief']['domain_inspiration_policy']
    assert 'do not use remote CDNs' in dbim['global_brief']['implementation_style']
    assert 'same-domain pages' not in dbim['route_prompts']['/']['generation_prompt']


def test_standard_root_prompt_does_not_force_hero_on_auth_or_staff_workspaces():
    contract={'screens':[{'route':'/','title':'Staff Login','audience':'staff','fields':['Email','Password'],'controls':['Sign in']}], 'requirements':[]}
    package=build_agent_prompts(contract,'STANDARD')
    assert package['route_prompts']['/']['task_brief']['page_archetype']['id']=='authentication'
    assert 'do not let the selector become the whole page' not in package['route_prompts']['/']['generation_prompt'].lower()
