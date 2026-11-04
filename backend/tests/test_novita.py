from types import SimpleNamespace
import httpx
import pytest
from app.services import novita, llm


def test_discovery_returns_only_metadata(monkeypatch):
    monkeypatch.setattr(novita, 'decrypt_api_key', lambda _: 'private-key')
    def get(url, **kwargs):
        assert url == 'https://api.novita.ai/openai/v1/models'
        assert kwargs['headers']['Authorization'] == 'Bearer private-key'
        assert kwargs['follow_redirects'] is False
        return httpx.Response(200, json={'data': [{'id': 'glm/example', 'title': 'GLM', 'secret': 'hidden'}, {'id': 'deepseek/example'}, {}]})
    monkeypatch.setattr(novita.httpx, 'get', get)
    rows = novita.discover_models(SimpleNamespace(api_key_encrypted='encrypted', api_base_url='https://api.novita.ai/openai/v1/'))
    assert [r['id'] for r in rows] == ['deepseek/example', 'glm/example']
    assert rows[0]['supports_vision'] is None
    assert all(set(r) == {'id', 'name', 'context_size', 'input_modalities', 'output_modalities', 'supports_vision', 'max_output_tokens'} for r in rows)


def test_discovery_exposes_only_safe_vision_capability_metadata(monkeypatch):
    monkeypatch.setattr(novita, 'decrypt_api_key', lambda _: 'private-key')
    monkeypatch.setattr(novita.httpx, 'get', lambda *a, **k: httpx.Response(200, json={'data': [
        {'id': 'glm/vision', 'input_modalities': ['text', 'image'], 'output_modalities': ['text'], 'context_size': 1000, 'max_output_tokens': 500, 'api_key': 'secret'},
        {'id': 'text/model', 'input_modalities': ['text']},
    ]}))
    rows = novita.discover_models(SimpleNamespace(api_key_encrypted='encrypted', api_base_url='https://api.novita.ai/openai/v1'))
    vision = next(row for row in rows if row['id'] == 'glm/vision')
    assert vision['supports_vision'] is True
    assert vision['input_modalities'] == ['text', 'image']
    assert 'api_key' not in vision


def test_model_output_limit_uses_cached_catalogue_metadata(monkeypatch):
    calls=[]
    monkeypatch.setattr(novita,'discover_models',lambda configuration:(calls.append(configuration) or [
        {'id':'deepseek/example','max_output_tokens':48000},
    ]))
    configuration=SimpleNamespace(api_base_url='https://api.novita.ai/openai/v1')
    assert novita.model_output_limit(configuration,'deepseek/example')==48000
    assert novita.model_output_limit(configuration,'deepseek/example')==48000
    assert len(calls)==1


def test_model_output_limit_falls_back_when_catalogue_credentials_cannot_be_read():
    novita._MODEL_CATALOGUE_CACHE.clear()
    configuration=SimpleNamespace(api_key_encrypted='unavailable',api_base_url='https://api.novita.ai/openai/v1')
    assert novita.model_output_limit(configuration,'deepseek/example') is None


def test_discovery_does_not_expose_provider_error(monkeypatch):
    monkeypatch.setattr(novita, 'decrypt_api_key', lambda _: 'private-key')
    monkeypatch.setattr(novita.httpx, 'get', lambda *a, **k: httpx.Response(401, text='private-key'))
    with pytest.raises(RuntimeError, match='HTTP 401') as failure:
        novita.discover_models(SimpleNamespace(api_key_encrypted='encrypted', api_base_url='https://api.novita.ai/openai/v1'))
    assert 'private-key' not in str(failure.value)


@pytest.mark.parametrize('content,passed', [('{"status":"OK"}', True), ('not JSON', False), ('{"status":"wrong"}', False)])
def test_connection_checks_structured_output(monkeypatch, content, passed):
    def request(configuration, messages, limit, **kwargs):
        assert kwargs['json_output'] is True and limit == 256
        return content, {}
    monkeypatch.setattr(llm, '_provider_request', request)
    config = SimpleNamespace(provider='novita')
    if passed:
        assert llm.test_llm_connection(config) == 200
    else:
        with pytest.raises(RuntimeError): llm.test_llm_connection(config)
