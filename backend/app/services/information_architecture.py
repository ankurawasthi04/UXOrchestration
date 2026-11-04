"""Consolidate the planned screens into a coherent information architecture.

Runs after source-backed screen planning and before navigation and prompts:

1. State views listed as screens (loading, empty, error, retry, plain success)
   become states of the screen they belong to. Real destinations stay pages:
   anything with its own URL that users land on, share, print or revisit, such as
   a confirmation or receipt showing a record, an external-return result, or a
   site-wide page (not found, maintenance, offline, signed out).
2. Two plans of the same user task are merged.
3. The root route is always a landing page that explains the product. If the
   planner put a task at ``/``, that task moves to its own route.

Every merge keeps the merged screen's requirement IDs, labels and source mapping
on the surviving screen, and is recorded in ``contract['information_architecture']``.
The model only proposes; code validates and applies. If the proposal is
unavailable or invalid, no screens are merged, but the landing page is still
created.
"""
from __future__ import annotations

import copy
import re

LANDING_ORIGIN = 'LANDING'
COLLECTIONS = ('sections', 'fields', 'controls', 'interactions', 'states', 'requirement_ids')
RULES = (
    'Fold a planned screen into another as a STATE when it is only a moment of that task: loading, empty, no results, '
    'error, retry, timeout, pending or a plain success message. Keep it as its own page when it is a real destination: '
    'it has its own URL that users land on, share, print or come back to; it shows a record such as a reference number '
    'or receipt; it is the result of returning from an external step; it is a site-wide page (not found, maintenance, '
    'offline, signed out); or the source defines it as a separate step of a multi-step flow. Merge two screens as '
    'DUPLICATE_TASK only when they plan the same user task. Never merge screens for different audiences or roles. '
    'Never merge the root route into another screen.'
)


def _screen_summary(screen: dict) -> dict:
    return {key: screen.get(key) for key in ('route', 'title', 'audience', 'sections', 'fields', 'controls',
                                             'interactions', 'states') if screen.get(key) not in (None, [], '')} | {
        'requirement_count': len(screen.get('requirement_ids', []))}


def _slug(value: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', str(value or '').lower()).strip('-')


def validate_ia_plan(plan: dict, screens: list[dict]) -> dict:
    """Check a proposal against the planned screens; raise ValueError with a fixable message."""
    if not isinstance(plan, dict):
        raise ValueError('Return an information-architecture object')
    by_route = {screen['route']: screen for screen in screens}
    merges = plan.get('merges', [])
    if not isinstance(merges, list):
        raise ValueError('merges must be a list')
    kept = {item.get('route') for item in plan.get('keep_as_page', []) if isinstance(item, dict)}
    sources, targets = set(), set()
    for item in merges:
        if not isinstance(item, dict):
            raise ValueError('Each merge must be an object')
        route, into, kind = item.get('route'), item.get('into'), item.get('kind')
        if route not in by_route or into not in by_route:
            raise ValueError('Merges may use only exact planned routes: ' + str(route) + ' -> ' + str(into))
        if route == into or route == '/':
            raise ValueError('A screen cannot merge into itself, and the root route is never merged')
        if kind not in ('STATE', 'DUPLICATE_TASK'):
            raise ValueError('Merge kind must be STATE or DUPLICATE_TASK')
        if kind == 'STATE' and not str(item.get('state_name') or '').strip():
            raise ValueError('A STATE merge needs a short state_name')
        if route in kept:
            raise ValueError(route + ' cannot be both kept as a page and merged')
        if route in sources:
            raise ValueError(route + ' is merged more than once')
        if by_route[route].get('audience', 'public') != by_route[into].get('audience', 'public'):
            raise ValueError('Do not merge screens for different audiences: ' + route + ' -> ' + into)
        sources.add(route)
        targets.add(into)
    if sources & targets:
        raise ValueError('Merge targets must be surviving screens (no chains): ' + ', '.join(sorted(sources & targets)))
    if not isinstance(plan.get('root_is_landing', False), bool):
        raise ValueError('root_is_landing must be true or false')
    return plan


def propose_ia(contract: dict, configuration, cache_root, usage, progress=None) -> dict | None:
    if configuration is None:
        return None
    from app.services.production_pipeline import checked_request
    screens = [screen for screen in contract.get('screens', []) if isinstance(screen, dict)]
    brief = contract.get('product_brief') or {}
    try:
        return checked_request(configuration, 'information-architecture', {
            'product': {key: brief.get(key) for key in ('product_name', 'purpose', 'audiences', 'primary_actions', 'key_journeys')},
            'screens': [_screen_summary(screen) for screen in screens],
            'rules': RULES,
            'output_contract': (
                'Return {"merges":[{"route":"screen to remove","into":"surviving screen","kind":"STATE|DUPLICATE_TASK",'
                '"state_name":"short state name, for STATE","reason":"why"}],"keep_as_page":[{"route":"exact route",'
                '"reason":"why it is a real destination"}],"root_is_landing":false}. root_is_landing is true only when the '
                'screen at / already introduces the whole product and leads to its main tasks, not when it is one task. '
                'Use exact planned routes. Propose nothing you are unsure about.')},
            lambda result: validate_ia_plan(result, screens), cache_root, usage, progress)
    except Exception as error:
        from app.services.run_control import RunStopped
        if isinstance(error, RunStopped):
            raise
        return {'merges': [], 'keep_as_page': [], 'root_is_landing': False, 'unavailable_reason': str(error)[:300]}


def _remap_routes(contract: dict, mapping: dict) -> None:
    """Point requirement rows and source obligation parts at surviving routes."""
    def remap(routes):
        return list(dict.fromkeys(mapping.get(route, route) for route in routes or []))
    for row in contract.get('requirements', []) or []:
        if isinstance(row, dict) and row.get('routes'):
            row['routes'] = remap(row['routes'])
    interpretation = contract.get('semantic_interpretation') or {}
    for row in interpretation.get('requirements', []) or []:
        for part in row.get('parts', []) or []:
            if part.get('routes'):
                part['routes'] = remap(part['routes'])
    assumption = contract.get('entry_route_assumption')
    if isinstance(assumption, dict) and assumption.get('route') in mapping:
        assumption['route'] = mapping[assumption['route']]


def apply_ia_plan(contract: dict, plan: dict | None) -> dict:
    """Apply validated merges and the landing root; return the updated contract."""
    result = copy.deepcopy(contract)
    screens = [screen for screen in result.get('screens', []) if isinstance(screen, dict)]
    record = {'method': 'MODEL' if plan and 'unavailable_reason' not in plan else 'NONE', 'merges': [], 'kept_pages': [],
              'landing': {}}
    if plan and plan.get('unavailable_reason'):
        record['unavailable_reason'] = plan['unavailable_reason']
    mapping = {}
    if plan:
        try:
            validate_ia_plan(plan, screens)
            merges = plan.get('merges', [])
        except ValueError as error:
            record['invalid_proposal'] = str(error)[:300]
            merges = []
        by_route = {screen['route']: screen for screen in screens}
        for item in merges:
            source, target = by_route[item['route']], by_route[item['into']]
            for key in COLLECTIONS:
                target[key] = list(dict.fromkeys(target.get(key, []) + source.get(key, [])))
            if item['kind'] == 'STATE':
                state = str(item['state_name']).strip()
                target['states'] = list(dict.fromkeys(target.get('states', []) + [state]))
                target.setdefault('state_views', []).append({
                    'name': state, 'from_route': source['route'], 'from_title': source.get('title'),
                    'requirement_ids': source.get('requirement_ids', []), 'reason': item.get('reason', '')})
            mapping[source['route']] = target['route']
            record['merges'].append({key: item.get(key) for key in ('route', 'into', 'kind', 'state_name', 'reason')}
                                    | {'title': source.get('title')})
        screens = [screen for screen in screens if screen['route'] not in mapping]
        record['kept_pages'] = [item for item in plan.get('keep_as_page', []) if isinstance(item, dict)]
    root = next((screen for screen in screens if screen['route'] == '/'), None)
    root_is_landing = bool(plan and plan.get('root_is_landing') and not record.get('invalid_proposal')) or \
        bool(root and root.get('origin') == LANDING_ORIGIN)
    if not root_is_landing:
        taken = {screen['route'] for screen in screens}
        if root is not None:
            base = '/' + (_slug(root.get('title')) or 'start')
            moved, suffix = base, 2
            while moved in taken:
                moved, suffix = base + '-' + str(suffix), suffix + 1
            root['route'] = moved
            root.pop('path', None)
            for key, value in list(mapping.items()):
                if value == '/':
                    mapping[key] = moved
            mapping['/'] = moved
            record['landing']['moved_root_task_to'] = moved
        brief = result.get('product_brief')
        if isinstance(brief, dict):
            for action in brief.get('primary_actions', []) or []:
                if isinstance(action, dict) and action.get('route') in mapping:
                    action['route'] = mapping[action['route']]
            for journey in brief.get('key_journeys', []) or []:
                if isinstance(journey, dict):
                    journey['routes'] = [mapping.get(route, route) for route in journey.get('routes', [])]
        landing = landing_screen(result, screens)
        screens = [landing] + screens
        record['landing']['created'] = True
    else:
        record['landing']['created'] = False
        if root is not None:
            screens = [root] + [screen for screen in screens if screen is not root]
    _remap_routes(result, mapping)
    result['screens'] = screens
    result['information_architecture'] = record
    return result


def landing_screen(contract: dict, screens: list[dict]) -> dict:
    """The product landing page: purpose, primary actions and entry to key tasks."""
    brief = contract.get('product_brief') or {}
    routes = {screen['route']: screen for screen in screens}
    actions = [action for action in brief.get('primary_actions', []) if isinstance(action, dict) and action.get('route') in routes]
    if not actions:
        public = [screen for screen in screens if screen.get('audience', 'public') != 'staff'] or screens
        actions = [{'label': screen.get('title'), 'route': screen['route']} for screen in public[:4]]
    controls = list(dict.fromkeys(routes[action['route']].get('title') for action in actions if routes.get(action['route'])))
    return {'title': brief.get('product_name') or contract.get('public_title') or 'Home', 'route': '/', 'audience': 'public',
            'origin': LANDING_ORIGIN, 'inferred': True,
            'sections': ['Product introduction', 'Main tasks'],
            'fields': [], 'controls': controls,
            'interactions': ['Start a main task from the landing page'], 'states': [], 'requirement_ids': [],
            'landing_actions': actions}


def landing_journeys(contract: dict) -> list[dict]:
    """Navigation edges from the landing page to its primary actions (labels match its controls)."""
    screens = {screen['route']: screen for screen in contract.get('screens', []) if isinstance(screen, dict)}
    landing = screens.get('/')
    if not landing or landing.get('origin') != LANDING_ORIGIN:
        return []
    edges = []
    for action in landing.get('landing_actions', []):
        target = screens.get(action.get('route'))
        if target and target.get('title') in landing.get('controls', []) and action['route'] != '/':
            edges.append({'source_route': '/', 'target_route': action['route'], 'action_label': target['title'],
                          'purpose': 'Primary action from the product landing page', 'context_fields': []})
    return edges
