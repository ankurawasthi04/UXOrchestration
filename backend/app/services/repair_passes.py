"""One repair pass at a time, with its own scope, outcome and usage record.

Repair instructions used to live in loose ``execution_plan`` keys that were
never cleared, so later passes regenerated routes that were already fixed and
the keys leaked into feedback runs. A pass now:

1. starts from a plan with no stale repair keys,
2. sets only its own keys for the duration of one generation call,
3. always removes them afterwards, and
4. records each named route as APPLIED, KEPT_PREVIOUS or DEFERRED. Anything not
   applied stays visible in ``state['unresolved_repairs']``; it is not silently
   retried by unrelated passes.
"""
from __future__ import annotations

import copy
import json
import uuid
from datetime import datetime, timezone

REPAIR_KEYS = ('_functional_repairs', '_visual_repairs', '_visual_shell_repairs', '_locked_journeys')


def strip_repair_state(plan: dict) -> dict:
    """Return a copy of a plan without transient repair keys (safe to reuse in later runs)."""
    clean = dict(plan or {})
    for key in REPAIR_KEYS:
        clean.pop(key, None)
    return clean


def _routes(flags: dict) -> list[str]:
    routes = []
    for key in ('_functional_repairs', '_visual_repairs'):
        routes.extend(item.get('route') for item in flags.get(key, []) or [] if isinstance(item, dict))
    if flags.get('_visual_shell_repairs'):
        routes.append('shared-shell')
    return list(dict.fromkeys(route for route in routes if route))


def _findings(flags: dict, route: str) -> list:
    found = []
    for key in ('_functional_repairs', '_visual_repairs'):
        for item in flags.get(key, []) or []:
            if isinstance(item, dict) and item.get('route') == route:
                found.extend(item.get('findings') or [{k: v for k, v in item.items() if k != 'route'}])
    return found


def _usage_delta(before: dict, after: dict) -> dict:
    return {key: after.get(key, 0) - before.get(key, 0) for key in after if isinstance(after.get(key), (int, float))}


def run_repair_pass(state: dict, kind: str, flags: dict, generate, progress=None) -> bool:
    """Run one repair pass. ``generate(plan)`` returns processed ``(files, usage)``.

    Returns True when new files were produced (some routes may still have kept
    their previous accepted screen). On any failure other than a stop request the
    current files are kept unchanged and the pass is recorded as FAILED.
    """
    from app.services.run_control import RunStopped, ledger_counts
    plan = state['execution_plan']
    for key in REPAIR_KEYS:
        plan.pop(key, None)
    plan.update(copy.deepcopy(flags))
    routes = _routes(flags)
    record = {'id': uuid.uuid4().hex[:12], 'kind': kind, 'routes': routes,
              'started_at': datetime.now(timezone.utc).isoformat()}
    before = ledger_counts()
    applied = False
    try:
        files, usage = generate(plan)
    except RunStopped:
        raise
    except Exception as error:  # keep accepted output; report the failed pass
        record.update(status='FAILED', error=str(error)[:600],
                      outcomes={route: {'status': 'KEPT_PREVIOUS', 'reason': str(error)[:300]} for route in routes})
        if progress:
            progress(kind.capitalize() + ' repair pass did not complete; previously accepted screens were kept')
    else:
        outcomes = {}
        try:
            outcomes = json.loads(files.pop('repair-outcomes.json', '{"routes":{}}')).get('routes', {})
        except (TypeError, ValueError):
            outcomes = {}
        try:
            shell = json.loads(files.get('visual-correction-report.json', '{}')).get('shared_shell', {})
        except (TypeError, ValueError):
            shell = {}
        if 'shared-shell' in routes:
            outcomes['shared-shell'] = {'status': 'APPLIED' if shell.get('status') == 'APPLIED' else 'KEPT_PREVIOUS',
                                        'reason': shell.get('reason', '')}
        for route in routes:
            outcomes.setdefault(route, {'status': 'APPLIED', 'reason': ''})
        for name, value in usage.items():
            if isinstance(value, (int, float)):
                state.setdefault('token_usage', {})[name] = state.get('token_usage', {}).get(name, 0) + value
        state['generated_files'] = files
        record.update(status='COMPLETED', outcomes=outcomes, token_usage=usage)
        applied = True
    finally:
        for key in REPAIR_KEYS:
            plan.pop(key, None)
    record['finished_at'] = datetime.now(timezone.utc).isoformat()
    record['ledger_delta'] = _usage_delta(before, ledger_counts())
    unresolved = state.setdefault('unresolved_repairs', [])
    for route, outcome in record['outcomes'].items():
        if outcome.get('status') == 'APPLIED':
            # Resolution is judged by the next render and review, not assumed.
            unresolved[:] = [item for item in unresolved if not (item['route'] == route and item['kind'] == kind)]
        else:
            findings = (flags.get('_visual_shell_repairs') if route == 'shared-shell' else None) or _findings(flags, route)
            unresolved.append({'pass_id': record['id'], 'kind': kind, 'route': route, 'status': outcome.get('status'),
                               'reason': outcome.get('reason', ''), 'findings': findings})
    state.setdefault('repair_passes', []).append(record)
    return applied


def mark_rolled_back(state: dict, reason: str, flags: dict) -> None:
    """Record that the last pass was undone; its findings become unresolved again."""
    passes = state.get('repair_passes') or []
    if not passes:
        return
    record = passes[-1]
    record['status'] = 'ROLLED_BACK'
    record['rollback_reason'] = reason
    unresolved = state.setdefault('unresolved_repairs', [])
    for route in record.get('routes', []):
        findings = (flags.get('_visual_shell_repairs') if route == 'shared-shell' else None) or _findings(flags, route)
        record.setdefault('outcomes', {})[route] = {'status': 'ROLLED_BACK', 'reason': reason}
        unresolved.append({'pass_id': record['id'], 'kind': record['kind'], 'route': route, 'status': 'ROLLED_BACK',
                           'reason': reason, 'findings': findings})
