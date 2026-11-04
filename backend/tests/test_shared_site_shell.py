import json
import re
import subprocess

import pytest

from app.services import contract_generation as generation
from app.services.refinement import embedded_pages
from app.services.component_ownership import split_page_shell


def test_ministry_home_hero_uses_existing_source_content_and_approved_image():
    markup='<p class="eyebrow">Portal</p><h1>Department services</h1><p>Find a service from the department.</p><a href="services.html">Browse services</a><section><h2>Updates</h2></section>'
    result=generation.enforce_ministry_home_hero(markup,{'assets':[{'category':'banner','path':'assets/approved-banner.jpg','name':'Approved banner'}]})
    assert '<section class="hero" data-ui-role="hero"><div class="hero-copy">' in result
    assert 'Department services' in result and 'Find a service from the department.' in result
    assert 'data-asset-role="banner" src="assets/approved-banner.jpg" alt="Approved banner"' in result
    assert '<h2>Updates</h2>' in result


@pytest.mark.parametrize('technology',['HTML','REACT'])
@pytest.mark.parametrize('mode',['STANDARD','DBIM'])
def test_contract_output_shares_one_shell_across_routes(monkeypatch,tmp_path,technology,mode):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    screens=[
        {'title':'Home','route':'/','path':'index.html','audience':'public','sections':[],'fields':[],'controls':[],'interactions':[],'requirement_ids':[]},
        {'title':'Contact','route':'/contact','path':'contact.html','audience':'public','sections':[],'fields':[],'controls':[],'interactions':[],'requirement_ids':[]},
    ]
    contract={'pipeline':'SIMPLE_POC','acceptance_policy':'POC','source_fingerprint':'f'*64,'source_text':'Home and contact pages','screens':screens,'requirements':[]}
    plan={'screen_contract':contract,'mode':mode,'ui_technology':technology,'project_name':'Example department','page_manifest':screens}
    if mode=='DBIM':
        plan['template_references']={'page_assignments':[{'route':'/','reference_family':'ministry-home'}]}

    def provider(_configuration,messages,*_args,**_kwargs):
        payload=json.loads(messages[1]['content'])
        if 'screen' not in payload:
            return json.dumps({'collections':{},'roles':[]}),{}
        title=payload['screen']['title']
        return json.dumps({'html':'<h1>'+title+'</h1><p>Source-backed introduction.</p>','css':'','javascript':''}),{}

    monkeypatch.setattr(generation,'_provider_request',provider)
    files,_=generation.generate_contract_ui('Home and contact pages',mode,plan,None)

    if technology=='REACT':
        source=files['src/main.jsx']
        assert source.count('<header')==1
        assert source.count('<footer')==1
        assert 'sharedShell.before+page.content+sharedShell.after' in source
        shared=re.search(r'const sharedShell=(\{.*?\});\nfunction App',source,re.S)
        assert shared
        shell=json.loads(shared.group(1))
        assert shell['before'].count('Main navigation')==1
        assert shell['after'].count('<footer')==1
        pages,_,_=embedded_pages(source)
        assert all('<main' in page['content'] and '<header' not in page['content'] and '<footer' not in page['content'] for page in pages)
        if mode=='STANDARD':
            assert 'standard-site-header' in source and 'standard-site-footer' in source
            assert 'data-menu' in source
        if mode=='DBIM':
            home=next(page for page in pages if page['route']=='/')
            assert 'data-ui-role="hero"' in home['content']
        assert "querySelectorAll('#primary-navigation a,nav" in source
        for name,content in files.items():
            target=tmp_path/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(content,encoding='utf-8')
        built=subprocess.run(['node','/opt/ui-build/build-ui.cjs',str(tmp_path),str(tmp_path/'src/main.jsx'),str(tmp_path/'bundle.js')],capture_output=True,text=True)
        assert built.returncode==0,built.stderr
    else:
        home=files['index.html'];contact=files['contact.html']
        if mode=='DBIM':
            assert 'data-ui-role="hero"' in home
        else:
            assert 'standard-site-header' in home and 'standard-site-footer' in home
            assert 'data-menu' in home
        def shell(page):
            before,_,after=split_page_shell(page)
            before=re.sub(r'\s+aria-current="page"','',before)
            return before,after
        assert shell(home)==shell(contact)
        assert 'href="index.html" aria-current="page"' in home
        assert 'href="contact.html" aria-current="page"' in contact


def test_shared_visual_patch_retries_nested_landmark_with_validation_feedback(monkeypatch,tmp_path):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    screen={'title':'Home','route':'/','path':'index.html','audience':'public','sections':[],'fields':[],
            'controls':[],'interactions':[],'requirement_ids':[]}
    contract={'pipeline':'SIMPLE_POC','acceptance_policy':'POC','source_fingerprint':'a'*64,
              'source_text':'Home page','screens':[screen],'requirements':[]}
    plan={'screen_contract':contract,'mode':'STANDARD','ui_technology':'HTML','project_name':'Example department',
          'page_manifest':[screen],'_visual_shell_repairs':[{'scope':'SHARED_SHELL','findings':[
              {'priority':'MEDIUM','area':'Navigation','problem':'Navigation needs clearer labeling.',
               'fix':'Make the navigation label clearer.'}]}]}
    shared_attempts=[]

    def provider(_configuration,messages,*_args,**_kwargs):
        payload=json.loads(messages[1]['content'])
        if 'visual_findings' in payload:
            shared_attempts.append(messages)
            if len(shared_attempts)==1:
                return json.dumps({'html_patches':[{'old':'Example department</strong>',
                    'new':'<header>Nested navigation</header>'}],'css_patches':[]}),{}
            return json.dumps({'html_patches':[{'old':'Example department</strong>',
                'new':'Public Portal</strong>'}],'css_patches':[]}),{}
        if 'screen' in payload:
            return json.dumps({'html':'<h1>Home</h1>','css':'','javascript':''}),{}
        return json.dumps({'collections':{},'roles':[]}),{}

    monkeypatch.setattr(generation,'_provider_request',provider)
    files,_=generation.generate_contract_ui('Home page','STANDARD',plan,None)
    assert len(shared_attempts)==2
    assert 'failed validation' in shared_attempts[1][-1]['content']
    assert 'nested site landmarks' in shared_attempts[1][-1]['content']
    assert 'Public Portal</strong>' in files['index.html']
    assert '<header>Nested navigation</header>' not in files['index.html']


def test_shared_visual_provider_disconnect_keeps_screen_output_and_reports_unapplied_shell_findings(monkeypatch,tmp_path):
    from app.settings import settings
    monkeypatch.setattr(settings,'workspace_root',str(tmp_path))
    screen={'title':'Home','route':'/','path':'index.html','audience':'public','sections':[],'fields':[],
            'controls':[],'interactions':[],'requirement_ids':[]}
    contract={'pipeline':'SIMPLE_POC','acceptance_policy':'POC','source_fingerprint':'b'*64,
              'source_text':'Home page','screens':[screen],'requirements':[]}
    plan={'screen_contract':contract,'mode':'STANDARD','ui_technology':'HTML','project_name':'Example department',
          'page_manifest':[screen],'_visual_shell_repairs':[{'scope':'SHARED_SHELL','findings':[
              {'priority':'MEDIUM','area':'Footer','problem':'The footer is empty.','fix':'Add useful footer content.'}]}]}

    def provider(_configuration,messages,*_args,**_kwargs):
        payload=json.loads(messages[1]['content'])
        if 'visual_findings' in payload:
            raise RuntimeError('The LLM provider connection was interrupted before returning a response after 3 attempts.')
        if 'screen' in payload:
            return json.dumps({'html':'<h1>Home content</h1>','css':'','javascript':''}),{}
        return json.dumps({'collections':{},'roles':[]}),{}

    monkeypatch.setattr(generation,'_provider_request',provider)
    files,_=generation.generate_contract_ui('Home page','STANDARD',plan,None)
    report=json.loads(files['visual-correction-report.json'])
    assert report['status']=='PARTIAL'
    assert report['shared_shell']['status']=='NOT_APPLIED'
    assert 'footer is empty' in report['shared_shell']['findings'][0]['problem']
    assert '<h1>Home content</h1>' in files['index.html']
    assert '<footer' in files['index.html']
    assert json.loads(files['poc-acceptance.json'])['status']=='PARTIAL_POC'
