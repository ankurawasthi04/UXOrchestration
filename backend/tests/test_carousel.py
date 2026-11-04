import json
import re
import pytest
from app.services.carousel import add_home_carousel, requests_carousel, simple_carousel_request
from app.services.asset_references import reject_missing_source_assets


def fixture_files(technology):
    home='<header>Identity</header><main><section class="hero"><h1>Existing portal</h1></section><section class="carousel"><img src="assets/toolkit/nonexistent.jpg"></section><section class="services-section"><a class="service-card" href="#/one"><h3>First service</h3><p>Existing description</p></a><a class="service-card" href="#/two"><h3>Second service</h3><p>Existing description two</p></a></section></main><footer>Policies</footer>'
    manifest={'pages':[{'route':'/','path':'index.html'},{'route':'/one','path':'one.html'}]}
    files={'styles.css':':root{--primary:#162F6A}','pages.json':json.dumps(manifest)}
    if technology=='REACT':files['src/main.jsx']='const pages='+json.dumps([{'route':'/','content':home},{'route':'/one','content':'<main>Other page</main>'}])+';function App(){}'
    else:files.update({'index.html':home,'one.html':'<main>Other page</main>','app.js':'// existing interactions'})
    return files


@pytest.mark.parametrize('technology',['REACT','HTML'])
def test_carousel_has_runtime_and_controls_preserves_other_pages_and_manifest(technology):
    files=fixture_files(technology)
    result=add_home_carousel(files,[],technology,['/'])
    source=result['src/main.jsx'] if technology=='REACT' else result['index.html']
    assert 'nonexistent.jpg' not in source
    assert 'data-carousel-next' in source and 'data-carousel-prev' in source
    assert 'data-carousel-slide' in source
    assert result['pages.json']==files['pages.json']
    if technology=='HTML':assert result['one.html']==files['one.html']
    else:
        from app.services.refinement import embedded_pages
        assert embedded_pages(result['src/main.jsx'])[0][1]==embedded_pages(files['src/main.jsx'])[0][1]
    runtime=result['src/main.jsx'] if technology=='REACT' else result['app.js']
    assert "document.addEventListener('click'" in runtime
    assert 'setInterval' not in runtime
    reject_missing_source_assets(result,[])


def test_missing_react_string_asset_is_rejected():
    with pytest.raises(ValueError,match='missing selected assets'):
        reject_missing_source_assets(fixture_files('REACT'),[])


def test_carousel_scope_and_spelling():
    assert requests_carousel('Add A crarousel at homepage')
    assert not requests_carousel('Remove the carousel')
    assert simple_carousel_request('Add A crarousel at homepage')
    assert not simple_carousel_request('Add a carousel and change the navigation')
    with pytest.raises(ValueError,match='Select the homepage'):
        add_home_carousel(fixture_files('HTML'),[],'HTML',['/one'])
