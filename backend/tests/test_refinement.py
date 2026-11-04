import json
from types import SimpleNamespace
import pytest
from app.services import refinement as r
from app.services.generation import generate_project

STATE={'build_result':{'pages':[{'route':'/'},{'route':'/contact'}]}}


def test_dbim_rejects_arbitrary_or_mixed_palette_and_scoped_theme():
    for colors in ({'primary':'#123456','secondary':'#214AAB'},{'primary':'#162F6A','secondary':'#A32966'}):
        with pytest.raises(ValueError):r.validate_feedback({'colors':colors},STATE,'DBIM')
    with pytest.raises(ValueError):r.validate_feedback({'routes':['/'],'colors':{'primary':'#162F6A','secondary':'#214AAB'}},STATE,'DBIM')
    assert r.validate_feedback({'colors':{'primary':'#162f6a','secondary':'#214aab'}},STATE,'DBIM')['colors']['primary']=='#162F6A'
    assert r.validate_feedback({'colors':{'primary':'#123456','secondary':'#789ABC'}},STATE,'STANDARD')


def test_feedback_scope_and_empty_inputs():
    for payload in ({},{'feedback':'x','routes':[]},{'feedback':'x','routes':['/invented']},{'feedback':['x']}):
        with pytest.raises(ValueError):r.validate_feedback(payload,STATE,'STANDARD')


@pytest.mark.parametrize('technology',['REACT','HTML'])
def test_selected_main_edit_preserves_other_pages_and_shell(monkeypatch,technology):
    files=generate_project('Pages: Contact','STANDARD',{'project_name':'Public portal','ui_technology':technology})
    monkeypatch.setattr(r,'_provider_request',lambda *a,**k:(json.dumps({'/contact':'<h1>Contact</h1><p>Updated main</p>'}),{}))
    revised,_=r.apply_page_edits(files,['/contact'],technology,'Make contact easier to scan',None,{})
    assert revised['pages.json']==files['pages.json']
    assert revised['styles.css']==files['styles.css']
    if technology=='REACT':
        before,_,_=r.embedded_pages(files['src/main.jsx']);after,_,_=r.embedded_pages(revised['src/main.jsx'])
        assert before[0]==after[0]
        old=before[1]['content'];new=after[1]['content']
    else:
        assert revised['index.html']==files['index.html']
        old=files['contact.html'];new=revised['contact.html']
    assert old.split('<main')[0]==new.split('<main')[0]
    assert old.split('</main>')[1]==new.split('</main>')[1]
    assert 'Updated main' in new


def test_scope_violation_is_rejected(monkeypatch):
    files=generate_project('Pages: Contact','STANDARD',{'ui_technology':'HTML'})
    for changes in ({'/':'bad'},{'/contact':'<style>body{display:none}</style>'}):
        monkeypatch.setattr(r,'_provider_request',lambda *a,**k:(json.dumps(changes),{}))
        with pytest.raises(ValueError):r.apply_page_edits(files,['/contact'],'HTML','change',None,{})


def test_theme_remaps_brand_group_without_changing_assets():
    files={'styles.css':':root{--primary:#162F6A}main{background:#D2DFFF}', 'assets/logo.svg':'#162F6A', 'pages.json':'{}'}
    updated=r.apply_colors(files,{'primary':'#6C1340','secondary':'#FAEBF2'},'DBIM')
    assert 'background:#FAEBF2' in updated['styles.css']
    assert '--primary:#6C1340' in updated['styles.css']
    assert 'color:#150202' in updated['styles.css']
    assert updated['assets/logo.svg']==files['assets/logo.svg']
    assert files['styles.css']!=updated['styles.css']


@pytest.mark.parametrize('is_refinement',[False,True])
def test_retry_preserves_technology_snapshot_and_refinement_job(monkeypatch,is_refinement):
    monkeypatch.setattr('app.services.execution_api.reserve_project_slot',lambda db,identifier:None)
    import uuid
    from app import main
    from app.models import RunStatus,UIMode,Run
    queued=[];added=[]
    state={'requirements':'Original source','project_name':'Portal','identity':{'ministry':'Supplied ministry'}}
    if is_refinement:state.update({'parent_run_id':str(uuid.uuid4()),'refinement':{'feedback':'change','routes':['/'],'colors':{}},'revision_number':2})
    old=SimpleNamespace(id=uuid.uuid4(),project_id=uuid.uuid4(),ui_mode=UIMode.DBIM,ui_technology='REACT',status=RunStatus.FAILED,state=state)
    def flush():
        for row in added:
            if isinstance(row,Run) and not row.id:row.id=uuid.uuid4()
    db=SimpleNamespace(get=lambda *a:old,add=added.append,flush=flush,commit=lambda:None,refresh=lambda row:None)
    monkeypatch.setattr(main.Redis,'from_url',lambda *a:None)
    monkeypatch.setattr(main,'Queue',lambda *a,**k:SimpleNamespace(enqueue=lambda job,*a,**k:queued.append(job.__name__)))
    new=main.retry_run(old.id,db)
    assert new.ui_technology=='REACT'
    assert new.state['requirements']=='Original source'
    assert new.state['identity']==state['identity']
    assert queued==['run_refinement' if is_refinement else 'run_generation']



def test_feedback_submission_updates_existing_run_without_new_run(monkeypatch):
    monkeypatch.setattr('app.services.execution_api.new_operation',lambda db,run:None)
    import uuid
    from app import main
    from app.models import Run,RunStatus,UIMode,RunEvent
    run=SimpleNamespace(id=uuid.uuid4(),ui_mode=UIMode.DBIM,status=RunStatus.COMPLETED,state={'build_result':{**STATE['build_result'],'passed':True}})
    added=[];jobs=[]
    db=SimpleNamespace(query=lambda *a:db,filter_by=lambda **k:db,populate_existing=lambda:db,with_for_update=lambda:db,first=lambda:run,add=added.append,commit=lambda:None,refresh=lambda r:None)
    monkeypatch.setattr(main.Redis,'from_url',lambda *a:None)
    monkeypatch.setattr(main,'Queue',lambda *a,**k:SimpleNamespace(enqueue=lambda job,key,**kw:jobs.append(key)))
    result=main.submit_preview_feedback(run.id,{'feedback':'Increase spacing','routes':['/']},db)
    assert result is run
    assert jobs==[str(run.id)]
    assert run.status==RunStatus.QUEUED
    assert run.state['feedback_update']['restore_status']=='COMPLETED'
    assert not any(isinstance(row,Run) for row in added)
    assert all(isinstance(row,RunEvent) for row in added)
    with pytest.raises(Exception):main.submit_preview_feedback(run.id,{'feedback':'second'},db)
    assert len(jobs)==1


@pytest.mark.parametrize('commit_fails',[False,True])
def test_publication_replaces_artifacts_or_restores_both_directories(monkeypatch,tmp_path,commit_fails):
    import uuid
    from app.models import RunStatus,UIMode
    from app.services import preview
    from app.settings import settings
    run_id=uuid.uuid4()
    work=tmp_path/'work';previews=tmp_path/'previews'
    source=work/str(run_id)/'source';source.mkdir(parents=True)
    old_preview=previews/str(run_id);old_preview.mkdir(parents=True)
    (source/'index.html').write_text('original source');(old_preview/'index.html').write_text('original preview')
    monkeypatch.setattr(settings,'workspace_root',str(work));monkeypatch.setattr(settings,'preview_root',str(previews))
    def build(stage,key,*args):
        output=previews/key;output.mkdir();(output/'index.html').write_text('new preview')
        return {'passed':True,'pages':[],'findings':[]}
    monkeypatch.setattr(preview,'build_preview',build)
    from app.services import render_validation
    measurements=[]
    def inspect(current,key):
        measurements.append((current,key))
        return {'executed':True,'status':'COMPLETED','results':[]}
    monkeypatch.setattr(render_validation,'inspect_preview',inspect)
    files={'index.html':'<main>Updated page</main>'}
    original={'assets':[],'requirements':'Public pages','execution_plan':{},'findings':[],'refinement':{'feedback':'','colors':{}},'feedback_update':{'id':str(uuid.uuid4()),'restore_status':'COMPLETED'}}
    run=SimpleNamespace(id=run_id,ui_technology='HTML',ui_mode=UIMode.STANDARD,status=RunStatus.QUEUED,state=original,errors=[])
    artifact=SimpleNamespace(path='index.html',checksum='old',size_bytes=15)
    added=[]
    def commit():
        if commit_fails:raise RuntimeError('Database commit unavailable')
    db=SimpleNamespace(query=lambda *a:db,filter_by=lambda **kw:db,first=lambda:None,all=lambda:[artifact],add=added.append,commit=commit,rollback=lambda:None)
    if commit_fails:
        with pytest.raises(RuntimeError):r.publish_in_place(db,run,original,files,{})
        assert (source/'index.html').read_text()=='original source'
        assert (old_preview/'index.html').read_text()=='original preview'
    else:
        r.publish_in_place(db,run,original,files,{})
        assert (source/'index.html').read_text()==files['index.html']
        assert (old_preview/'index.html').read_text()=='new preview'
        assert run.status==RunStatus.WAITING_FOR_APPROVAL
        assert run.state['approval_status']=='READY_FOR_REVIEW'
        assert run.state['feedback_update']['status']=='APPLIED'
        assert run.state['rendered_validation']['status']=='COMPLETED'
        assert measurements[0][0]['generated_files']['index.html']==files['index.html']
        assert json.loads(measurements[0][0]['generated_files']['visual-review.json'])['status']=='SKIPPED'
        assert measurements[0][1]!=str(run_id)  # Verify the staged output before publishing.
        assert json.loads((source/'validation-report.json').read_text())['rendered_validation']['executed']
        packaged=json.loads((source/'validation-report.json').read_text())['verification_checklist']
        assert packaged['entry_count']==88
        assert packaged['all_catalogued_website_clauses_have_procedure']
        assert artifact.checksum!='old'
        assert not any(getattr(row,'path',None)=='index.html' for row in added)



def test_precise_edits_preserve_large_source_and_reject_ambiguous_or_protected_changes():
    files={'styles.css':'.header-search{display:block}', 'src/main.jsx':'unchanged page content '*4000,'pages.json':'{}'}
    result=r.apply_patch_edits(files,{'edits':[{'path':'styles.css','old':'.header-search{display:block}','new':'.header-search{display:flex;align-items:center}'}]})
    assert result['src/main.jsx']==files['src/main.jsx']
    assert result['pages.json']==files['pages.json']
    for patch in ({'path':'pages.json','old':'{}','new':'bad'}, {'path':'styles.css','old':'missing fragment','new':'new content'}, {'path':'src/main.jsx','old':'unchanged page content','new':'wrong'}):
        with pytest.raises(ValueError):r.apply_patch_edits(files,{'edits':[patch]})


def test_patch_provider_context_excludes_private_reports(monkeypatch):
    def provider(config,messages,max_tokens,**kwargs):
        context=json.loads(messages[1]['content'])
        assert set(context['source_files'])=={'styles.css'}
        assert kwargs['read_timeout']==180
        assert max_tokens==6000
        return json.dumps({'edits':[{'path':'styles.css','old':'.search{display:block}','new':'.search{display:flex}'}]}),{}
    monkeypatch.setattr(r,'_provider_request',provider)
    result,_=r.apply_source_patches({'styles.css':'.search{display:block}','template-selection.json':'private long report'},'Align search',None,{},'DBIM')
    assert result['styles.css']=='.search{display:flex}'



def test_invalid_patch_gets_one_exact_source_correction(monkeypatch):
    calls=[]
    def provider(config,messages,*a,**k):
        calls.append(len(messages))
        old='.search { display: block; }' if len(calls)==1 else '.search{display:block}'
        return json.dumps({'edits':[{'path':'styles.css','old':old,'new':'.search{display:flex}'}]}),{}
    monkeypatch.setattr(r,'_provider_request',provider)
    result,_=r.apply_source_patches({'styles.css':'.search{display:block}'},'Align search',None,{},'DBIM')
    assert result['styles.css']=='.search{display:flex}'
    assert calls==[2,4]


def test_page_edit_corrects_forbidden_structure_once(monkeypatch):
    files=generate_project('Pages: Contact','STANDARD',{'ui_technology':'HTML'})
    calls=[]
    def provider(config,messages,*args,**kwargs):
        calls.append(messages.copy())
        if len(calls)==1:return json.dumps({'/contact':'<main><h1>Contact</h1></main>'}),{}
        assert 'forbidden tags' in messages[-1]['content']
        return json.dumps({'/contact':'<form style="max-width:560px;margin:0 auto"><label>Name<input name="name"></label></form>'}),{}
    monkeypatch.setattr(r,'_provider_request',provider)
    result,_=r.apply_page_edits(files,['/contact'],'HTML','Make form compact',None,{})
    assert len(calls)==2
    assert 'max-width:560px' in result['contact.html']
    assert result['index.html']==files['index.html']


def test_page_edit_accepts_exact_region_envelope(monkeypatch):
    files=generate_project('Pages: Contact','STANDARD',{'ui_technology':'HTML'})
    monkeypatch.setattr(r,'_provider_request',lambda *a,**k:(json.dumps({'selected_main_regions':{'/contact':'<h1>Contact</h1><form style="max-width:560px"></form>'}}),{}))
    revised,_=r.apply_page_edits(files,['/contact'],'HTML','Make form compact',None,{})
    assert 'max-width:560px' in revised['contact.html']
    assert revised['index.html']==files['index.html']


def test_content_update_date_requires_actual_information():
    with pytest.raises(ValueError, match='No date has been supplied'):
        r.validate_feedback({'feedback':'Provide the actual content-update date, then display it in the footer'},STATE,'DBIM')
    with pytest.raises(ValueError, match='valid calendar dates'):
        r.validate_feedback({'feedback':'Add last-updated date 2026-02-30'},STATE,'DBIM')
    assert r.validate_feedback({'feedback':'Add last-updated date 2026-09-12 for all pages'},STATE,'DBIM')
    assert r.validate_feedback({'feedback':'Remove last-updated label'},STATE,'DBIM')


def test_source_patch_retry_locates_actual_react_footer(monkeypatch):
    files={'index.html':'<div id="root"></div>', 'src/main.jsx':'const markup = "<footer>Contact</footer>";'}
    replies=iter([{'edits':[{'path':'index.html','old':'</footer>','new':'Updated</footer>'}]}, {'edits':[{'path':'src/main.jsx','old':'<footer>Contact</footer>','new':'<footer>Contact updated 2026-09-12</footer>'}]}])
    monkeypatch.setattr(r,'_provider_request',lambda *a,**k:(json.dumps(next(replies)),{}))
    revised,_=r.apply_source_patches(files,'Add actual update date 2026-09-12',None,{},'DBIM')
    assert revised['index.html']==files['index.html']
    assert 'updated 2026-09-12' in revised['src/main.jsx']
    assert files['src/main.jsx']=='const markup = "<footer>Contact</footer>";'
