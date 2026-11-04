"""Stage 3: Standard design system is brand-first and always contrast-checked."""
from types import SimpleNamespace

import pytest

from app.services import design_system as ds

FALLBACK = {'name': 'Civic Blue', 'primary': '#2457A7', 'primary_hover': '#1C4588', 'accent': '#0F8A83', 'canvas': '#F4F7FB',
            'surface': '#FFFFFF', 'ink': '#1D2B3D', 'muted': '#657487', 'border': '#DFE6EF', 'soft': '#EAF0F8',
            'success': '#16775E', 'warning': '#A96713', 'error': '#C34352'}


def _all_pairs_pass(tokens):
    return all(ds.contrast(tokens[fg], tokens[bg]) >= 4.5 for fg, bg in ds.TEXT_PAIRS)


def test_brand_colour_in_srs_wins_and_is_made_accessible():
    srs = 'Branding\nPrimary colour: #FFD100 (sunflower)\nAccent color: #00A3E0\n'
    record = ds.build_design_system({'screens': []}, srs, [], None, '/tmp/x', {}, FALLBACK)
    assert record['method'] == 'USER_BRAND'
    assert record['brand_sources'][0]['hex'] == '#FFD100'
    assert _all_pairs_pass(record['theme_tokens'])
    assert record['adjustments']  # pale yellow cannot carry white text unchanged; the change is recorded


def test_model_is_not_asked_when_brand_is_supplied():
    configuration = SimpleNamespace(provider='openai', model='m')
    record = ds.build_design_system({'screens': []}, 'Brand colour: #0B6E4F', [], configuration, '/tmp/x', {}, FALLBACK)
    assert record['method'] == 'USER_BRAND' and 'proposal_unavailable' not in record


def test_model_proposal_is_validated_and_used(monkeypatch, tmp_path):
    proposal = {'colors': {**{k: FALLBACK[k] for k in ds.COLOR_KEYS}, 'primary': '#7A1F5C', 'primary_hover': '#5E1747'},
                'shape': 'sharp', 'density': 'compact', 'type_personality': 'grotesk', 'type_scale_ratio': 1.2, 'rationale': 'Staff tool.'}
    def fake(configuration, stage, payload, validate, cache_root, usage, progress=None):
        assert stage == 'design-system'
        validate(proposal)
        return proposal
    monkeypatch.setattr('app.services.production_pipeline.checked_request', fake)
    record = ds.build_design_system({'screens': [], 'product_brief': {'tone': 'efficient'}}, 'No colours here', [],
                                    SimpleNamespace(), tmp_path, {}, FALLBACK)
    assert record['method'] == 'MODEL' and record['theme_tokens']['primary'] == '#7A1F5C'
    assert record['radius'] == {'sm': 4, 'md': 6, 'lg': 10} and record['spacing_px'][0] == 4
    assert 'Plex' in record['font_stack'] and record['type_scale']['h1_px'] > record['type_scale']['body_px']


@pytest.mark.parametrize('bad, message', [
    ({'colors': {}}, 'colors must'),
    ({'colors': {k: '#FFFFFF' for k in ds.COLOR_KEYS}, 'shape': 'sharp', 'density': 'compact', 'type_personality': 'grotesk',
      'type_scale_ratio': 1.2}, 'contrast'),
    ({'colors': {k: FALLBACK[k] for k in ds.COLOR_KEYS}, 'shape': 'round', 'density': 'compact', 'type_personality': 'grotesk',
      'type_scale_ratio': 1.2}, 'shape'),
])
def test_invalid_proposals_are_rejected(bad, message):
    with pytest.raises(ValueError, match=message):
        ds.validate_proposal(bad)


def test_unavailable_model_falls_back_to_previous_theme(monkeypatch, tmp_path):
    def fail(*a, **k):
        raise RuntimeError('provider down')
    monkeypatch.setattr('app.services.production_pipeline.checked_request', fail)
    record = ds.build_design_system({'screens': []}, '', [], SimpleNamespace(), tmp_path, {}, FALLBACK)
    assert record['method'] == 'FALLBACK' and record['theme_tokens']['primary'] == FALLBACK['primary']
    assert 'provider down' in record['proposal_unavailable']


def test_svg_logo_colours_are_used_as_brand(tmp_path, monkeypatch):
    logo = tmp_path / 'logo.svg'
    logo.write_text('<svg><path fill="#C8102E"/><path fill="#C8102E"/><path fill="#000000"/><rect fill="#FFFFFF"/></svg>')
    monkeypatch.setattr('app.services.visual_assets.asset_source', lambda asset, root: logo)
    record = ds.build_design_system({'screens': []}, '', [{'category': 'logo', 'path': 'assets/logo.svg', 'filename': 'logo.svg'}],
                                    None, tmp_path, {}, FALLBACK, workspace=tmp_path)
    assert record['method'] == 'USER_BRAND' and record['brand_sources'][0]['origin'] == 'logo:logo.svg'
    assert _all_pairs_pass(record['theme_tokens'])


def test_design_system_reaches_shared_brief_and_stylesheet():
    record = ds.build_design_system({'screens': []}, 'Primary colour: #0B6E4F', [], None, '/tmp/x', {}, FALLBACK)
    prompts = {'global_brief': {'visual_system': {'theme_tokens': FALLBACK, 'design_tokens': {}}}}
    ds.apply_design_system(prompts, record)
    visual = prompts['global_brief']['visual_system']
    assert visual['theme_tokens']['primary'] == record['theme_tokens']['primary']
    assert 'type scale' in visual['design_tokens']['typography']
    from app.services.generation import generate_project
    files = generate_project('Req', 'STANDARD', {'agent_prompts': prompts, 'pages': [{'route': '/', 'title': 'Home', 'path': 'index.html'}]})
    css = files.get('styles.css', '')
    assert '--radius-md:' + str(record['radius']['md']) + 'px' in css and record['theme_tokens']['primary'] in css
