"""Turn measured browser evidence into precise, route-scoped repair findings.

The browser validator already measures accessibility (axe-core), horizontal
overflow at narrow widths and keyboard focus visibility. These are objective and
cheap to verify again, so they are repaired before any screenshot opinion.
Findings use the same shape as visual-review findings so the existing repair
path can apply them.

Only measurements the validator actually returns are used: axe-core violations
(critical/serious), document overflow at the 390px and 320px viewports, and the
computed outline/box-shadow of elements reached by sampled Tab presses.
"""
from __future__ import annotations

MAX_FINDINGS_PER_ROUTE = 8
NARROW_VIEWPORTS = {'mobile': 390, 'reflow': 320}
SHELL_HINTS = ('header', 'footer', 'primary-navigation', 'navigation-band', 'brand-row', 'site-header', 'site-footer')


def _is_shell(selector: str) -> bool:
    return any(hint in str(selector or '').lower() for hint in SHELL_HINTS)


def collect(rendered: dict) -> dict:
    """Return {'routes': {route: [finding]}, 'shell': [finding]} from validator results."""
    per_route: dict[str, dict] = {}
    selector_pages: dict[tuple, set] = {}
    pages = {row.get('page') for row in rendered.get('results', []) if row.get('page')}
    for row in rendered.get('results', []):
        route, viewport = row.get('page'), row.get('viewport')
        if not route:
            continue
        found = per_route.setdefault(route, {})
        for rule in row.get('axe', []) or []:
            if rule.get('kind') != 'violations' or rule.get('impact') not in ('critical', 'serious'):
                continue
            selectors = [node.get('selector', '') for node in rule.get('nodes', [])[:5]]
            for selector in selectors:
                selector_pages.setdefault((rule.get('id'), selector), set()).add(route)
            key = ('axe', rule.get('id'))
            item = found.setdefault(key, {
                'priority': 'HIGH' if rule.get('impact') == 'critical' else 'MEDIUM', 'area': 'accessibility',
                'rule': rule.get('id'), 'selectors': [], 'viewports': [],
                'problem': (rule.get('help') or rule.get('id')) + ' (axe-core ' + str(rule.get('id')) + ')',
                'fix': 'Correct the listed elements so this check passes: ' + str(
                    next((node.get('message') for node in rule.get('nodes', []) if node.get('message')), ''))[:300]})
            item['selectors'] = list(dict.fromkeys(item['selectors'] + selectors))[:5]
            item['viewports'] = list(dict.fromkeys(item['viewports'] + [viewport]))
        snapshot = row.get('snapshot') or {}
        if viewport in NARROW_VIEWPORTS and snapshot.get('overflow'):
            item = found.setdefault(('overflow',), {
                'priority': 'MEDIUM', 'area': 'responsive layout', 'rule': 'horizontal-overflow', 'selectors': [], 'viewports': [],
                'problem': 'The page scrolls sideways on narrow screens',
                'fix': 'Let content reflow at narrow widths: remove fixed widths, allow grids and tables to stack or scroll inside '
                       'their own container, and wrap long words.'})
            item['viewports'] = list(dict.fromkeys(item['viewports'] + [f"{viewport} {snapshot.get('viewport', NARROW_VIEWPORTS[viewport])}px "
                                                                        f"(content {snapshot.get('documentWidth')}px)"]))
        if viewport == 'desktop':
            samples = [sample for sample in row.get('focus_samples', []) or [] if sample.get('tag') not in (None, 'BODY', 'HTML')]
            invisible = [sample for sample in samples
                         if str(sample.get('outline', '')).startswith('none') and str(sample.get('shadow', 'none')) in ('none', '')]
            if samples and len(invisible) * 2 >= len(samples):
                found.setdefault(('focus',), {
                    'priority': 'MEDIUM', 'area': 'keyboard focus', 'rule': 'focus-visible', 'viewports': ['desktop'],
                    'selectors': list(dict.fromkeys(str(sample.get('label') or sample.get('tag'))[:40] for sample in invisible))[:5],
                    'problem': 'Keyboard focus is not visible on most sampled controls',
                    'fix': 'Add a clearly visible :focus-visible style (outline or ring with enough contrast) to links, buttons and fields.'})
    shell, routes = [], {}
    everywhere = {key for key, seen in selector_pages.items() if len(pages) > 1 and seen == pages}
    for route, found in per_route.items():
        body = []
        for item in found.values():
            shared = item['selectors'] and all(_is_shell(selector) or (item.get('rule'), selector) in everywhere
                                               for selector in item['selectors'])
            finding = {key: item[key] for key in ('priority', 'area', 'problem', 'fix')}
            finding['evidence'] = {'rule': item.get('rule'), 'selectors': item['selectors'], 'viewports': item['viewports']}
            finding['problem'] += (': ' + ', '.join(item['selectors'][:3])) if item['selectors'] else ''
            if shared:
                finding['scope'] = 'SHARED_SHELL'
                if not any(existing['evidence']['rule'] == finding['evidence']['rule'] for existing in shell):
                    shell.append(finding)
            else:
                body.append(finding)
        if body:
            routes[route] = sorted(body, key=lambda item: item['priority'] != 'HIGH')[:MAX_FINDINGS_PER_ROUTE]
    return {'routes': routes, 'shell': shell[:MAX_FINDINGS_PER_ROUTE]}


def count(evidence: dict) -> int:
    return sum(len(items) for items in evidence.get('routes', {}).values()) + len(evidence.get('shell', []))


def repair_flags(evidence: dict, known_routes: set, mode: str) -> tuple[dict, list[dict]]:
    """Repair-pass flags for measured findings, plus findings held back for review.

    DBIM keeps its mandated shell, palette and typography: the shared shell and
    colour-contrast findings are reported for review instead of auto-corrected,
    so an automatic fix can never move the site off the DBIM tokens.
    """
    held = []

    def allowed(finding, route):
        if mode == 'DBIM' and finding['evidence'].get('rule') == 'color-contrast':
            held.append({'route': route, **finding})
            return False
        return True

    flags = {}
    body = []
    for route, findings in evidence.get('routes', {}).items():
        if route not in known_routes:
            continue
        kept = [finding for finding in findings if allowed(finding, route)]
        if kept:
            body.append({'route': route, 'findings': kept})
    if body:
        flags['_visual_repairs'] = body
    shell = evidence.get('shell', [])
    if shell and mode == 'DBIM':
        held.extend({'route': 'shared-shell', **finding} for finding in shell)
    elif shell:
        flags['_visual_shell_repairs'] = [{'route': '/', 'scope': 'SHARED_SHELL', 'findings': shell}]
    return flags, held


CHECK = 'measured-quality'
PREFIX = 'Measured accessibility/layout checks still fail on '


def record_remaining(state: dict, evidence: dict, record_issue) -> None:
    """Replace earlier measured-quality issues with what the latest render shows."""
    state['late_check_issues'] = [item for item in state.get('late_check_issues', []) if item.get('check') != CHECK]
    state['poc_warnings'] = [item for item in state.get('poc_warnings', [])
                             if not (item.get('stage') == 'late-check' and PREFIX in str(item.get('message', '')))]
    groups = [(route, findings) for route, findings in evidence.get('routes', {}).items()]
    if evidence.get('shell'):
        groups.append(('shared-shell', evidence['shell']))
    for route, findings in groups:
        summary = '; '.join(finding['problem'][:140] for finding in findings[:4])
        record_issue(state, 'CONTENT', CHECK, PREFIX + route + ': ' + summary, [] if route == 'shared-shell' else [route])
