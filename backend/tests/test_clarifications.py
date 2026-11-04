import copy,uuid
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.models import RunStatus,Run,GeneratedFile,Asset
from app.services.clarifications import review_items,review_revision,save_answers,owner_source,prepare_resume,can_resume
from app.schemas import OwnerAnswers,ResumeReview
from app import main


def blocked():
    return SimpleNamespace(id=uuid.uuid4(),project_id=uuid.uuid4(),status=RunStatus.FAILED,errors=['Blocked'],state={
        'owner_source':'Original source.',
        'specification':{'fingerprint':'source-v1','gate':'BLOCKED','questions':[{'id':'q1','message':'Which delivery channels?'}],
            'review_findings':[{'severity':'BLOCKING','message':'Channel missing','category':'MISSING_REQUIRED_INPUT','source_quote':'Send notification','routes':['/notifications']}]}})


def answer(run,text='Use in-app notifications.',asset_ids=None):
    item=next(i for i in review_items(run.state) if i['required'])
    return {'item_id':item['id'],'answer':text,'asset_ids':asset_ids or []}


def save(run,text='Use in-app notifications.'):
    run.state=save_answers(run.state,review_revision(run.state),[answer(run,text)],'owner-123',{})


def test_answers_are_audited_without_clearing_gate_or_mutating_source():
    run=blocked();before=copy.deepcopy(run.state);save(run)
    assert before['owner_source']==run.state['owner_source']=='Original source.'
    assert before['specification']==run.state['specification']
    assert run.state['owner_answer_history'][0]['actor']=='owner-123'
    assert run.state['owner_answer_history'][0]['status']=='SUBMITTED_RECHECK_REQUIRED'
    save(run,'Use email notifications.')
    assert len(run.state['owner_answer_history'])==2
    augmented=owner_source(run.state['owner_source'],run.state['owner_answers'])
    assert augmented.startswith('Original source.') and 'Use email notifications.' in augmented
    assert 'Use in-app notifications.' not in augmented


def test_stale_revision_rejected_and_unknown_item_not_silently_accepted():
    run=blocked();revision=review_revision(run.state);save(run)
    with pytest.raises(ValueError,match='Review changed'):save_answers(run.state,revision,[answer(run)],'owner',{})
    with pytest.raises(ValueError,match='current review item'):save_answers(run.state,review_revision(run.state),[{'item_id':'unknown','answer':'Yes'}],'owner',{})


def test_foreign_asset_and_empty_answer_rejected():
    run=blocked()
    with pytest.raises(ValueError,match='belong to this project'):save_answers(run.state,review_revision(run.state),[answer(run,asset_ids=['foreign'])],'owner',{})
    with pytest.raises(ValueError,match='empty'):save_answers(run.state,review_revision(run.state),[answer(run,'  ')],'owner',{})


def test_resume_requires_all_blocking_answers_and_preserves_same_run():
    run=blocked();identifier=run.id
    with pytest.raises(ValueError,match='Save your answers'):prepare_resume(run,review_revision(run.state))
    run.state=save_answers(run.state,review_revision(run.state),[{'item_id':'q1','answer':'Only in-app notifications.'}],'owner',{})
    with pytest.raises(ValueError,match='blocking findings'):prepare_resume(run,review_revision(run.state))
    save(run);state=prepare_resume(run,review_revision(run.state))
    assert run.id==identifier and state['resume_review']['affected_routes']==['/notifications']
    assert state['specification']['gate']=='BLOCKED'  # independent review still required


@pytest.mark.parametrize('change',[{'generated_files':{'index.html':'Existing'}},{'parent_run_id':'another'},{'feedback_update':{'status':'APPLIED'}}])
def test_resume_cannot_bypass_atomic_feedback_path(change):
    run=blocked();save(run);run.state.update(change)
    assert not can_resume(run)
    with pytest.raises(ValueError,match='published output'):prepare_resume(run,review_revision(run.state))


class Session:
    def __init__(self,run,artifact=None):self.run=run;self.model=None;self.artifact=artifact;self.added=[];self.locked=False
    def query(self,model):self.model=model;return self
    def filter_by(self,**kwargs):return self
    def populate_existing(self):return self
    def with_for_update(self):self.locked=True;return self
    def first(self):return self.artifact if self.model==GeneratedFile else self.run
    def all(self):return []
    def add(self,item):self.added.append(item)
    def commit(self):pass
    def refresh(self,item):pass


def test_resume_endpoint_queues_original_id_once(monkeypatch):
    monkeypatch.setattr('app.services.execution_api.new_operation',lambda db,run:None)
    run=blocked();save(run);db=Session(run);queued=[]
    monkeypatch.setattr(main.Redis,'from_url',lambda *_:None)
    monkeypatch.setattr(main,'Queue',lambda *a,**k:SimpleNamespace(enqueue=lambda *a,**k:queued.append(a)))
    payload=ResumeReview(revision=review_revision(run.state))
    assert main.resume_review(run.id,payload,db) is run
    assert queued[0][1]==str(run.id) and run.status==RunStatus.QUEUED and db.locked
    with pytest.raises(HTTPException) as error:main.resume_review(run.id,payload,db)
    assert error.value.status_code==409 and len(queued)==1


def test_queue_failure_preserves_answers_and_marks_failure(monkeypatch):
    monkeypatch.setattr('app.services.execution_api.new_operation',lambda db,run:None)
    run=blocked();save(run);before=copy.deepcopy(run.state['owner_answers'])
    monkeypatch.setattr(main.Redis,'from_url',lambda *_:None)
    def fail(*a,**k):raise RuntimeError('Queue down')
    monkeypatch.setattr(main,'Queue',lambda *a,**k:SimpleNamespace(enqueue=fail))
    with pytest.raises(HTTPException) as error:main.resume_review(run.id,ResumeReview(revision=review_revision(run.state)),Session(run))
    assert error.value.status_code==503 and run.status==RunStatus.FAILED
    assert run.state['owner_answers']==before


def test_endpoint_rejects_persisted_artifact_even_if_state_lacks_files():
    run=blocked();save(run)
    with pytest.raises(HTTPException) as error:main.resume_review(run.id,ResumeReview(revision=review_revision(run.state)),Session(run,object()))
    assert error.value.status_code==409


def test_approved_content_is_allowed_but_internal_markers_still_block():
    from app.services.generation import reject_instruction_leaks
    from app.services.clarifications import approved_content
    content='This approved public content explains how citizens can contact the office to obtain information about its published services.'
    answers={'q':{'kind':'APPROVED_CONTENT','answer':content}}
    reject_instruction_leaks({'index.html':'<main>'+content+'</main>'},content,approved_content(answers))
    with pytest.raises(ValueError,match='internal instructions'):reject_instruction_leaks({'index.html':'<main>'+content+'</main>'},content)
    with pytest.raises(ValueError,match='internal instructions'):reject_instruction_leaks({'index.html':'OWNER-SUPPLIED CLARIFICATIONS'},'', ['OWNER-SUPPLIED CLARIFICATIONS'])


def test_revised_asset_selection_removes_previous_owner_attachment():
    run=blocked();run.state['asset_ids']=['original-logo']
    run.state=save_answers(run.state,review_revision(run.state),[answer(run,asset_ids=['new-logo'])],'owner',{'new-logo':{'id':'new-logo'}})
    run.state=prepare_resume(run,review_revision(run.state))
    assert run.state['asset_ids']==['new-logo','original-logo']
    save(run)  # revises the answer with no additional approved attachment
    run.state=prepare_resume(run,review_revision(run.state))
    assert run.state['asset_ids']==['original-logo']
