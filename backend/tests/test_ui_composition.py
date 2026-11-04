import json
import re
import shutil
import subprocess
from app.services.ui_composition import group_navigation, apply_ui_composition, composition_script, standard_composition_script


def test_navigation_groups_preserve_every_destination():
    labels=['Home','Service Catalogue','Scheme Finder','Category Landing','Government','News & Updates','Directory','Explore','Contact Us','Feedback Form','FAQ','Disclaimer']
    nav='<nav id="primary-navigation">'+''.join(f'<a href="#{i}">{label}</a>' for i,label in enumerate(labels))+'</nav>'
    result=group_navigation(nav)
    assert sorted(re.findall(r'href="([^"]+)"',result))==sorted(re.findall(r'href="([^"]+)"',nav))
    assert '<summary>Help & contact</summary>' in result
    assert '>Service Catalogue</a>' in result
    assert group_navigation(result)==result


def test_composition_preserves_page_content_and_is_idempotent():
    body='<main id="main"><form><input id="message"></form></main>'
    files={'src/main.jsx':'const pages='+json.dumps([{'route':'/','content':body}])+';useEffect(()=>{},[route]);const page=pages[0];','styles.css':'original'}
    updated=apply_ui_composition(files,[],'REACT','DBIM')
    assert body in json.loads(updated['src/main.jsx'].split('const pages=')[1].split(';useEffect')[0])[0]['content']
    assert apply_ui_composition(updated,[],'REACT','DBIM')==updated
    standard={'index.html':'<main id="main"><section><h1>Discover</h1><ul><li>One</li><li>Two</li></ul></section></main>',
              'styles.css':'original','app.js':''}
    updated_standard=apply_ui_composition(standard,[],'HTML','STANDARD')
    assert '<h1>Discover</h1>' in updated_standard['index.html']
    assert 'standard_composition' not in updated_standard['app.js']
    assert 'ux-results' in updated_standard['app.js']
    assert 'ux-composed' in updated_standard['styles.css']
    assert apply_ui_composition(updated_standard,[],'HTML','STANDARD')==updated_standard
    node=shutil.which('node')
    if node:
        subprocess.run([node,'--check'],input=composition_script([]),text=True,capture_output=True,check=True)
        subprocess.run([node,'--check'],input=standard_composition_script(),text=True,capture_output=True,check=True)


def test_standard_react_composition_preserves_content_and_attaches_to_shared_page_runtime():
    body='<main id="main"><section><h1>Discover</h1><ul><li>One</li><li>Two</li></ul></section></main>'
    shell={'before':'<header><nav id="primary-navigation" aria-label="Main navigation"><a href="#/">Home</a></nav></header>',
           'after':'<footer>Contact</footer>'}
    source='const pages='+json.dumps([{'route':'/','content':body}])+';const sharedShell='+json.dumps(shell)+';useEffect(()=>{},[route]);const page=pages[0];'
    result=apply_ui_composition({'src/main.jsx':source,'styles.css':'original'},[],'REACT','STANDARD')
    from app.services.refinement import embedded_pages
    pages,_,_=embedded_pages(result['src/main.jsx'])
    assert pages[0]['content']==body
    assert 'standard_composition' not in result['src/main.jsx']
    assert 'ux-composed' in result['styles.css']
    assert 'MutationObserver' in result['src/main.jsx']


def test_standard_composition_adds_semantic_icons_and_uses_supplied_logo():
    assets=[{'category':'logo','path':'assets/project-logo.svg','name':'Project identity'}]
    script=standard_composition_script(assets)
    assert 'assets/project-logo.svg' in script
    assert 'ux-brand-mark' in script
    assert 'ux-icon-action' in script
    assert "classify(label)" in script
    node=shutil.which('node')
    if node:
        subprocess.run([node,'--check'],input=script,text=True,capture_output=True,check=True)


def test_react_composition_groups_the_single_shared_navigation():
    from app.services.refinement import embedded_shared_shell
    labels=['Home','Services','Schemes','Directory','News','About','Documents','Policies','Help','Contact']
    nav='<nav id="primary-navigation">'+''.join('<a href="#/'+str(i)+'">'+label+'</a>' for i,label in enumerate(labels))+'</nav>'
    body='<main id="main"><h1>Home</h1></main>'
    source='const pages='+json.dumps([{'route':'/','content':body}])+';const sharedShell='+json.dumps({'before':'<header>'+nav+'</header>','after':'<footer></footer>'})+';useEffect(()=>{},[route]);const page=pages[0];'
    result=apply_ui_composition({'src/main.jsx':source,'styles.css':'original'},[],'REACT','DBIM')
    shell,_,_=embedded_shared_shell(result['src/main.jsx'])
    assert '<details>' in shell['before']
    assert body in json.loads(result['src/main.jsx'].split('const pages=')[1].split(';const sharedShell=')[0])[0]['content']
