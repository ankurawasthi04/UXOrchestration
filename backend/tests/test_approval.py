import uuid
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.main import approve_run
from app.models import Approval, RunEvent, RunStatus


class Session:
    def __init__(self,run): self.run=run;self.added=[];self.commits=0;self.locked=False
    def query(self,model): return self
    def filter_by(self,**values):
        assert values=={'id':self.run.id} if self.run else True
        return self
    def populate_existing(self): return self
    def with_for_update(self): self.locked=True; return self
    def first(self): return self.run
    def add(self,obj): self.added.append(obj)
    def commit(self): self.commits+=1


def test_repeat_approval_returns_success_without_duplicate_records():
    run=SimpleNamespace(id=uuid.uuid4(),status=RunStatus.WAITING_FOR_APPROVAL,state={})
    db=Session(run)
    assert approve_run(run.id,{},db)['status']=='APPROVED'
    assert run.status==RunStatus.COMPLETED
    assert approve_run(run.id,{},db)=={'status':'APPROVED','already_approved':True}
    assert approve_run(run.id,{},db)['already_approved'] is True
    assert sum(isinstance(item,Approval) for item in db.added)==1
    assert sum(isinstance(item,RunEvent) for item in db.added)==1
    assert db.locked


@pytest.mark.parametrize('status',[RunStatus.GENERATING,RunStatus.FAILED,RunStatus.COMPLETED])
def test_unready_or_unapproved_completed_run_is_still_rejected(status):
    run=SimpleNamespace(id=uuid.uuid4(),status=status,state={})
    db=Session(run)
    with pytest.raises(HTTPException) as error: approve_run(run.id,{},db)
    assert error.value.status_code==409
    assert not db.added


def test_missing_run_returns_not_found():
    with pytest.raises(HTTPException) as error: approve_run(uuid.uuid4(),{},Session(None))
    assert error.value.status_code==404
