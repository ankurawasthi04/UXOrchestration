"""Run independent model requests concurrently with sequential-equivalent results.

Used for planning stages whose requests do not depend on each other (source
block registration, requirement classification batches, specification review
batches). Guarantees:

- results are returned in input order, so every merge is identical to the
  sequential loop it replaces;
- each request is unchanged, so validated-result caching still applies;
- progress callbacks run on the caller thread (they write to the caller's DB
  session, which is not thread-safe);
- token usage is collected per request and added to the caller's usage dict;
- the run context (cancellation, lease, ledger) is copied into each worker;
- the first failure in input order is raised after in-flight work stops, with
  a stop request taking priority.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from queue import Empty, Queue


def default_workers() -> int:
    try:
        from app.settings import settings
        return max(1, int(settings.provider_max_concurrency))
    except Exception:
        return 1


def parallel_map(items, worker, usage: dict, progress=None, max_workers: int | None = None) -> list:
    """Call ``worker(item, item_usage, item_progress)`` for every item; return results in order."""
    items = list(items)
    workers = min(len(items), max_workers or default_workers())
    if workers <= 1:
        return [worker(item, usage, progress) for item in items]
    events: Queue = Queue()
    usages = [dict() for _ in items]

    def run(index, item):
        return worker(item, usages[index], (lambda message: events.put(message)) if progress else None)

    def drain():
        while True:
            try:
                message = events.get_nowait()
            except Empty:
                return
            progress(message)

    executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='planning-request')
    futures = [executor.submit(copy_context().run, run, index, item) for index, item in enumerate(items)]
    try:
        while not all(future.done() for future in futures):
            try:
                message = events.get(timeout=0.2)
            except Empty:
                continue
            if progress:
                progress(message)
            if any(future.done() and future.exception() is not None for future in futures):
                break
        failures = [future.exception() for future in futures if future.done() and future.exception() is not None]
        if failures:
            for future in futures:
                future.cancel()
            executor.shutdown(wait=True, cancel_futures=True)
            if progress:
                drain()
            from app.services.run_control import RunStopped
            raise next((error for error in failures if isinstance(error, RunStopped)), failures[0])
        if progress:
            drain()
        results = [future.result() for future in futures]
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
        for item_usage in usages:
            for name, value in item_usage.items():
                if isinstance(value, (int, float)):
                    usage[name] = usage.get(name, 0) + value
    return results
