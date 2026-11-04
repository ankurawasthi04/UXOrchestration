import json
import pytest
from pathlib import Path
from app.services.visual_assets import plan_visual_assets, asset_source, LIBRARY
from app.services.generation import generate_project


def test_toolkit_selects_relevant_personas_and_preserves_uploaded_identity():
    uploaded = [{'filename':'approved-emblem.svg', 'category':'emblem', 'path':'assets/emblem.svg', 'object_key':'uploads/emblem.svg'}, {'filename':'Organisation.svg', 'category':'logo', 'path':'assets/logo.svg', 'object_key':'uploads/logo.svg'}]
    assets = plan_visual_assets('A scholarship application for students and education services', uploaded)
    assert assets[:2][0]['category'] == 'emblem'
    assert [a['name'] for a in assets if a['category'] == 'persona'] == ['Student','Educator','Academician']
    assert not any(a['origin'] == 'dbim-toolkit' and a['category'] in ('logo','emblem') for a in assets)
    assert all((LIBRARY / a['library_file']).is_file() for a in assets if 'library_file' in a)


def test_uploaded_personas_override_generic_toolkit_people():
    assets = plan_visual_assets('Service portal', [{'filename':'People.png','category':'persona','path':'assets/people.png','object_key':'uploads/people.png'}])
    assert len([a for a in assets if a['category']=='persona']) == 1


@pytest.mark.parametrize('technology', ['HTML','REACT'])
def test_dbim_visual_output_uses_assets_and_separates_product_navigation(technology):
    assets = plan_visual_assets('Pages: Home, Services, Application, Contact.', [])
    files = generate_project('Pages: Home, Services, Application, Contact.', 'DBIM', {'project_name':'Citizen services','ui_technology':technology,'assets':assets})
    source = files['src/main.jsx'] if technology == 'REACT' else files['index.html']
    assert 'hero-copy' in source and 'audience-card' in source and 'service-card' in source
    assert all(a['path'] in '\n'.join(files.values()) for a in assets)
    if technology == 'HTML':
        nav=source.split('aria-label="Main navigation"')[1].split('</nav>')[0]
        assert 'Privacy Policy' not in nav
        assert 'Services' in nav
        assert 'form-layout' in files['application.html']
        assert 'service-card' not in files['privacy-policy.html']
    assert '@media(max-width:700px)' in files['styles.css']


def test_library_path_cannot_escape_catalog_directory(tmp_path):
    with pytest.raises(ValueError, match='Invalid toolkit asset'):
        asset_source({'origin':'dbim-toolkit','library_file':'../../private.txt'},tmp_path)


def test_supplied_banner_logo_and_emblem_are_visible_not_ignored():
    assets=[{'category':category,'filename':category+'.svg','path':'assets/'+category+'.svg'} for category in ('logo','emblem','banner','persona')]
    files=generate_project('Pages: Home, Services, Contact.', 'DBIM', {'assets':assets, 'project_name':'Example portal'})
    for asset in assets:
        assert 'src="'+asset['path']+'"' in files['index.html']
    assert 'Organisation emblem' in files['index.html']
    assert 'hero-banner' in files['index.html']


def test_footer_groups_use_only_supplied_organisation_metadata():
    from app.services.generation import generate_project
    files=generate_project('Pages: Services', 'DBIM', {'project_name':'Citizen services','public_content':{'ownership':'Approved content owner','maintainer':'Approved maintainer','last_updated':'2026-10-07'}})
    footer=files['index.html'].split('<footer>')[1].split('</footer>')[0]
    assert all('>'+group+'</h2>' in footer for group in ('Explore','Support','Policies'))
    assert 'Approved content owner' in footer and 'Approved maintainer' in footer
    assert 'Last updated: 2026-10-07' in footer
    empty=generate_project('', 'DBIM', {'project_name':'Citizen services'})['index.html'].split('<footer>')[1]
    assert 'Last updated:' not in empty and 'Maintained by:' not in empty
