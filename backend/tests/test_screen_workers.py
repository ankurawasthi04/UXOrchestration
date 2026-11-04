from threading import Barrier, Lock
from contextvars import ContextVar
import time

import pytest

from app.services.screen_workers import (
    ScreenArtifactOrder,
    ScreenWorkerBatch,
    generate_or_resume_candidate,
    load_screen_candidate,
    screen_request_fingerprint,
)


def _candidate(label):
    return {'html': '<h1>' + label + '</h1>', 'css': '', 'javascript': ''}


def test_screen_workers_overlap_but_results_remain_readable_in_route_order():
    barrier = Barrier(3)
    lock = Lock()
    completed = []

    def worker(route, emit):
        barrier.wait(timeout=2)
        time.sleep({'/a': 0.03, '/b': 0.02, '/c': 0.01}[route])
        with lock:
            completed.append(route)
        emit({'route': route, 'state': 'candidate-ready'})
        return _candidate(route)

    events=[]
    with ScreenWorkerBatch(['/a', '/b', '/c'], lambda route: route, worker, 3) as batch:
        assert batch.result_for('/a',events.append)['html'] == '<h1>/a</h1>'
        assert batch.result_for('/b',events.append)['html'] == '<h1>/b</h1>'
        assert batch.result_for('/c',events.append)['html'] == '<h1>/c</h1>'
    assert set(completed) == {'/a', '/b', '/c'}
    assert completed != ['/a', '/b', '/c']
    assert events and all(event.get('emitted_at') for event in events)


def test_worker_receives_the_callers_run_context():
    run_context = ContextVar('screen-worker-test-run', default=None)
    token = run_context.set('run-123')
    try:
        with ScreenWorkerBatch(['/'], lambda route: route,
                               lambda route, emit: run_context.get(), 1) as batch:
            assert batch.result_for('/') == 'run-123'
    finally:
        run_context.reset(token)


def test_worker_failure_does_not_discard_successful_routes_and_route_can_retry():
    attempts = {'/bad': 0}

    def worker(route, emit):
        if route == '/bad':
            attempts[route] += 1
            raise RuntimeError('temporary provider error')
        return _candidate(route)

    with ScreenWorkerBatch(['/bad', '/good'], lambda route: route, worker, 2) as batch:
        with pytest.raises(RuntimeError, match='temporary provider error'):
            batch.result_for('/bad')
        assert batch.result_for('/good')['html'] == '<h1>/good</h1>'

    def retry(route, emit):
        attempts[route] += 1
        return _candidate(route)

    with ScreenWorkerBatch(['/bad'], lambda route: route, retry, 1) as batch:
        assert batch.result_for('/bad')['html'] == '<h1>/bad</h1>'
    assert attempts['/bad'] == 2


def test_worker_candidate_checkpoint_recovers_only_matching_complete_prompt(tmp_path):
    path = tmp_path / 'candidate.json'
    messages = [{'role': 'user', 'content': 'route /inventory'}]
    calls = []

    candidate, reused = generate_or_resume_candidate(
        path, messages, lambda: calls.append('first') or _candidate('inventory'))
    assert candidate == _candidate('inventory') and not reused
    assert load_screen_candidate(path, screen_request_fingerprint(messages)) == candidate

    recovered, reused = generate_or_resume_candidate(
        path, messages, lambda: calls.append('unexpected') or _candidate('wrong'))
    assert recovered == candidate and reused and calls == ['first']

    replacement, reused = generate_or_resume_candidate(
        path, [{'role': 'user', 'content': 'changed route contract'}],
        lambda: calls.append('changed') or _candidate('new'))
    assert replacement == _candidate('new') and not reused
    assert calls == ['first', 'changed']
    assert load_screen_candidate(path, 'wrong-fingerprint') is None


def test_failed_or_incomplete_generation_never_creates_candidate_checkpoint(tmp_path):
    path = tmp_path / 'candidate.json'
    messages = [{'role': 'user', 'content': 'route /'}]

    with pytest.raises(RuntimeError, match='provider failed'):
        generate_or_resume_candidate(path, messages, lambda: (_ for _ in ()).throw(RuntimeError('provider failed')))
    assert not path.exists()

    incomplete, reused = generate_or_resume_candidate(path, messages, lambda: {'html': '<p>partial'} )
    assert incomplete == {'html': '<p>partial'} and not reused
    assert not path.exists()


def test_deterministic_merge_rejects_duplicate_missing_or_incomplete_artifacts():
    order = ScreenArtifactOrder(['/first', '/second'])
    assert order.accept('/first', _candidate('1')) == _candidate('1')
    with pytest.raises(ValueError, match='expected /second'):
        order.accept('/third', _candidate('3'))
    assert order.accept('/second', _candidate('2')) == _candidate('2')
    order.assert_complete()

    with pytest.raises(ValueError, match='duplicate'):
        ScreenArtifactOrder(['/first', '/first'])

    incomplete = ScreenArtifactOrder(['/first'])
    with pytest.raises(ValueError, match='incomplete'):
        incomplete.accept('/first', {'html': '<p>x</p>', 'css': ''})
    with pytest.raises(ValueError, match='incomplete'):
        incomplete.assert_complete()
