import json
import pytest
from app.schemas import ProjectCreate
from app.services.generation import generate_project, plan_pages
from app.services.preview import build_preview
from app.settings import settings


def test_explicit_pages_have_unique_safe_routes():
    pages = plan_pages('Pages: Home, Services, Application, Contact, Services.')
    assert [p['route'] for p in pages] == ['/', '/services', '/application', '/contact']


def test_technology_validation_and_legacy_default():
    assert ProjectCreate(name='Legacy', ui_mode='STANDARD').ui_technology == 'HTML'
    with pytest.raises(ValueError):
        ProjectCreate(name='Unsupported', ui_mode='STANDARD', ui_technology='ANGULAR')


@pytest.mark.parametrize('mode', ['STANDARD', 'DBIM'])
@pytest.mark.parametrize('technology', ['HTML', 'REACT'])
def test_generated_output_builds_and_exposes_every_page(tmp_path, monkeypatch, mode, technology):
    monkeypatch.setattr(settings, 'preview_root', str(tmp_path / 'previews'))
    source = tmp_path / 'source'
    source.mkdir()
    files = generate_project('Pages: Home, Services, Application, Contact.', mode, {'ui_technology': technology})
    for name, content in files.items():
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    result = build_preview(source, 'test-run', technology, mode)
    assert result['passed']
    assert len(result['pages']) == (13 if mode == 'DBIM' else 4)
    if technology == 'REACT':
        assert (tmp_path / 'previews/test-run/app.js').is_file()
        assert all(p['preview_path'].startswith('index.html#/') for p in result['pages'])
    else:
        assert 'application.html' in files
    assert json.loads(files['pages.json'])['technology'] == technology


def test_missing_local_resource_is_a_build_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'preview_root', str(tmp_path / 'previews'))
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'index.html').write_text('<main><img src="missing.png" alt="Logo"></main>')
    with pytest.raises(ValueError, match='missing local resource'):
        build_preview(source, 'test', 'HTML', 'STANDARD')


def test_inert_template_bindings_are_not_treated_as_local_resources(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'preview_root', str(tmp_path / 'previews'))
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'index.html').write_text(
        '<main><template><img src="{{artworkUrl}}" alt="{{movieTitle}} artwork">'
        '<a href="{{detailsUrl}}">Details</a></template><p>Rendered page</p></main>'
    )
    result = build_preview(source, 'template-run', 'HTML', 'STANDARD')
    assert result['passed']


def test_runtime_bound_resource_is_not_treated_as_a_local_path(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'preview_root', str(tmp_path / 'previews'))
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'index.html').write_text(
        '<main><img src="{{artworkUrl}}" alt="Movie artwork"></main>'
    )
    result = build_preview(source, 'runtime-binding-run', 'HTML', 'STANDARD')
    assert result['passed']


def test_partial_html_preview_lists_only_completed_pages_and_allows_planned_routes(tmp_path,monkeypatch):
    monkeypatch.setattr(settings,'preview_root',str(tmp_path/'previews'))
    source=tmp_path/'partial-source';source.mkdir()
    (source/'index.html').write_text('<html><head><title>Home</title></head><body><header><nav><a href="contact.html">Contact</a></nav></header><main>Home body</main><script src="app.js"></script></body></html>')
    (source/'app.js').write_text('')
    (source/'pages.json').write_text(json.dumps({'technology':'HTML','partial_preview':True,'planned_paths':['index.html','contact.html'],'pages':[{'title':'Home','route':'/','path':'index.html'}]}))
    result=build_preview(source,'partial-run','HTML','STANDARD',partial=True)
    assert result['passed']
    assert [page['route'] for page in result['pages']]==['/']


def test_html_preview_document_titles_follow_screen_manifest_and_are_escaped(tmp_path,monkeypatch):
    monkeypatch.setattr(settings,'preview_root',str(tmp_path/'previews'))
    source=tmp_path/'title-source';source.mkdir()
    (source/'index.html').write_text('<html><head><title>Movie Discovery</title></head><body><main>Home</main></body></html>')
    (source/'pages.json').write_text(json.dumps({'pages':[{'title':'Booking & confirmation <safe>','route':'/booking','path':'index.html'}]}))
    build_preview(source,'title-run','HTML','STANDARD')
    rendered=(tmp_path/'previews/title-run/index.html').read_text()
    assert '<title>Booking &amp; confirmation &lt;safe&gt;</title>' in rendered


def test_workflow_publishes_live_html_route_and_progress_state(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from app.services import workflow
    monkeypatch.setattr(settings,'preview_root',str(tmp_path/'live-previews'))
    persisted=[]
    monkeypatch.setattr(workflow,'_persist',lambda run,state,status,step,message,session:persisted.append((step,message)))
    state={'ui_technology':'HTML','ui_mode':'STANDARD','execution_plan':{'page_manifest':[{'route':'/','path':'index.html'},{'route':'/contact','path':'contact.html'}],
        'screen_contract':{'screens':[{'route':'/'},{'route':'/contact'}]}},'assets':[]}
    files={'index.html':'<html><head><title>Home</title></head><body><header><nav><a href="contact.html">Contact</a></nav></header><main>Generated home</main><script src="app.js"></script></body></html>',
        'contact.html':'<html><head><title>Not ready</title></head><body>placeholder</body></html>','app.js':'','styles.css':'','pages.json':'{}'}
    workflow._publish_live_html_preview(SimpleNamespace(id='live-workflow-test'),state,files,[{'title':'Home','route':'/','path':'index.html'}],{'stylesheets':[],'scripts':[]},object())
    assert state['live_preview']['partial'] is True
    assert state['live_preview']['completed_screens']==1 and state['live_preview']['total_screens']==2
    assert [page['route'] for page in state['live_preview']['pages']]==['/']
    assert (tmp_path/'live-previews/live-workflow-test/index.html').is_file()
    assert not (tmp_path/'live-previews/live-workflow-test/contact.html').exists()
    assert persisted and persisted[0][0]=='live_screen_preview'


def test_preview_api_exposes_partial_html_pages_before_final_build():
    from types import SimpleNamespace
    from uuid import uuid4
    from app.main import preview_manifest
    from app.models import RunStatus,UIMode
    run=SimpleNamespace(state={'build_result':{},'live_preview':{'ready':True,'partial':True,'pages':[{'title':'Home','route':'/','preview_path':'index.html'}],
        'completed_screens':1,'total_screens':3,'updated_at':'2026-10-21T10:00:00+00:00'}},ui_technology='HTML',status=RunStatus.GENERATING,ui_mode=UIMode.STANDARD)
    class FakeDB:
        def get(self,model,run_id):return run
    result=preview_manifest(uuid4(),FakeDB())
    assert result['ready'] and result['partial']
    assert result['completed_screens']==1 and result['total_screens']==3
    assert result['pages'][0]['preview_path']=='index.html'


def test_standard_mode_does_not_use_dbim_palette():
    tokens = {'primary_palettes': {'Blue':['#162F6A']}}
    standard = generate_project('Pages: Home, Contact.', 'STANDARD', {'design_tokens': tokens})
    dbim = generate_project('Pages: Home, Contact.', 'DBIM', {'design_tokens': tokens})
    assert '#162F6A' not in standard['styles.css']
    assert '#162F6A' in dbim['styles.css']


def test_react_compiler_rejects_imports_outside_source(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'preview_root', str(tmp_path / 'previews'))
    source = tmp_path / 'source'
    source.mkdir()
    (tmp_path / 'private.json').write_text('{"secret":"must-not-be-bundled"}')
    (source / 'main.jsx').write_text('import value from "../private.json"; console.log(value);')
    (source / 'index.html').write_text('<html><head></head><body><script type="module" src="main.jsx"></script></body></html>')
    (source / 'pages.json').write_text('{"pages":[{"title":"Home","route":"/"}]}')
    with pytest.raises(ValueError, match='Import outside generated source'):
        build_preview(source, 'test', 'REACT', 'STANDARD')


@pytest.mark.parametrize('technology', ['HTML', 'REACT'])
def test_internal_instructions_never_enter_generated_screens(technology):
    files = generate_project('Pages: Home, Contact. Internal instruction: SECRET_SENTINEL_987. Generate UI using agent prompts.', 'DBIM', {'ui_technology': technology})
    screens = '\n'.join(v for k,v in files.items() if k.endswith(('.html','.jsx','.js')))
    for text in ('SECRET_SENTINEL_987', 'Internal instruction', 'DBIM-guided prototype', 'Backend services are not connected', 'Standard UI Plan'):
        assert text not in screens
    for text in ('Footer navigation', 'Search', 'Breadcrumb', 'website-policies', 'sitemap', 'feedback', 'related-links'):
        assert text in screens
    assert 'footer{background:var(--primary);color:#FFFFFF}' in files['styles.css']


def test_leaked_instructions_block_publication():
    from app.services.generation import reject_instruction_leaks
    with pytest.raises(ValueError, match='internal instructions'):
        reject_instruction_leaks({'src/main.jsx': 'const text="Agent instructions: expose this"'}, '')
    reject_instruction_leaks({'index.html':'<main>Application instructions</main>', 'README.md':'Agent instructions: internal'}, '')
