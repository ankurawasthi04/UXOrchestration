from types import SimpleNamespace
import pytest
from app.services import llm


def test_novita_uses_advertised_model_output_capacity(monkeypatch):
    budgets=[]
    def request(c,m,b,*args):
        budgets.append(b)
        return '{"complete":true}',{'total_tokens':10}
    monkeypatch.setattr(llm,'_provider_request_once',request)
    monkeypatch.setattr('app.services.novita.model_output_limit',lambda configuration,model:393216)
    configuration=SimpleNamespace(provider='novita',model='deepseek/deepseek-v4.1-flash',model_routes={},api_base_url='https://novita.example/v3')
    assert llm._provider_request(configuration,[],4000,True)[0]=='{"complete":true}'
    assert budgets==[393216]


def test_novita_retries_are_finite_and_other_failures_are_not_retried(monkeypatch):
    calls=[]
    def request(c,m,b,*args):
        calls.append(b);raise ValueError('Provider output was truncated')
    monkeypatch.setattr(llm,'_provider_request_once',request)
    monkeypatch.setattr('app.services.novita.model_output_limit',lambda configuration,model:None)
    with pytest.raises(ValueError,match='automatic retries'):
        llm._provider_request(SimpleNamespace(provider='novita'),[],4000,True)
    assert calls==[4000,8000,16000]
    def invalid(*args):raise ValueError('Invalid API response')
    monkeypatch.setattr(llm,'_provider_request_once',invalid)
    with pytest.raises(ValueError,match='Invalid API response'):
        llm._provider_request(SimpleNamespace(provider='novita'),[],4000,True)


def test_screen_artifact_truncation_is_split_without_repeating_full_completion(monkeypatch):
    from app.services.inference_trace import inference_stage
    calls=[]
    def request(c,m,b,*args):
        calls.append(b)
        raise ValueError('Provider output was truncated; no partial result accepted.')
    monkeypatch.setattr(llm,'_provider_request_once',request)
    with inference_stage('screen-implementation'):
        with pytest.raises(ValueError,match='truncated'):
            llm._provider_request(SimpleNamespace(provider='novita'),[],24000,True)
    assert calls==[24000]


def test_screen_artifact_uses_full_advertised_model_capacity(monkeypatch):
    from app.services.inference_trace import inference_stage
    calls=[]
    monkeypatch.setattr(llm,'_provider_request_once',lambda c,m,b,*args:(calls.append(b) or ('{}',{})))
    monkeypatch.setattr('app.services.novita.model_output_limit',lambda configuration,model:393216)
    config=SimpleNamespace(provider='novita',model='deepseek/deepseek-v4.1-flash',model_routes={},api_base_url='https://novita.example/v3')
    with inference_stage('screen-implementation'):
        llm._provider_request(config,[],24000,True)
    assert calls==[393216]


def test_novita_uses_requested_budget_when_catalogue_limit_is_missing(monkeypatch):
    budgets=[]
    monkeypatch.setattr(llm,'_provider_request_once',lambda c,m,b,*args:(budgets.append(b) or ('{}',{})))
    monkeypatch.setattr('app.services.novita.model_output_limit',lambda configuration,model:None)
    config=SimpleNamespace(provider='novita',model='deepseek/example',model_routes={},api_base_url='https://novita.example/v3')
    assert llm._provider_request(config,[],24000,True)[0]=='{}'
    assert budgets==[24000]


def test_novita_stylesheet_artifacts_use_a_small_stage_specific_cap(monkeypatch):
    from app.services.inference_trace import inference_stage
    calls=[]
    def request(c,m,b,*args):
        calls.append(b)
        return '{"css":".screen{display:grid}"}',{'total_tokens':20}
    monkeypatch.setattr(llm,'_provider_request_once',request)
    with inference_stage('screen-styles'):
        assert llm._provider_request(SimpleNamespace(provider='novita'),[],3500,True)[0]
    assert calls==[3500]
    calls.clear()
    with inference_stage('screen-styles'):
        assert llm._provider_request(SimpleNamespace(provider='novita'),[],1800,True)[0]
    assert calls==[1800]


def test_other_providers_keep_requested_allowance(monkeypatch):
    calls=[]
    def request(c,m,b,*args):calls.append(b);return '{}',{}
    monkeypatch.setattr(llm,'_provider_request_once',request)
    llm._provider_request(SimpleNamespace(provider='eyq-incubator'),[],256,True)
    assert calls==[256]


def test_provider_reported_output_ceiling_is_learned_and_retried(monkeypatch):
    budgets=[]
    def request(c,m,b,*args):
        budgets.append(b)
        if b>16384:
            raise RuntimeError('LLM provider returned HTTP 400: max_tokens is too large; this model supports at most 16384 completion tokens')
        return '{"complete":true}',{'total_tokens':10}
    monkeypatch.setattr(llm,'_provider_request_once',request)
    assert llm._provider_request(SimpleNamespace(provider='eyq-incubator'),[],20000,True)[0]=='{"complete":true}'
    assert budgets==[20000,16384]
