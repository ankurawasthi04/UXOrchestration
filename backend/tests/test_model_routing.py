from types import SimpleNamespace
from contextlib import nullcontext

import pytest
from pydantic import ValidationError

from app.schemas import LLMConfigurationUpdate
from app.services.inference_trace import inference_stage
from app.services.model_routing import routing_fingerprint, selected_model


def test_stage_roles_select_novita_models_and_fallback_for_other_providers():
    config = SimpleNamespace(provider="novita", model="deepseek/default", model_routes={
        "planning": "deepseek/planner", "visual_review": "zai/vision",
        "design": "zai/design", "coding": "deepseek/code",
    })
    assert selected_model(config, "route-planning") == "deepseek/planner"
    assert selected_model(config, "visual-review") == "zai/vision"
    assert selected_model(config, "screen-implementation") == "deepseek/code"
    assert selected_model(config, "screen-section") == "deepseek/code"
    assert selected_model(config, "screen-behavior") == "deepseek/code"
    assert selected_model(config, "screen-styles") == "zai/design"
    config.provider = "openai"
    assert selected_model(config, "visual-review") == "deepseek/default"


def test_routing_fingerprint_changes_when_any_role_model_changes():
    first = SimpleNamespace(provider="novita", model="deepseek/default", model_routes={"coding": "glm/code"})
    second = SimpleNamespace(provider="novita", model="deepseek/default", model_routes={"coding": "deepseek/code"})
    assert routing_fingerprint(first) != routing_fingerprint(second)


def test_model_route_schema_accepts_known_roles_and_rejects_unknown_roles():
    valid = LLMConfigurationUpdate(provider="novita", api_base_url="https://api.novita.ai/openai/v1",
                                   model="deepseek/default", model_routes={"coding": "zai/code"})
    assert valid.model_routes == {"coding": "zai/code"}
    with pytest.raises(ValidationError):
        LLMConfigurationUpdate(provider="novita", api_base_url="https://api.novita.ai/openai/v1",
                               model="deepseek/default", model_routes={"unknown": "zai/code"})


def test_provider_request_uses_stage_model_and_records_it(monkeypatch):
    from app.services import llm

    sent = {}
    attempts = []

    class Response:
        status_code = 200
        headers = {}
        is_error = False

        @staticmethod
        def json():
            return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}}

    class Gate:
        def __init__(self, *_args):
            pass

        def slot(self, _timeout):
            return nullcontext()

    monkeypatch.setattr(llm, "decrypt_api_key", lambda _value: "test-key")
    monkeypatch.setattr(llm.httpx, "post", lambda _url, **kwargs: (sent.update(kwargs) or Response()))
    monkeypatch.setattr("app.services.provider_throttle.ProviderGate", Gate)
    monkeypatch.setattr("app.services.run_control.reserve_request", lambda *_args: None)
    monkeypatch.setattr("app.services.run_control.record_usage", lambda *_args: None)
    monkeypatch.setattr("app.services.run_control.record_attempt", lambda item: attempts.append(item))

    config = SimpleNamespace(provider="novita", model="deepseek/default", model_routes={"visual_review": "zai/vision"},
                             api_base_url="https://api.novita.ai/openai/v1", api_key_encrypted="encrypted",
                             api_version="2024-10-21")
    with inference_stage("visual-review"):
        content, _usage = llm._provider_request_once(config, [{"role": "user", "content": "review"}], 20)
    assert content == "{}"
    assert sent["json"]["model"] == "zai/vision"
    assert attempts[-1]["model"] == "zai/vision"


def test_provider_request_retries_remote_disconnect_and_records_connection_failure(monkeypatch):
    import httpx
    from app.services import llm

    attempts=[];calls=[]
    class Response:
        status_code=200
        headers={}
        is_error=False
        @staticmethod
        def json():
            return {'choices':[{'message':{'content':'{}'},'finish_reason':'stop'}],
                    'usage':{'prompt_tokens':2,'completion_tokens':1,'total_tokens':3}}
    class Gate:
        def __init__(self,*_args):pass
        def slot(self,_timeout):return nullcontext()
    def post(*_args,**_kwargs):
        calls.append(1)
        if len(calls)==1:raise httpx.RemoteProtocolError('Server disconnected without sending a response')
        return Response()

    monkeypatch.setattr(llm,'decrypt_api_key',lambda _value:'test-key')
    monkeypatch.setattr(llm.httpx,'post',post)
    monkeypatch.setattr(llm.time,'sleep',lambda *_args:None)
    monkeypatch.setattr('app.services.provider_throttle.ProviderGate',Gate)
    monkeypatch.setattr('app.services.run_control.reserve_request',lambda *_args:None)
    monkeypatch.setattr('app.services.run_control.record_usage',lambda *_args:None)
    monkeypatch.setattr('app.services.run_control.record_attempt',lambda item:attempts.append(item))
    config=SimpleNamespace(provider='novita',model='deepseek/default',model_routes={},
        api_base_url='https://api.novita.ai/openai/v1',api_key_encrypted='encrypted',api_version='2024-10-21')

    with inference_stage('shared-layout'):
        content,_usage=llm._provider_request_once(config,[{'role':'user','content':'repair shell'}],20)

    assert content=='{}' and len(calls)==2
    assert attempts[0]['status']=='CONNECTION_ERROR'
