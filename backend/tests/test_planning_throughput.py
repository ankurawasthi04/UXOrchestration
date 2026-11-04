"""Planning speed fixes must not change what the model sees per requirement or the merged result."""
import json
import threading
import time

import pytest

from app.services import parallel_requests, production_pipeline, source_interpretation
from app.services.parallel_requests import parallel_map


def test_parallel_map_keeps_order_merges_usage_and_reports_on_caller_thread():
    caller = threading.get_ident()
    seen_threads, messages = set(), []

    def worker(item, item_usage, item_progress):
        time.sleep(0.05 * (5 - item))  # finish in reverse order
        item_usage['prompt_tokens'] = item
        item_progress('done ' + str(item))
        seen_threads.add(threading.get_ident())
        return item * 10

    def progress(message):
        assert threading.get_ident() == caller
        messages.append(message)

    usage = {'prompt_tokens': 100}
    assert parallel_map(range(5), worker, usage, progress, max_workers=3) == [0, 10, 20, 30, 40]
    assert usage['prompt_tokens'] == 110 and sorted(messages) == ['done ' + str(i) for i in range(5)]
    assert len(seen_threads) > 1


def test_parallel_map_raises_stop_request_first():
    from app.services.run_control import RunStopped

    def worker(item, item_usage, item_progress):
        if item == 0:
            raise ValueError('bad output')
        if item == 1:
            raise RunStopped('CANCELLED', 'stop')
        return item

    with pytest.raises(RunStopped):
        parallel_map(range(4), worker, {}, None, max_workers=3)


def _contract(screen_count=40, requirement_count=300, global_count=30, field_text=4000):
    screens = [{'title': 'Screen ' + str(i), 'route': '/s' + str(i), 'requirement_ids': [],
                'fields': ['Field ' + str(i) + ' ' + 'x' * field_text]} for i in range(screen_count)]
    rows, parts = [], []
    for index in range(requirement_count):
        rid = 'FR-' + str(index)
        if index < global_count:
            routes = [screen['route'] for screen in screens]
        else:
            routes = [screens[index % screen_count]['route']]
            screens[index % screen_count]['requirement_ids'].append(rid)
        rows.append({'id': rid, 'text': 'The system shall do thing ' + str(index) + '.', 'kind': 'UI', 'routes': routes})
        parts.append({'id': rid, 'parts': [{'kind': 'UI', 'scope': 'GLOBAL_CONSTRAINT' if index < global_count else 'INTERACTION',
                                            'description': 'd', 'source_quote': 'thing ' + str(index), 'routes': routes}]})
    source = '\n'.join(row['id'] + ' ' + row['text'] for row in rows)
    return {'source_text': source, 'screens': screens, 'requirements': rows,
            'semantic_interpretation': {'requirements': parts, 'tables': [], 'records': []}}


def _old_leaf_screens(contract, row):
    """Screens the previous recursive split gave a requirement reviewed on its own."""
    return {screen['route'] for screen in contract['screens']
            if row['id'] in screen.get('requirement_ids', []) or screen['route'] in row.get('routes', [])}


def test_batches_cover_every_requirement_once_with_at_least_its_old_context():
    contract = _contract()
    assert production_pipeline._review_size(contract) > production_pipeline.REVIEW_BUDGET_CHARS
    batches = production_pipeline._review_batches(contract)
    ids = [row['id'] for batch in batches for row in batch['requirements']]
    assert sorted(ids) == sorted(row['id'] for row in contract['requirements'])
    by_id = {row['id']: row for row in contract['requirements']}
    for batch in batches:
        routes = {screen['route'] for screen in batch['screens']}
        for row in batch['requirements']:
            assert _old_leaf_screens(contract, by_id[row['id']]) <= routes
            assert row['id'] + ': ' + row['text'] in batch['source_text'] or batch['source_text'] == contract['source_text']
        selected = {row['id'] for row in batch['requirements']}
        assert {item['id'] for item in batch['semantic_interpretation']['requirements']} == selected
        if len(batch['requirements']) > 1:
            assert production_pipeline._review_size(batch) <= production_pipeline.REVIEW_BUDGET_CHARS
    # 300 requirements used to become ~300 single-requirement calls; now a handful.
    assert len(batches) <= 12


def test_batch_gets_full_source_when_it_fits():
    contract = _contract(screen_count=4, requirement_count=40, global_count=4, field_text=20000)
    batches = production_pipeline._review_batches(contract, budget=production_pipeline._review_size(contract) - 1)
    assert any(batch['source_text'] == contract['source_text'] for batch in batches)


def test_review_specification_merges_batches_and_calls_far_fewer_times(monkeypatch):
    contract = _contract()
    calls = []

    def fake_request(configuration, stage, payload, validate, cache_root, usage, progress=None, max_attempts=2):
        calls.append(len(payload['requirements']))
        usage['prompt_tokens'] = usage.get('prompt_tokens', 0) + 1
        first = payload['requirements'][0]['id']
        return {'findings': [{'severity': 'REVIEW', 'category': 'DESIGN_DEFAULT', 'requirement_id': first, 'message': 'm', 'source_quote': 'q'}],
                'roles': [], 'data_entities': [], 'workflows': []}

    monkeypatch.setattr(production_pipeline, 'checked_request', fake_request)
    usage, messages = {}, []
    review = production_pipeline.review_specification(contract, object(), '/tmp/x', usage, messages.append)
    assert sum(calls) == 300 and len(calls) <= 12
    assert len(review['findings']) == len(calls) and usage['prompt_tokens'] == len(calls)
    assert any('source-complete batches' in message for message in messages)


def test_parallel_classification_matches_sequential(monkeypatch):
    inventory = {'requirements': {('R' + str(i)): {'id': 'R' + str(i), 'text': 'The user shall see item ' + str(i)} for i in range(40)}}

    def fake_request(configuration, stage, payload, validate, cache_root, usage, progress=None, max_attempts=2):
        time.sleep(0.01 * (len(payload['requirements']) % 3))
        output = {'requirements': [{'id': row['id'], 'parts': [{'kind': 'UI', 'scope': 'INTERACTION', 'description': 'see',
                                                                'source_quote': row['text']}]} for row in payload['requirements']]}
        validate(output)
        return json.loads(json.dumps(output))

    monkeypatch.setattr(source_interpretation, 'checked_request', fake_request)
    monkeypatch.setattr(parallel_requests, 'default_workers', lambda: 1)
    sequential = source_interpretation.classify_inventory(inventory, object(), '/tmp/x', {})
    monkeypatch.setattr(parallel_requests, 'default_workers', lambda: 3)
    parallel = source_interpretation.classify_inventory(inventory, object(), '/tmp/x', {})
    assert parallel == sequential


def test_parallel_registration_matches_sequential(monkeypatch):
    source = '\n'.join('REQ-' + str(i) + ' The user shall do task number ' + str(i) + ' in the portal.' for i in range(600))

    def fake_request(configuration, stage, payload, validate, cache_root, usage, progress=None, max_attempts=2):
        block = payload['block']
        rows = [{'source_id': line.split(' ')[0], 'source_quote': line} for line in block['text'].splitlines() if line.strip()]
        output = {'disposition': 'REQUIREMENTS', 'reason': 'r', 'requirements': rows}
        validate(output)
        return output

    monkeypatch.setattr(source_interpretation, 'checked_request', fake_request)
    monkeypatch.setattr(parallel_requests, 'default_workers', lambda: 1)
    sequential = source_interpretation.register_source(source, object(), '/tmp/x', {})
    monkeypatch.setattr(parallel_requests, 'default_workers', lambda: 3)
    parallel = source_interpretation.register_source(source, object(), '/tmp/x', {})
    assert len(sequential['blocks']) > 3 and parallel == sequential
