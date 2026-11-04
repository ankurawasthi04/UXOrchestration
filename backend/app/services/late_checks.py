"""Classify checks that run after screens are accepted.

Late checks must not silently discard accepted screens. Each problem is kept as
an issue on the run instead of failing it:

- INFRASTRUCTURE: the checker itself did not finish (validator timeout or
  disconnect). The output is packaged and the check is marked NOT_CHECKED.
- CONTENT: a route-level defect (copied requirement wording, a missing asset
  reference, browser errors that survived recovery). The output is packaged and
  the issue stays visible for review.
- POLICY: internal instructions visible in the UI. The output is packaged, but
  approval is blocked until the issue is fixed.
"""
from __future__ import annotations

import html
import json
import re

INTERNAL_MARKERS = (
    'interactive prototype using mock data', 'backend services are not connected', 'dbim-guided prototype',
    'system prompt:', 'agent instructions:', 'execution_plan', 'hidden reasoning:', 'owner-supplied clarifications',
    'owner-supplied answer:', 'approved project asset references:',
)
# Requirement wording (normative statements), not display text the SRS asks the UI to show.
REQUIREMENT_WORDING = re.compile(
    r'\b(shall|must|should|is required to|will be able to|the system|the application|the user can|the user shall|'
    r'requirement|acceptance criteria)\b', re.I)
REQUIREMENT_ID = re.compile(r'\b[A-Z]{2,6}(?:-[A-Z]{2,6})?-\d{1,4}\b')
SEVERITY = {'INFRASTRUCTURE': 'REVIEW', 'CONTENT': 'REVIEW', 'POLICY': 'BLOCKING'}


def _visible_sources(files: dict[str, str]) -> dict[str, str]:
    return {name: html.unescape(value).lower() for name, value in files.items()
            if isinstance(value, str) and name.endswith(('.html', '.jsx', '.tsx', '.js', '.ts'))}


def routes_for_text(files: dict[str, str], text: str, manifest: list[dict], technology: str) -> list[str]:
    """Return the planned routes whose page body contains ``text`` (lower-case)."""
    routes = []
    if technology == 'REACT':
        from app.services.refinement import embedded_pages
        for name, value in files.items():
            if not name.endswith(('.jsx', '.tsx')):
                continue
            try:
                pages, _, _ = embedded_pages(value)
            except ValueError:
                continue
            routes.extend(page.get('route') for page in pages
                          if text in html.unescape(str(page.get('content', ''))).lower())
    else:
        by_path = {item.get('path'): item.get('route') for item in manifest if item.get('path')}
        for name, value in files.items():
            if name in by_path and text in html.unescape(value).lower():
                routes.append(by_path[name])
    return list(dict.fromkeys(route for route in routes if route))


def find_instruction_leaks(files: dict[str, str], requirements: str, approved_content: list[str] | None = None,
                           extra_texts: list[str] | None = None) -> list[dict]:
    """Find internal instructions or copied requirement wording in user-facing source.

    A long SRS line that is display text (no normative wording) is allowed: an SRS
    can require the UI to show an exact message. Requirement statements copied as
    page copy, and internal pipeline markers, are reported.
    """
    sources = _visible_sources(files)
    joined = '\n'.join(sources.values())
    approved = {line.strip().lower() for content in (approved_content or []) for line in str(content).splitlines()}
    leaks = []
    for marker in INTERNAL_MARKERS:
        if marker in joined:
            leaks.append({'kind': 'INTERNAL_MARKER', 'text': marker})
    for document in [requirements or ''] + list(extra_texts or []):
        for line in str(document).splitlines():
            text = line.strip()
            lowered = text.lower()
            if len(text) < 80 or lowered in approved or lowered not in joined:
                continue
            if REQUIREMENT_WORDING.search(text) or REQUIREMENT_ID.search(text) or document is not requirements:
                leaks.append({'kind': 'COPIED_REQUIREMENT', 'text': lowered})
    unique = {(item['kind'], item['text']): item for item in leaks}
    return list(unique.values())


def record_issue(state: dict, kind: str, check: str, message: str, routes: list[str] | None = None) -> dict:
    """Keep a late-check problem visible on the run without discarding output."""
    issue = {'kind': kind, 'severity': SEVERITY[kind], 'check': check, 'message': str(message)[:1200],
             'routes': list(routes or [])}
    issues = state.setdefault('late_check_issues', [])
    if issue not in issues:
        issues.append(issue)
        state.setdefault('poc_warnings', []).append({
            'route': ', '.join(issue['routes']) or 'all', 'stage': 'late-check', 'late_check': kind,
            'message': ('Approval blocked: ' if issue['severity'] == 'BLOCKING' else 'Review required: ') + issue['message']})
    return issue


def blocking_issues(state: dict) -> list[dict]:
    return [item for item in state.get('late_check_issues', []) if item.get('severity') == 'BLOCKING']


def rendered_outcome(rendered: dict) -> str:
    """COMPLETE, INFRASTRUCTURE (checker did not finish) or RUNTIME_ERRORS (page defects)."""
    from app.services.render_validation import supports_render_schema
    if not supports_render_schema(rendered):
        return 'INFRASTRUCTURE'
    if not rendered.get('executed') or rendered.get('status') != 'COMPLETED' or rendered.get('errors'):
        return 'INFRASTRUCTURE'
    expected = rendered.get('expected_page_viewports')
    if not rendered.get('results') or (expected is not None and len(rendered['results']) != expected):
        return 'INFRASTRUCTURE'
    if any(item.get('console_errors') for item in rendered.get('results', [])):
        return 'RUNTIME_ERRORS'
    return 'COMPLETE'


def runtime_error_routes(rendered: dict) -> list[str]:
    return list(dict.fromkeys(item.get('page', 'unknown') for item in rendered.get('results', [])
                              if item.get('console_errors')))


def issue_report(state: dict) -> str:
    return json.dumps({'issues': state.get('late_check_issues', []),
                       'policy': 'Late checks never discard accepted screens. BLOCKING issues prevent approval; '
                                 'REVIEW issues remain visible for the reviewer.'}, indent=2, ensure_ascii=False)
