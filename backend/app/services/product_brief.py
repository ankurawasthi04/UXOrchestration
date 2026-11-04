"""A short, source-grounded product brief shared by every design and screen worker.

Screen workers previously saw only their own route's requirement excerpts, so no
page could explain what the product is for. The brief gives every worker the
product's purpose, audiences, primary actions and key journeys. Facts must come
from the SRS: the purpose is accepted only with verbatim supporting excerpts.
"""
from __future__ import annotations

import re

MAX_SOURCE_CHARS = 9000


def _source_sample(source: str) -> str:
    """The opening of the SRS (where purpose and scope usually live), bounded."""
    text = str(source or '')
    return text if len(text) <= MAX_SOURCE_CHARS else text[:MAX_SOURCE_CHARS].rsplit('\n', 1)[0]


def _names(items) -> list[str]:
    names = []
    for item in items or []:
        if isinstance(item, dict):
            value = item.get('name') or item.get('title') or item.get('label')
        else:
            value = item
        if isinstance(value, str) and value.strip() and value.strip() not in names:
            names.append(value.strip())
    return names


def fallback_brief(contract: dict) -> dict:
    """Deterministic brief from the reviewed plan when the brief request is unavailable."""
    screens = [screen for screen in contract.get('screens', []) if isinstance(screen, dict)]
    review = contract.get('plan_review') or {}
    public = [screen for screen in screens if screen.get('audience', 'public') != 'staff']
    actions = [{'label': screen.get('title'), 'route': screen.get('route')} for screen in (public or screens)[:4]
               if screen.get('title') and screen.get('route')]
    source = ' '.join(str(contract.get('authoritative_source_text') or contract.get('source_text') or '').split())
    sentence = next((part.strip() for part in re.split(r'(?<=[.!?])\s+', source)
                     if 40 <= len(part.strip()) <= 300 and not re.search(r'\b(shall|must)\b', part, re.I)), '')
    return {'method': 'FALLBACK', 'product_name': contract.get('public_title') or '',
            'purpose': sentence, 'audiences': [{'name': name, 'goal': ''} for name in _names(review.get('roles'))],
            'primary_actions': actions, 'key_journeys': [], 'value_points': [], 'tone': '',
            'source_quotes': [sentence] if sentence else []}


def build_product_brief(contract: dict, configuration, cache_root, usage, progress=None) -> dict:
    """Return a validated brief, or a deterministic fallback (never blocks planning)."""
    if configuration is None:
        return fallback_brief(contract)
    from app.services.production_pipeline import checked_request, bind_source_quote
    source = str(contract.get('source_text') or '')
    screens = [{'route': screen.get('route'), 'title': screen.get('title'), 'audience': screen.get('audience', 'public')}
               for screen in contract.get('screens', []) if isinstance(screen, dict)]
    routes = {screen['route'] for screen in screens}
    review = contract.get('plan_review') or {}

    def validate(result):
        if not isinstance(result, dict):
            raise ValueError('Return a brief object')
        purpose = result.get('purpose')
        if not isinstance(purpose, str) or not 20 <= len(purpose.strip()) <= 400:
            raise ValueError('purpose must be one or two plain sentences (20-400 characters)')
        quotes = result.get('source_quotes')
        if not isinstance(quotes, list) or not quotes:
            raise ValueError('source_quotes must contain verbatim SRS excerpts that support the purpose')
        result['source_quotes'] = [bind_source_quote(source, quote) for quote in quotes[:4]]
        for name in ('audiences', 'primary_actions', 'key_journeys', 'value_points'):
            result.setdefault(name, [])
            if not isinstance(result[name], list):
                raise ValueError(name + ' must be a list')
        result['primary_actions'] = result['primary_actions'][:4]
        for action in result['primary_actions']:
            if not isinstance(action, dict) or action.get('route') not in routes or not isinstance(action.get('label'), str):
                raise ValueError('primary_actions need a short label and an exact planned route')
        for journey in result['key_journeys']:
            if not isinstance(journey, dict) or not isinstance(journey.get('routes'), list) or \
                    any(route not in routes for route in journey['routes']):
                raise ValueError('key_journeys may use only exact planned routes')
        result['value_points'] = [str(item)[:160] for item in result['value_points'][:5]]
        result['product_name'] = str(result.get('product_name') or contract.get('public_title') or '')[:120]
        result['tone'] = str(result.get('tone') or '')[:120]

    try:
        result = checked_request(configuration, 'product-brief', {
            'source_opening': _source_sample(source),
            'screens': screens,
            'reviewed_roles': _names(review.get('roles')),
            'reviewed_workflows': _names(review.get('workflows')),
            'reviewed_data_entities': _names(review.get('data_entities')),
            'output_contract': (
                'Return {"product_name":"name stated in the source, else empty","purpose":"one or two plain sentences: what the product '
                'lets its users do and why","audiences":[{"name":"source role or audience","goal":"what they come to do"}],'
                '"primary_actions":[{"label":"2-4 word call to action","route":"exact planned route"}],'
                '"key_journeys":[{"name":"short journey name","routes":["exact planned routes in order"]}],'
                '"value_points":["short user-facing benefit stated or directly implied by the source"],'
                '"tone":"a few words describing appropriate voice for this audience","source_quotes":["verbatim SRS excerpts supporting the purpose"]}. '
                'Use only facts in the source. Do not invent statistics, prices, partners, awards, dates or contact details. '
                'At most four primary actions, ordered by importance to the main audience. This brief is shared by every screen designer.')},
            validate, cache_root, usage, progress)
        result['method'] = 'MODEL'
        return result
    except Exception as error:
        from app.services.run_control import RunStopped
        if isinstance(error, RunStopped):
            raise
        brief = fallback_brief(contract)
        brief['fallback_reason'] = str(error)[:300]
        return brief


def apply_brief_to_contract(contract: dict, brief: dict) -> dict:
    """Expose the brief and the reviewed role/entity/workflow lists where prompts read them."""
    review = contract.get('plan_review') or {}
    for key in ('roles', 'data_entities', 'workflows'):
        if not contract.get(key) and review.get(key):
            contract[key] = review[key]
    contract['product_brief'] = brief
    if brief.get('purpose') and not contract.get('scope'):
        contract['scope'] = brief['purpose']
    if brief.get('product_name') and not contract.get('public_title'):
        contract['public_title'] = brief['product_name']
    return contract
