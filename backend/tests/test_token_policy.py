import pytest
from pydantic import ValidationError
from app.services import token_policy, run_control


def test_old_saved_policy_cannot_reenable_run_cutoffs(monkeypatch,tmp_path):
    monkeypatch.setattr(token_policy.settings,'workspace_root',str(tmp_path))
    token_policy.save_policy(token_policy.TokenPolicy(run_token_limit=50000,run_request_limit=5))
    assert token_policy.read_policy().run_token_limit is None
    ledger=run_control.initial_ledger()
    assert ledger['limits']=={'tokens':None,'requests':None,'seconds':None}
    ledger.update(tokens_reserved=100000000,requests=10000)
    run_control.budget_check(ledger,100000000)


def test_truncated_response_usage_is_recorded_once_per_attempt(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from app.services import llm
    from app.services.provider_throttle import ProviderGate
    captured=[]
    monkeypatch.setattr(ProviderGate,'slot',lambda self,timeout:nullcontext())
    monkeypatch.setattr(llm,'decrypt_api_key',lambda _: 'test-key')
    monkeypatch.setattr(run_control,'record_usage',lambda usage:captured.append(usage))
    class Response:
        is_error=False
        def json(self):return {'choices':[{'finish_reason':'length','message':{'content':'partial'}}], 'usage':{'prompt_tokens':12,'completion_tokens':30,'total_tokens':42}}
    monkeypatch.setattr(llm.httpx,'post',lambda *a,**k:Response())
    with pytest.raises(ValueError,match='truncated'):
        llm._provider_request(SimpleNamespace(provider='novita',api_key_encrypted='encrypted',api_base_url='https://api.novita.ai/openai/v1',model='example'),[],30)
    assert captured==[{'prompt_tokens':12,'completion_tokens':30,'total_tokens':42}]*3
    assert sum(row['total_tokens'] for row in captured)==126


@pytest.mark.parametrize('cancelled',[False,True])
def test_inflight_usage_survives_time_limit_or_cancel_but_later_work_stops(monkeypatch,cancelled):
    from types import SimpleNamespace
    from datetime import timedelta
    row=SimpleNamespace(lease_token='owner',cancel_requested=cancelled,
        ledger={'limits':{'tokens':100,'requests':2,'seconds':1},'started_at':(run_control.utcnow()-timedelta(seconds=100)).isoformat()},lease_expires_at=None)
    class Session:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def query(self,*args):return self
        def filter_by(self,**kwargs):return self
        def with_for_update(self):return self
        def one(self):return row
        def commit(self):pass
    monkeypatch.setattr(run_control,'SessionLocal',Session)
    guard=run_control.Execution('run','owner','project')
    guard.update(usage={'prompt_tokens':5,'completion_tokens':7,'total_tokens':12})
    assert row.ledger['tokens_reported']==12
    assert row.ledger['prompt_tokens']==5 and row.ledger['completion_tokens']==7
    if cancelled:
        with pytest.raises(run_control.RunStopped) as stopped:guard.update(reservation=1)
        assert stopped.value.reason=='CANCELLED'
    else:
        guard.update(reservation=1)
        assert row.ledger['tokens_reserved']==1


def test_queue_time_does_not_consume_execution_budget_and_recovery_keeps_counters():
    from datetime import timedelta
    queued=run_control.initial_ledger()
    queued['started_at']=(run_control.utcnow()-timedelta(days=1)).isoformat()
    active=run_control.start_ledger(queued)
    assert active['queued_at']==queued['started_at'] and active['started_at']!=queued['started_at']
    run_control.budget_check(active,1)
    active.update(requests=4,tokens_reserved=123,tokens_reported=99)
    recovered=run_control.start_ledger(active)
    assert recovered['started_at']==active['started_at'] and recovered['requests']==4
    assert recovered['tokens_reserved']==123 and recovered['tokens_reported']==99


def test_model_retry_failures_are_visible_as_safe_run_events(monkeypatch):
    from types import SimpleNamespace
    row=SimpleNamespace(lease_token='owner',cancel_requested=False,ledger={},lease_expires_at=None)
    class Session:
        events=[]
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def query(self,*args):return self
        def filter_by(self,**kwargs):return self
        def with_for_update(self):return self
        def one(self):return row
        def add(self,event):self.events.append(event)
        def commit(self):pass
    session=Session()
    monkeypatch.setattr(run_control,'SessionLocal',lambda:session)
    guard=run_control.Execution('run','owner','project')
    guard.update(attempt={'stage':'screen-behavior','provider':'novita','model':'deepseek/flash',
                          'status':'TRUNCATED','seconds':42.0,'max_output_tokens':20000})
    assert len(session.events)==1
    event=session.events[0]
    assert event.step_id=='model-retry' and event.status=='RETRYING'
    assert 'screen-behavior' in event.message and 'truncated' in event.message
    assert event.details['max_output_tokens']==20000
