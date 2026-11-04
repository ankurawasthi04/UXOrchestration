from app.services.asset_references import reconcile_asset_references, repair_unselected_asset_references, reject_missing_source_assets


def test_standard_cdn_dependencies_are_promoted_from_screen_fragments():
    from app.services.contract_generation import collect_standard_cdn_resources, inject_standard_cdn_resources
    result={
        'html':'<link rel="stylesheet" href="https://cdn.example/ui/2.1/ui.css"><script src="https://cdn.example/ui/2.1/ui.js"></script><img src="https://images.example/hero.jpg">',
        'css':'@import url("https://fonts.example/family.css"); .hero{background-image:url(https://images.example/bg.jpg)}',
        'javascript':'window.PortalMock.read();',
    }
    resources=collect_standard_cdn_resources(result,'STANDARD')
    assert resources=={'stylesheets':['https://cdn.example/ui/2.1/ui.css','https://fonts.example/family.css'],'scripts':['https://cdn.example/ui/2.1/ui.js']}
    assert '<script' not in result['html'] and '<link' not in result['html']
    assert 'https://images.example/hero.jpg' in result['html']
    assert 'https://images.example/bg.jpg' in result['css']
    files={'index.html':'<html><head></head><body></body></html>','src/main.jsx':'app'}
    inject_standard_cdn_resources(files,[{'path':'index.html'}],'REACT',resources)
    assert files['index.html'].count('https://cdn.example/')==2
    assert 'https://fonts.example/family.css' in files['index.html']
    assert 'http-equiv="Content-Security-Policy"' in files['index.html']
    assert 'https:' in files['index.html']


def test_dbim_preview_policy_remains_self_hosted():
    from app.services.contract_generation import inject_standard_cdn_resources
    files={'index.html':'<html><head></head><body></body></html>'}
    inject_standard_cdn_resources(files,[{'path':'index.html'}],'REACT',{'stylesheets':[],'scripts':[]},'DBIM')
    assert 'http-equiv="Content-Security-Policy"' in files['index.html']
    assert 'https:' not in files['index.html']


def test_dbim_does_not_promote_remote_cdn_dependencies():
    import pytest
    from app.services.contract_generation import collect_standard_cdn_resources
    result={'html':'<img src="https://example.test/image.png">','css':'','javascript':''}
    with pytest.raises(ValueError,match='DBIM screens must use approved local assets'):
        collect_standard_cdn_resources(result,'DBIM')


def test_standard_remote_resource_urls_must_use_https():
    import pytest
    from app.services.contract_generation import collect_standard_cdn_resources
    result={'html':'<img src="http://images.example/hero.jpg">','css':'','javascript':''}
    with pytest.raises(ValueError,match='must use HTTPS'):
        collect_standard_cdn_resources(result,'STANDARD')

def test_model_filename_aliases_resolve_to_exported_assets():
    assets=[{'filename':'National Emblem.svg','path':'assets/toolkit/emblem.svg'}]
    files={'index.html':'<img src="/assets/National Emblem.svg"><link href="/assets/styles.css">','assets/styles.css':'body{}','src/main.jsx':'const src="/assets/National%20Emblem.svg";'}
    result=reconcile_asset_references(files,assets)
    assert 'src="assets/toolkit/emblem.svg"' in result['index.html']
    assert 'href="assets/styles.css"' in result['index.html']
    assert 'assets/toolkit/emblem.svg' in result['src/main.jsx']

def test_duplicate_asset_names_are_not_guessed():
    assets=[{'filename':'Logo.svg','path':'assets/a.svg'},{'filename':'Logo.svg','path':'assets/b.svg'}]
    assert reconcile_asset_references({'index.html':'<img src="/assets/Logo.svg">'},assets)['index.html']=='<img src="/assets/Logo.svg">'


def test_browser_router_uses_hash_routes_in_preview():
    from app.services.asset_references import adapt_preview_routes
    files={'src/App.jsx':"import { BrowserRouter as Router } from 'react-router-dom'; const App=()=> <Router><a href=\"/contact\">Contact</a></Router>;",'pages.json':'{"pages":[{"route":"/contact"}]}'}
    result=adapt_preview_routes(files,'REACT')
    assert 'HashRouter as Router' in result['src/App.jsx']
    assert 'href="#/contact"' in result['src/App.jsx']
    assert adapt_preview_routes(files,'HTML')==files


def test_nested_css_and_js_asset_imports_use_source_relative_paths():
    assets=[{'filename':'NotoSans-Regular.ttf','path':'assets/toolkit/font.ttf'}]
    files={'src/styles.css':"@font-face{src:url('/assets/NotoSans-Regular.ttf')}", 'src/main.jsx':"import font from '/assets/NotoSans-Regular.ttf';"}
    result=reconcile_asset_references(files,assets)
    assert '../assets/toolkit/font.ttf' in result['src/styles.css']
    assert "from '../assets/toolkit/font.ttf'" in result['src/main.jsx']


def test_dbim_bare_heading_is_rejected_by_visual_contract():
    from app.services.asset_references import dbim_visual_gaps
    assets=[{'category':'emblem','path':'assets/emblem.svg'}]
    assert dbim_visual_gaps({'src/main.jsx':'const Home=()=> <h1>Home</h1>'},assets)==['footer','header','identity-asset','main']
    assert dbim_visual_gaps({'src/main.jsx':'<header><img src="assets/emblem.svg"/></header><main/><footer/>'},assets)==[]


def test_unselected_generated_assets_use_local_fallback_and_are_reported():
    files={
        'index.html':'<img src="assets/scannable-code.png" alt="Ticket code">',
        'src/App.jsx':"import qr from 'assets/scannable-code.png'; const image = <img src={qr}/>;",
        'src/site.css':'main{background-image:url(../assets/hero-that-was-not-selected.jpg)}',
    }
    revised,report=repair_unselected_asset_references(files,[])
    assert report['status']=='MISSING_REFERENCES_REPLACED'
    assert {row['path'] for row in report['references']}=={'assets/scannable-code.png','assets/hero-that-was-not-selected.jpg'}
    assert all('assets/scannable-code.png' not in value and 'assets/hero-that-was-not-selected.jpg' not in value for value in revised.values())
    assert 'data:image/svg+xml' in revised['index.html']
    assert 'import qr' not in revised['src/App.jsx'] and 'const qr =' in revised['src/App.jsx']
    reject_missing_source_assets(revised,[])


def test_selected_asset_references_are_preserved_by_fallback_repair():
    files={'index.html':'<img src="assets/approved-banner.jpg">'}
    assets=[{'filename':'approved-banner.jpg','path':'assets/approved-banner.jpg'}]
    revised,report=repair_unselected_asset_references(files,assets)
    assert revised==files
    assert report['status']=='NO_FALLBACKS_NEEDED'
