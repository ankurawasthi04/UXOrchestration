"""Run independent route workers concurrently and retain a stable merge order."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import datetime, timezone
from queue import Empty, Queue
from pathlib import Path
import hashlib
import json

from app.services.atomic_files import atomic_text


def screen_request_fingerprint(messages):
    return hashlib.sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def load_screen_candidate(path, request_fingerprint):
    """Load an unaccepted candidate only when its exact prompt still matches."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        saved = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    candidate = saved.get('candidate') if isinstance(saved, dict) else None
    if saved.get('request_fingerprint') != request_fingerprint or not isinstance(candidate, dict):
        return None
    if not all(isinstance(candidate.get(name), str) for name in ('html', 'css', 'javascript')):
        return None
    return candidate


def save_screen_candidate(path, request_fingerprint, candidate):
    """Persist a raw model candidate for re-validation after a worker restart."""
    if not all(isinstance(candidate.get(name), str) for name in ('html', 'css', 'javascript')):
        raise ValueError('Only complete screen candidates can be checkpointed')
    atomic_text(Path(path), json.dumps({'request_fingerprint': request_fingerprint,
                                      'candidate': candidate}, ensure_ascii=False))


def generate_or_resume_candidate(path, messages, generate):
    """Return a route candidate, reusing only an exact-prompt checkpoint.

    Failed calls do not write a checkpoint. Complete candidates remain
    untrusted until the coordinator validates and independently reviews them.
    """
    fingerprint = screen_request_fingerprint(messages)
    cached = load_screen_candidate(path, fingerprint)
    if cached is not None:
        return cached, True
    candidate = generate()
    if isinstance(candidate, dict) and all(isinstance(candidate.get(name), str)
                                           for name in ('html', 'css', 'javascript')):
        save_screen_candidate(path, fingerprint, candidate)
    return candidate, False


class ScreenWorkerBatch:
    """Execute a small route batch concurrently; callbacks run on the caller thread."""

    def __init__(self, items, key, worker, max_workers):
        self._executor = ThreadPoolExecutor(max_workers=max(1, int(max_workers)),
                                            thread_name_prefix='screen-worker')
        self._events = Queue()
        self._futures = {}
        self._results = {}
        self._keys = []
        self._closed = False
        for item in items:
            item_key = key(item)
            if item_key in self._futures:
                self.close(cancel_pending=True)
                raise ValueError('Duplicate screen worker key: ' + str(item_key))
            self._keys.append(item_key)
            context = copy_context()
            def publish(event):
                if isinstance(event, dict):
                    event=dict(event)
                    event.setdefault('emitted_at',datetime.now(timezone.utc).isoformat())
                self._events.put(event)
            self._futures[item_key] = self._executor.submit(context.run, worker, item, publish)

    @property
    def keys(self):
        return tuple(self._keys)

    def _dispatch(self, callback, timeout=0):
        try:
            event = self._events.get(timeout=timeout)
        except Empty:
            return False
        if callback:
            callback(event)
        return True

    def drain_events(self, callback=None):
        count = 0
        while self._dispatch(callback):
            count += 1
        return count

    def result_for(self, item_key, on_event=None, wait_interval=0.2):
        if item_key not in self._futures:
            raise KeyError('Unknown screen worker: ' + str(item_key))
        future = self._futures[item_key]
        while not future.done():
            self._dispatch(on_event, timeout=wait_interval)
        self.drain_events(on_event)
        if item_key not in self._results:
            self._results[item_key] = future.result()
        return self._results[item_key]

    def close(self, cancel_pending=False):
        if self._closed:
            return
        self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=cancel_pending)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close(cancel_pending=exc_type is not None)
        return False


class ScreenArtifactOrder:
    """Accept each generated route exactly once in its declared deterministic order."""

    def __init__(self, routes):
        self._routes = tuple(routes)
        if len(set(self._routes)) != len(self._routes):
            raise ValueError('Screen artifact order contains duplicate routes')
        self._next = 0

    def accept(self, route, artifact):
        if self._next >= len(self._routes) or route != self._routes[self._next]:
            expected = self._routes[self._next] if self._next < len(self._routes) else '<none>'
            raise ValueError(f'Screen merge order violation: expected {expected}, received {route}')
        if not isinstance(artifact, dict) or not all(isinstance(artifact.get(key), str)
                                                     for key in ('html', 'css', 'javascript')):
            raise ValueError('Screen artifact is incomplete and cannot be merged')
        self._next += 1
        return artifact

    def assert_complete(self):
        if self._next != len(self._routes):
            raise ValueError('Screen artifact merge is incomplete')
