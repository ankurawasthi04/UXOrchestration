"""Read model metadata without returning provider credentials or raw responses."""
import threading
import time
import httpx
from cryptography.fernet import InvalidToken
from app.services.llm import decrypt_api_key


_MODEL_CATALOGUE_TTL_SECONDS = 900
_MODEL_CATALOGUE_CACHE = {}
_MODEL_CATALOGUE_LOCK = threading.Lock()


def discover_models(configuration):
    key = decrypt_api_key(configuration.api_key_encrypted)
    try:
        response = httpx.get(configuration.api_base_url.rstrip('/') + '/models',
                            headers={'Authorization': 'Bearer ' + key}, timeout=20,
                            follow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError(f'Novita model discovery returned HTTP {response.status_code}. Check API access and endpoint.')
        data = response.json().get('data')
        if not isinstance(data, list):
            raise ValueError('Invalid model list')
        models = {row['id']: {'id': row['id'], 'name': str(row.get('title') or row['id']),
                             'context_size': row.get('context_size'),
                             'input_modalities': [value for value in row.get('input_modalities', []) if isinstance(value, str)] if isinstance(row.get('input_modalities'), list) else [],
                             'output_modalities': [value for value in row.get('output_modalities', []) if isinstance(value, str)] if isinstance(row.get('output_modalities'), list) else [],
                             'supports_vision': 'image' in row.get('input_modalities', []) if isinstance(row.get('input_modalities'), list) else None,
                             'max_output_tokens': row.get('max_output_tokens')}
                  for row in data if isinstance(row, dict) and isinstance(row.get('id'), str)}
        return sorted(models.values(), key=lambda row: row['id'])
    except (httpx.HTTPError, ValueError, TypeError) as error:
        raise RuntimeError('Unable to retrieve Novita models. Check connection and API access.') from error


def model_output_limit(configuration, model):
    """Return the selected model's advertised output ceiling, when available.

    Catalogue metadata is cached briefly so generation does not make a model
    discovery request for every agent call. A missing value leaves the caller
    free to use its requested budget and learn a provider limit from HTTP 400.
    """
    base_url = str(getattr(configuration, 'api_base_url', '') or '').rstrip('/')
    if not base_url or not model:
        return None
    key = (base_url, str(model))
    now = time.monotonic()
    with _MODEL_CATALOGUE_LOCK:
        cached = _MODEL_CATALOGUE_CACHE.get(key)
        if cached and cached[0] > now:
            return cached[1]
    try:
        row = next((item for item in discover_models(configuration) if item.get('id') == model), None)
        value = row.get('max_output_tokens') if row else None
        limit = int(value) if value is not None else None
        if limit is not None and limit <= 0:
            limit = None
    except (InvalidToken, RuntimeError, TypeError, ValueError, OverflowError):
        limit = None
    if limit is not None:
        with _MODEL_CATALOGUE_LOCK:
            _MODEL_CATALOGUE_CACHE[key] = (now + _MODEL_CATALOGUE_TTL_SECONDS, limit)
    return limit
