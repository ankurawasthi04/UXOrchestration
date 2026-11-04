"""Source-derived, incremental frontend release planning and handoff notes.

This partitions a validated screen contract into small connected releases. It
does not remove requirements from the master contract: every version records
the complete route and requirement inventory and clearly labels deferred work.
"""
from __future__ import annotations

import re
import json
import math
from collections import defaultdict, deque
from copy import deepcopy


def _complexity(screen: dict) -> int:
    """Estimate prompt/implementation weight from planned work, not route count."""
    return max(1, 2 + len(screen.get("fields", [])) // 3
               + len(screen.get("controls", [])) // 3
               + len(screen.get("interactions", [])) // 2
               + len(screen.get("states", [])) // 4)


SINGLE_RUN_MAX_SCREENS = 5
MIN_SCREENS_PER_RELEASE = 3
MAX_RELEASES = 7


def _release_count(screens: list[dict]) -> int:
    """Choose how many versions to generate.

    Up to ``SINGLE_RUN_MAX_SCREENS`` screens are generated in one run. Larger
    plans are split so each version carries at least ``MIN_SCREENS_PER_RELEASE``
    screens, scaled by route count and estimated work, capped at ``MAX_RELEASES``.
    """
    count = len(screens)
    if count <= SINGLE_RUN_MAX_SCREENS:
        return 1 if count else 0
    total_work = sum(_complexity(screen) for screen in screens)
    target = math.ceil(max(count / 4, total_work / 140))
    return max(2, min(MAX_RELEASES, target, count // MIN_SCREENS_PER_RELEASE))


def _balanced_slices(items: list[str], weights: dict[str, int], groups: int) -> list[list[str]]:
    """Split ordered routes into contiguous, roughly equal-work releases."""
    if not items:
        return []
    groups = max(1, min(groups, len(items)))
    result: list[list[str]] = []
    cursor = 0
    remaining_work = sum(weights[route] for route in items)
    for index in range(groups):
        groups_left = groups - index
        routes_left = len(items) - cursor
        if groups_left == 1:
            result.append(items[cursor:])
            break
        target_work = remaining_work / groups_left
        end = cursor
        current_work = 0
        max_end = len(items) - (groups_left - 1)
        while end < max_end:
            next_work = weights[items[end]]
            if end > cursor and current_work + next_work > target_work:
                break
            current_work += next_work
            end += 1
            if current_work >= target_work:
                break
        if end == cursor:
            current_work = weights[items[end]]
            end += 1
        result.append(items[cursor:end])
        cursor = end
        remaining_work -= current_work
    return result


def create_version_plan(contract: dict, *, capacity: int | None = None, single_version: bool = False) -> dict:
    """Plan one run for small inventories and connected versions for larger ones.

    Explicit capacity is retained for deterministic callers and tests. Normal
    application runs choose a release count from route count and estimated work.
    """
    screens = [deepcopy(item) for item in contract.get("screens", []) if item.get("route")]
    routes = {item["route"]: item for item in screens}
    edges = contract.get("navigation_plan", {}).get("journeys", [])
    outgoing: dict[str, list[str]] = defaultdict(list)
    undirected: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        source, target = edge.get("source_route"), edge.get("target_route")
        if source in routes and target in routes and source != target:
            if target not in outgoing[source]:
                outgoing[source].append(target)
            undirected[source].add(target)
            undirected[target].add(source)

    entry = "/" if "/" in routes else (screens[0]["route"] if screens else None)
    ordered: list[str] = []
    seen: set[str] = set()
    # Traverse the explicit UI journey first, keeping an entry task together.
    if entry:
        stack = [entry]
        while stack:
            route = stack.pop()
            if route in seen:
                continue
            seen.add(route)
            ordered.append(route)
            # Follow one complete source-planned action chain before returning
            # to sibling destinations. This keeps a transactional journey
            # together in early versions instead of taking a breadth-first
            # sample of unrelated pages.
            stack.extend(reversed(outgoing.get(route, [])))
    # Fill out the entry-connected public cluster before staff/admin screens.
    for screen in screens:
        route = screen["route"]
        if route not in seen and screen.get("audience", "public").casefold() not in {"staff", "admin", "administrator"}:
            queue = deque([route])
            while queue:
                current = queue.popleft()
                if current in seen:
                    continue
                seen.add(current)
                ordered.append(current)
                queue.extend(sorted(undirected.get(current, set()), key=lambda value: screens.index(routes[value])))
    # Operational/staff interfaces form later coherent groups, while retaining
    # their explicit dependencies and source order.
    for screen in screens:
        route = screen["route"]
        if route not in seen:
            queue = deque([route])
            while queue:
                current = queue.popleft()
                if current in seen:
                    continue
                seen.add(current)
                ordered.append(current)
                queue.extend(sorted(undirected.get(current, set()), key=lambda value: screens.index(routes[value])))

    weights = {route: _complexity(routes[route]) for route in ordered}
    audiences = {route: ("staff" if str(routes[route].get("audience", "public")).casefold()
                         in {"staff", "admin", "administrator"} else "public") for route in ordered}
    groups: list[list[str]] = []
    if capacity is not None:
        # Explicit capacity remains available for focused callers/tests.
        for route in ordered:
            audience_group = audiences[route]
            if not groups or (route != entry and
                              (sum(weights[item] for item in groups[-1]) + weights[route] > capacity
                               or audiences[groups[-1][0]] != audience_group)):
                groups.append([])
            groups[-1].append(route)
        selected_capacity = capacity
    else:
        # DBIM sites are delivered whole in one version (owner decision, 26 Oct 2026).
        selected_count = 1 if single_version else _release_count([routes[route] for route in ordered])
        audience_routes: dict[str, list[str]] = {"public": [], "staff": []}
        for route in ordered:
            audience_routes[audiences[route]].append(route)
        if selected_count <= 1:
            audience_routes = {"public": list(ordered), "staff": []}
        nonempty = [name for name in ("public", "staff") if audience_routes[name]]
        group_counts = {name: 1 for name in nonempty}
        remaining_groups = max(0, selected_count - len(nonempty))
        while remaining_groups:
            eligible = [name for name in nonempty if len(audience_routes[name]) > group_counts[name]]
            if not eligible:
                break
            name = max(eligible, key=lambda key: len(audience_routes[key]) / group_counts[key])
            group_counts[name] += 1
            remaining_groups -= 1
        for name in nonempty:
            groups.extend(_balanced_slices(audience_routes[name], weights, group_counts[name]))
        selected_capacity = None

    if capacity is None and len(groups) > 1 and entry:
        # Version 1 must already work as a product: the landing page plus the
        # primary navigation destinations, so its menu has no missing targets.
        # Each destination pulled forward swaps places with a non-essential
        # version 1 route, keeping version sizes balanced.
        primary = [item.get("route") for item in contract.get("navigation_plan", {}).get("primary_navigation", [])
                   if isinstance(item, dict) and item.get("route") in routes][:6]
        essential = [route for route in dict.fromkeys([entry] + primary) if route in routes]
        position = {route: index for index, route in enumerate(ordered)}
        for route in essential:
            source = next((index for index, group in enumerate(groups) if route in group), 0)
            if source == 0:
                continue
            groups[source].remove(route)
            groups[0].append(route)
            swappable = [item for item in groups[0] if item not in essential]
            if swappable:
                back = max(swappable, key=lambda item: position[item])
                groups[0].remove(back)
                groups[source].append(back)
        groups = [sorted(group, key=lambda item: position[item]) for group in groups if group]
    costs = [sum(weights[route] for route in group) for group in groups]

    versions = []
    all_routes = set(routes)
    for index, group in enumerate(groups):
        deferred = [route for route in ordered if route not in set(r for prior in groups[:index + 1] for r in prior)]
        group_screens = [routes[route] for route in group]
        versions.append({
            "number": index + 1,
            "name": _version_name(group_screens, index + 1),
            "routes": group,
            "screen_titles": [routes[route].get("title", route) for route in group],
            "requirement_ids": sorted({req for screen in group_screens for req in screen.get("requirement_ids", [])}),
            "estimated_complexity": costs[index],
            "depends_on_routes": sorted({edge.get("source_route") for edge in edges
                                          if edge.get("target_route") in group and edge.get("source_route") in all_routes
                                          and edge.get("source_route") not in group}),
            "remaining_routes_after": deferred,
        })
    return {
        "version": 1,
        "strategy": "connected-source-journey-slices",
        "entry_route": entry,
        "capacity": selected_capacity,
        "selected_version_count": len(versions),
        "version_count_range": [1, 1] if single_version or len(screens) <= SINGLE_RUN_MAX_SCREENS else [2, MAX_RELEASES],
        "single_version": single_version,
        "policy": {"single_run_max_screens": SINGLE_RUN_MAX_SCREENS, "min_screens_per_version": MIN_SCREENS_PER_RELEASE, "max_versions": MAX_RELEASES},
        "screen_count": len(screens),
        "requirement_ids": sorted({req for screen in screens for req in screen.get("requirement_ids", [])}),
        "route_inventory": [{"route": screen["route"], "title": screen.get("title", screen["route"]),
                             "audience": screen.get("audience", "public"),
                             "requirement_ids": screen.get("requirement_ids", [])} for screen in screens],
        "versions": versions,
    }


def apply_release_scope(execution_plan: dict, versioning: dict, index: int) -> dict:
    """Keep the full route registry while sending only this release's screens to generation."""
    versions = versioning.get("plan", {}).get("versions", [])
    if not 0 <= index < len(versions):
        raise ValueError("No further SRS-derived screen version is available")
    version = versions[index]
    master = versioning.get("master_contract") or execution_plan.get("screen_contract", {})
    routes = set(version.get("routes", []))
    scoped = deepcopy(execution_plan)
    full_contract = deepcopy(master)
    full_contract["screens"] = [item for item in master.get("screens", []) if item.get("route") in routes]
    scoped["screen_contract"] = full_contract
    scoped["page_manifest"] = [{key: screen[key] for key in ("title", "route", "path", "audience") if key in screen}
                               for screen in master.get("screens", [])]
    previous = set(versioning.get("completed_routes", []))
    available = previous | routes
    scoped["version_scope"] = {
        "version_number": version.get("number", index + 1),
        "version_name": version.get("name"),
        "routes": version.get("routes", []),
        "included_requirement_ids": version.get("requirement_ids", []),
        "deferred_routes": version.get("remaining_routes_after", []),
        "available_routes": sorted(available),
        "product_complete": index == len(versions) - 1,
        "previous_readme": versioning.get("previous_readme", ""),
        "continuity_rules": [
            "Extend the previously generated UI and retain its validated page bodies, styles, controls, mock state and interactions.",
            "Preserve the product-wide identity, shared shell, route paths, design tokens, asset roles and accessibility patterns.",
            "Use the full route manifest for links, but implement only the assigned screens in this version.",
        ],
    }
    nav = deepcopy(scoped.get("navigation_plan", {}))
    nav["primary_navigation"] = [item for item in nav.get("primary_navigation", []) if item.get("route") in available]
    nav["secondary_navigation"] = [item for item in nav.get("secondary_navigation", []) if item.get("route") in available]
    nav["journeys"] = [item for item in nav.get("journeys", [])
                        if item.get("source_route") in available and item.get("target_route") in available]
    scoped["navigation_plan"] = nav
    return scoped


def _version_name(screens: list[dict], number: int) -> str:
    if number == 1:
        return "Core user journey"
    audiences = {str(screen.get("audience", "public")).casefold() for screen in screens}
    if audiences & {"staff", "admin", "administrator"}:
        return "Operations and administration"
    titles = " ".join(str(screen.get("title", "")) for screen in screens)
    words = re.findall(r"[A-Za-z]{4,}", titles)
    return ("Supporting user journeys" if not words else "Additional " + words[0].title() + " screens")


def make_version_readme(*, project_name: str, number: int, version: dict, plan: dict,
                        screens: list[dict], complete: bool, previous_readme: str = "",
                        design_summary: str = "", quality_evidence: dict | None = None,
                        assumptions: list | None = None, source_fingerprint: str = "") -> str:
    """Create a compact but detailed implementation handoff for future slices."""
    routes = set(version.get("routes", []))
    requirements = version.get("requirement_ids", [])
    deferred = version.get("remaining_routes_after", [])
    screen_rows = [item for item in screens if item.get("route") in routes]
    sections = [
        f"# {project_name} — Version {number}: {version.get('name', 'UI release')}",
        "",
        "This file is the continuity brief for this generated UI version and every later version. The full SRS remains authoritative; this version is a partial frontend release slice.",
        "",
        "## Release scope",
        f"- Status: {'Complete screen inventory generated' if complete else 'Partial product; more SRS screens remain'}.",
        f"- Included routes ({len(routes)}): " + (", ".join(f"`{route}`" for route in version.get("routes", [])) or "none"),
        f"- Source requirement IDs represented on included screens ({len(requirements)}): " + (", ".join(f"`{item}`" for item in requirements) or "none recorded by the screen plan"),
        "- Remaining routes for later versions: " + (", ".join(f"`{route}`" for route in deferred) or "none"),
        "- This is frontend UI with local mock data. External services, server behavior, and standards certification are not implemented by this export.",
        "- Master SRS fingerprint: `" + (source_fingerprint or "not recorded") + "`.",
        "",
        "## Screen responsibilities and handoff",
    ]
    for screen in screen_rows:
        sections.extend([
            f"### {screen.get('title', screen['route'])} (`{screen['route']}`)",
            "- Purpose: " + str(screen.get("purpose") or screen.get("description") or "Complete the user task described by its source-linked route contract."),
            "- Required sections: " + (", ".join(map(str, screen.get("sections", []))) or "use the source screen contract"),
            "- Controls and interactions: " + ("; ".join(map(str, screen.get("interactions", []) + screen.get("controls", []))) or "see the source screen contract"),
            "- Traceability: " + (", ".join(f"`{item}`" for item in screen.get("requirement_ids", [])) or "No route-specific IDs assigned"),
            "",
        ])
    sections.extend([
        "## Shared design and implementation contract",
        "- Preserve the product identity, shared shell, route registry, navigation hierarchy, footer, typography, color tokens, spacing, component behavior, accessibility conventions, responsive breakpoints, and asset attribution already established in this version.",
        "- Reuse shared components and mock collections. Extend the existing files and route registry; do not create a second header, footer, design system, or parallel application shell.",
        "- Preserve current route paths and all existing screen interactions. Add new route links where they make sense in contextual journeys and focused global navigation.",
        "- Keep page bodies focused on the task; use consistent loading, empty, error, success, and confirmation states where applicable.",
        "- Use supplied/selected assets first. For STANDARD flow, keep only relevant, HTTPS, attributable external resources already selected for this product. For DBIM flow, use only approved local assets and its versioned design tokens.",
        "- Use mock data consistently across list, detail, booking, profile, and admin screens. Never invent approved identity, policy wording, real contacts, or factual review/update dates.",
        "",
        "## Continuity and next version instructions",
        "- Extend the generated files from this version. Keep all previously generated route bodies and interactions intact while adding the next version's screens.",
        "- Reuse the same mock-data schema and design tokens. If the SRS requires a new entity, add it without renaming or deleting existing collections or fields.",
        "- The next version should implement: " + (", ".join(f"`{route}`" for route in deferred) or "No additional routes are planned."),
        "- Cross-version dependencies to carry forward: " + (", ".join(f"`{route}`" for route in version.get("depends_on_routes", [])) or "No prior-route dependency recorded."),
        "- Mark a product workflow incomplete when it crosses into a route that has not been generated yet. Do not present this slice as the complete product.",
        "- Earlier per-version handoffs are retained in `version-history/README-vN.md` in cumulative exports.",
        "",
        "## Quality and verification record",
        "- Validate every included screen against its route contract, exact source-linked fields and controls, responsive layouts, keyboard and focus behavior, and its relevant user journey.",
        "- Run rendered desktop and mobile checks and review screenshots for hierarchy, spacing, typography, contrast, assets, clipping, and consistency.",
        "- Fix high-impact defects before approval. Record checks that could not run as not checked; do not claim they passed.",
        "- Keep SRS mapping and automated presence checks distinct from functional verification and DBIM/GIGW compliance certification.",
    ])
    if quality_evidence:
        sections.extend([
            "- Version review snapshot: " + str(quality_evidence.get("status", "results recorded")) + ".",
            "- Source coverage: " + str(quality_evidence.get("coverage", "not recorded")) + ".",
            "- Browser journey checks: " + str(quality_evidence.get("journeys", "not checked")) + ".",
            "- Visual review: " + str(quality_evidence.get("visual", "not checked")) + ".",
            "- Remaining review findings: " + str(quality_evidence.get("findings", "none recorded")) + ".",
        ])
    if assumptions:
        sections.extend(["", "## Recorded assumptions and open owner inputs"])
        for item in assumptions:
            message = (item.get("message") or item.get("question") or item.get("assumption")) if isinstance(item, dict) else str(item)
            if message:
                sections.append("- " + str(message))
    sections.extend([
        "",
        "## Design context",
        design_summary.strip() or "Continue the design direction and exact tokens saved in `prompt-package.json`, `specification.json`, and the generated shared stylesheet.",
        "",
        "## Artifacts to consult before extending",
        "- `screen-contract.json` — the included source-linked page contracts.",
        "- `version-plan.json` — complete screen inventory and route assignments across versions.",
        "- `mock-data.json` — shared local fixture schema and stable mock records.",
        "- `prompt-package.json` and `specification.json` — product-wide design brief and source traceability.",
        "- `visual-review.json`, `journey-results.json`, and `validation-report.json` — evidence and outstanding review items when present.",
        "- `version-history/README-vN.md` — handoff notes from every prior screen version.",
        "",
    ])
    return "\n".join(sections)


def combine_mock_data(previous: dict, current: dict) -> dict:
    """Union version fixtures by stable IDs, retaining prior records and roles."""
    result = deepcopy(current or {"collections": {}})
    result.setdefault("collections", {})
    for name, rows in (previous or {}).get("collections", {}).items():
        existing = result["collections"].setdefault(name, [])
        if not isinstance(existing, list) or not isinstance(rows, list):
            continue
        keys = {str(row.get("id", repr(row))) for row in existing if isinstance(row, dict)}
        for row in rows:
            key = str(row.get("id", repr(row))) if isinstance(row, dict) else repr(row)
            if key not in keys:
                existing.append(deepcopy(row))
                keys.add(key)
    roles = result.setdefault("roles", [])
    for role in (previous or {}).get("roles", []):
        if role not in roles:
            roles.append(deepcopy(role))
    return result


def merge_screen_markers(previous_script: str, current_script: str) -> str:
    """Carry validated per-screen behavior forward while using the new shared runtime."""
    pattern = re.compile(r"/\*SCREEN_START:([a-f0-9]+)\*/.*?/\*SCREEN_END:\1\*/", re.S)
    current_ids = {match.group(1) for match in re.finditer(r"/\*SCREEN_START:([a-f0-9]+)\*/", current_script)}
    prior = [match.group(0) for match in pattern.finditer(previous_script)
             if re.search(r"/\*SCREEN_START:([a-f0-9]+)\*/", match.group(0)).group(1) not in current_ids]
    if not prior:
        return current_script
    handoff = "\n".join(prior)
    react_boundary = "},[route]);const page="
    if react_boundary in current_script:
        position = current_script.find(react_boundary)
        return current_script[:position] + handoff + current_script[position:]
    return current_script + "\n" + handoff


def _merge_runtime_fixtures(script: str, fixtures: dict, namespace: str) -> str:
    """Change only the generated local fixture initializer and storage key."""
    marker = "window.PortalMock=window.PortalMock?.key==="
    start = script.find(marker)
    if start < 0:
        return script
    object_start = script.find("?window.PortalMock:{initial:", start)
    if object_start < 0:
        return script
    prefix = script[:start] + marker + json.dumps(namespace, ensure_ascii=False) + "?window.PortalMock:{initial:"
    decoder = json.JSONDecoder()
    value_start = object_start + len("?window.PortalMock:{initial:")
    try:
        _, consumed = decoder.raw_decode(script[value_start:])
    except json.JSONDecodeError:
        return script
    after_initial = value_start + consumed
    key_marker = ",key:"
    key_start = script.find(key_marker, after_initial)
    if key_start < 0:
        return script
    try:
        _, key_consumed = decoder.raw_decode(script[key_start + len(key_marker):])
    except json.JSONDecodeError:
        return script
    after_key = key_start + len(key_marker) + key_consumed
    return (prefix + json.dumps(fixtures, ensure_ascii=False) + key_marker
            + json.dumps(namespace, ensure_ascii=False) + script[after_key:])


def _replace_main_content(old_html: str, new_html: str) -> str:
    old_match = re.search(r"(<main\b[^>]*>)(.*?)(</main>)", old_html, re.I | re.S)
    new_match = re.search(r"(<main\b[^>]*>)(.*?)(</main>)", new_html, re.I | re.S)
    if not old_match or not new_match:
        return new_html
    return new_html[:new_match.start(2)] + old_match.group(2) + new_html[new_match.end(2):]


def _react_pages(source: str) -> tuple[list[dict] | None, tuple[int, int] | None]:
    start = source.find("const pages=")
    if start < 0:
        return None, None
    value_start = start + len("const pages=")
    try:
        pages, consumed = json.JSONDecoder().raw_decode(source[value_start:])
    except json.JSONDecodeError:
        return None, None
    return (pages, (value_start, value_start + consumed)) if isinstance(pages, list) else (None, None)


def merge_version_artifacts(previous: dict[str, str], current: dict[str, str], *,
                            previous_routes: list[str], technology: str,
                            fixtures: dict, namespace: str) -> dict[str, str]:
    """Extend a prior export with this version's screens and shared state."""
    if not previous:
        result = dict(current)
        result["mock-data.json"] = json.dumps(fixtures, indent=2, ensure_ascii=False)
        script_path = "app.js" if technology == "HTML" else "src/main.jsx"
        if script_path in result:
            result[script_path] = _merge_runtime_fixtures(result[script_path], fixtures, namespace)
        return result

    result = {**previous, **current}
    try:
        old_registry = json.loads(previous.get("pages.json", "{}"))
        new_registry = json.loads(current.get("pages.json", "{}"))
    except (TypeError, json.JSONDecodeError):
        old_registry, new_registry = {}, {}
    prior_paths = {page.get("route"): page.get("path") for page in old_registry.get("pages", [])}
    if technology == "HTML":
        for route in previous_routes:
            path = prior_paths.get(route)
            if path and path in previous and path in current:
                result[path] = _replace_main_content(previous[path], current[path])
        result["styles.css"] = "\n/* Previous-version design and route styles */\n" + previous.get("styles.css", "") + "\n/* Current-version design and route styles */\n" + current.get("styles.css", "")
        result["app.js"] = merge_screen_markers(previous.get("app.js", ""), current.get("app.js", ""))
        try:
            bindings = json.loads(previous.get("screen-bindings.json", "{}"))
            bindings.update(json.loads(current.get("screen-bindings.json", "{}")))
            result["screen-bindings.json"] = json.dumps(bindings, indent=2)
        except (TypeError, json.JSONDecodeError):
            pass
    else:
        old_source, new_source = previous.get("src/main.jsx", ""), current.get("src/main.jsx", "")
        old_pages, _ = _react_pages(old_source)
        new_pages, new_span = _react_pages(new_source)
        if old_pages is not None and new_pages is not None and new_span:
            old_by_route = {page.get("route"): page for page in old_pages}
            for page in new_pages:
                if page.get("route") in previous_routes and page.get("route") in old_by_route:
                    page["content"] = old_by_route[page["route"]].get("content", page.get("content", ""))
            start, end = new_span
            new_source = new_source[:start] + json.dumps(new_pages, ensure_ascii=False) + new_source[end:]
        result["src/main.jsx"] = merge_screen_markers(old_source, new_source)
        result["styles.css"] = "\n/* Previous-version design and route styles */\n" + previous.get("styles.css", "") + "\n/* Current-version design and route styles */\n" + current.get("styles.css", "")

    try:
        old_fixtures = json.loads(previous.get("mock-data.json", "{}"))
    except (TypeError, json.JSONDecodeError):
        old_fixtures = {}
    merged_fixtures = combine_mock_data(old_fixtures, fixtures)
    result["mock-data.json"] = json.dumps(merged_fixtures, indent=2, ensure_ascii=False)
    script_path = "app.js" if technology == "HTML" else "src/main.jsx"
    if script_path in result:
        result[script_path] = _merge_runtime_fixtures(result[script_path], merged_fixtures, namespace)

    # Retain dependency and attribution evidence across the cumulative export.
    for name in ("cdn-dependencies.json", "asset-search-report.json", "asset-attributions.json"):
        if name in previous and name in current:
            try:
                old_report, new_report = json.loads(previous[name]), json.loads(current[name])
                for key in ("stylesheets", "scripts", "assets", "results"):
                    if isinstance(old_report.get(key), list) and isinstance(new_report.get(key), list):
                        seen = {json.dumps(item, sort_keys=True) for item in new_report[key]}
                        new_report[key].extend(item for item in old_report[key] if json.dumps(item, sort_keys=True) not in seen)
                result[name] = json.dumps(new_report, indent=2, ensure_ascii=False)
            except (TypeError, json.JSONDecodeError, AttributeError):
                pass
    dependencies = result.get("cdn-dependencies.json")
    if dependencies:
        try:
            report = json.loads(dependencies)
            links = "".join('<link rel="stylesheet" href="' + _escape_html(url) + '" crossorigin="anonymous">'
                            for url in report.get("stylesheets", []))
            scripts = "".join('<script src="' + _escape_html(url) + '" crossorigin="anonymous"></script>'
                               for url in report.get("scripts", []))
            targets = [name for name in result if name.endswith(".html")] if technology == "HTML" else ["index.html"]
            for target in targets:
                source = result.get(target, "")
                additions = ""
                for tag in re.findall(r"<link\b[^>]*>|<script\b[^>]*></script>", links + scripts, re.I):
                    url_match = re.search(r"(?:href|src)=[\"'](https://[^\"']+)", tag, re.I)
                    if url_match and url_match.group(1) not in source:
                        additions += tag
                closing = re.search(r"</head\s*>", source, re.I)
                if additions and closing:
                    result[target] = source[:closing.start()] + additions + source[closing.start():]
        except (TypeError, json.JSONDecodeError, AttributeError):
            pass
    return result


def apply_pending_route_states(files: dict[str, str], *, contract: dict, plan: dict,
                               version_plan: dict, version_index: int, technology: str) -> dict[str, str]:
    """Make not-yet-generated routes explicit and keep preview lists to delivered screens."""
    current_scope = plan.get("version_scope", {})
    available = set(current_scope.get("available_routes", []))
    available.update(current_scope.get("routes", []))
    route_to_version = {route: version.get("number") for version in version_plan.get("versions", [])
                        for route in version.get("routes", [])}
    registry = []
    by_route = {screen.get("route"): screen for screen in contract.get("screens", [])}
    for screen in contract.get("screens", []):
        route = screen.get("route")
        registry.append({"title": screen.get("title", route), "route": route, "path": screen.get("path"),
                         "audience": screen.get("audience", "public"), "generated": route in available,
                         "release_version": route_to_version.get(route)})
        if route in available:
            continue
        target_version = route_to_version.get(route, version_index + 2)
        entry_route = version_plan.get("entry_route") or "/"
        entry_page = by_route.get(entry_route, {})
        home_href = "#" + entry_route if technology == "REACT" else entry_page.get("path", "index.html")
        markup = ('<section class="release-pending" aria-labelledby="release-pending-title">'
                  '<span class="release-pending-kicker">PLANNED SCREEN · VERSION ' + str(target_version) + '</span>'
                  '<h1 id="release-pending-title">' + _escape_html(screen.get("title", "This screen")) + '</h1>'
                  '<p>This SRS screen is planned for a later version. The page will be added when that version is generated.</p>'
                  '<a href="' + home_href + '">Return to the available screens</a></section>')
        if technology == "HTML":
            path = screen.get("path")
            if path and path in files:
                files[path] = _replace_main_markup(files[path], markup)
        else:
            pages, span = _react_pages(files.get("src/main.jsx", ""))
            if pages is not None and span:
                for page in pages:
                    if page.get("route") == route:
                        page["content"] = markup
                start, end = span
                source = files["src/main.jsx"]
                files["src/main.jsx"] = source[:start] + json.dumps(pages, ensure_ascii=False) + source[end:]
    files["pages.json"] = json.dumps({"technology": technology, "pages": registry,
                                       "version_scope": {"available_routes": sorted(available),
                                                         "planned_routes": [r for r in route_to_version if r not in available]}},
                                      indent=2, ensure_ascii=False)
    files["styles.css"] = files.get("styles.css", "") + '\n.release-pending{max-width:720px;margin:clamp(32px,8vw,96px) auto;padding:clamp(28px,5vw,56px);background:var(--surface,#fff);border:1px solid var(--soft,#e3e7ed);border-radius:18px;box-shadow:0 18px 48px rgba(20,35,50,.08)}.release-pending-kicker{font-size:.75rem;letter-spacing:.12em;font-weight:700;color:var(--primary)}.release-pending h1{margin:14px 0}.release-pending p{color:var(--muted);line-height:1.65}.release-pending a{display:inline-flex;margin-top:12px;padding:11px 16px;border-radius:8px;background:var(--primary);color:var(--surface);text-decoration:none}@media(prefers-reduced-motion:reduce){.release-pending *{scroll-behavior:auto}}'
    return files


def _replace_main_markup(html_source: str, markup: str) -> str:
    match = re.search(r"(<main\b[^>]*>)(.*?)(</main>)", html_source, re.I | re.S)
    if not match:
        return html_source
    return html_source[:match.start(2)] + markup + html_source[match.end(2):]


def _escape_html(value: object) -> str:
    import html
    return html.escape(str(value or "Screen"), quote=False)
