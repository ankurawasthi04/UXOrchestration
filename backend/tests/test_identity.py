from app.services.identity import resolve_identity
from app.services.visual_assets import plan_visual_assets
from app.services.generation import generate_project

def test_srs_identity_and_explicit_overrides():
    srs='Ministry: Ministry of Electronics and Information Technology\nDepartment: National Informatics Centre\nOrganisation type: Central government'
    identity=resolve_identity(srs, {'department':'National Informatics Centre', 'ministry':''})
    assert identity['organisation_type']=='central'
    assets=plan_visual_assets(srs, [], identity)
    assert any(a['category']=='logo' and a['name']=='National Informatics Centre' for a in assets)
    assert any(a['category']=='emblem' for a in assets)
    files=generate_project(srs, 'DBIM', {'project_name':'Internal verification', 'identity':identity, 'assets':assets})
    assert 'Internal verification' not in files['index.html']
    assert 'Ministry of Electronics and Information Technology' in files['index.html']
    assert 'National Informatics Centre' in files['index.html']

def test_ambiguous_department_is_not_silently_selected():
    assert 'department' not in resolve_identity('Department: A\nDepartment: B')
    assert resolve_identity('Department: A', {'department':'B'})['department']=='B'

def test_state_identity_does_not_get_national_emblem_automatically():
    assets=plan_visual_assets('',[],{'department':'State Services','organisation_type':'state'})
    assert not any(a['category']=='emblem' for a in assets)
