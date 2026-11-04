"""Plan concise global navigation and source-backed task transitions."""
import re


_FLOW_TERMS = re.compile(
    r"(?:^|[ /_-])(?:detail|details|showtime|showtimes|seat|seats|checkout|payment|"
    r"confirmation|receipt|success|result|processing|verification|verify|review|"
    r"edit|create|new|submit|cancel|refund|recovery|reset|step|wizard)(?:$|[ /_-])",
    re.I,
)


def fallback_navigation_plan(screens):
    """Keep the menu focused; retain every screen and leave flow steps contextual."""
    screens = [s for s in screens if isinstance(s, dict) and s.get("route")]
    by_route = {s["route"]: s for s in screens}
    candidates = [s for s in screens if s.get("audience", "public") != "staff"
                  and not _FLOW_TERMS.search(str(s.get("route", "")) + " " + str(s.get("title", "")))
                  and (s["route"] == "/" or s["route"].strip("/").count("/") == 0)]
    # The root remains a clear way back to the product's main entry point.
    if "/" in by_route and by_route["/"] not in candidates:
        candidates.insert(0, by_route["/"])
    candidates = list(dict.fromkeys(s["route"] for s in candidates))[:6]
    secondary = [s["route"] for s in screens if s.get("audience", "public") != "staff"
                 and s["route"] not in candidates]
    return {
        "version": 1,
        "primary_navigation": [{"route": route, "label": by_route[route]["title"]}
                               for route in candidates],
        "secondary_navigation": [{"route": route, "label": by_route[route]["title"]}
                                 for route in secondary],
        "journeys": [],
        "source": "fallback",
        "note": "Global navigation contains major destinations. Task-step links are generated from explicit source-planned actions.",
    }


def validate_navigation_plan(result, screens):
    """Reject invented routes or actions before using the planner output."""
    if not isinstance(result, dict):
        raise ValueError("Return a navigation plan object")
    by_route = {s["route"]: s for s in screens if isinstance(s, dict) and s.get("route")}
    nav = result.get("primary_navigation")
    journeys = result.get("journeys")
    if not isinstance(nav, list) or not isinstance(journeys, list):
        raise ValueError("Navigation plan needs primary_navigation and journeys lists")
    if len(nav) > 8:
        raise ValueError("Global navigation must stay concise (eight destinations maximum)")
    seen = set()
    for item in nav:
        if not isinstance(item, dict) or item.get("route") not in by_route:
            raise ValueError("Global navigation can use only planned routes")
        if by_route[item["route"]].get("audience", "public") == "staff":
            raise ValueError("Staff screens must not be exposed in the public global navigation")
        if item["route"] in seen:
            raise ValueError("Duplicate global navigation route")
        seen.add(item["route"])
        if item.get("label") != by_route[item["route"]].get("title"):
            raise ValueError("Use the exact planned screen title as a navigation label")
    if "/" in by_route and "/" not in seen:
        raise ValueError("Keep the planned root route in global navigation")
    secondary = result.get("secondary_navigation", [])
    if not isinstance(secondary, list):
        raise ValueError("secondary_navigation must be a list")
    for item in secondary:
        if not isinstance(item, dict) or item.get("route") not in by_route:
            raise ValueError("Secondary navigation can use only planned routes")
        if by_route[item["route"]].get("audience", "public") == "staff":
            raise ValueError("Staff screens must not be exposed in public navigation")
        if item["route"] in seen:
            raise ValueError("A route cannot appear in both primary and secondary navigation")
        if item.get("label") != by_route[item["route"]].get("title"):
            raise ValueError("Use the exact planned screen title as a secondary navigation label")
        seen.add(item["route"])
    seen_edges = set()
    adjacency = {}
    for edge in journeys:
        if not isinstance(edge, dict):
            raise ValueError("Every journey edge must be an object")
        source, target, action = edge.get("source_route"), edge.get("target_route"), edge.get("action_label")
        if source not in by_route or target not in by_route or source == target:
            raise ValueError("Journey edges must connect two distinct planned routes")
        controls = by_route[source].get("controls", [])
        if not isinstance(action, str) or action not in controls:
            raise ValueError("Journey action must exactly match a planned source-screen control")
        key = (source, target, action)
        if key in seen_edges:
            raise ValueError("Duplicate journey edge")
        seen_edges.add(key)
        adjacency.setdefault(source, set()).add(target)
        if source in seen and target in seen and edge.get("context_fields"):
            raise ValueError("Stateful task steps should remain contextual, not duplicate global menu entries")
        if not isinstance(edge.get("purpose", ""), str):
            raise ValueError("Journey purpose must be text")
    reachable = set(seen)
    frontier = list(seen)
    while frontier:
        for route in adjacency.get(frontier.pop(), set()):
            if route not in reachable:
                reachable.add(route)
                frontier.append(route)
    stranded = [route for route, screen in by_route.items()
                if screen.get("audience", "public") != "staff" and route not in reachable]
    if stranded:
        raise ValueError("Every public screen must be reachable from primary navigation through planned task actions; unconnected routes: " + ", ".join(stranded[:12]))
    result["version"] = 1
    result["source"] = "planner"
    return result


def plan_navigation(screens, configuration, cache_root, usage, progress=None):
    """Use one bounded route-planning request; generation proceeds on safe fallback."""
    fallback = fallback_navigation_plan(screens)
    if not configuration:
        return fallback
    from app.services.production_pipeline import checked_request
    inventory = [{key: screen.get(key, []) for key in ("route", "title", "audience", "controls", "interactions", "requirement_ids")}
                 for screen in screens]

    def validate(result):
        validate_navigation_plan(result, screens)

    try:
        planned = checked_request(configuration, "navigation-planning", {
            "screens": inventory,
            "principles": [
                "Keep the global menu to the main product areas and primary destinations.",
                "Connect sequential task screens with their source-planned action, such as a details action leading to a booking step.",
                "Do not put transactional or record-specific steps in the global menu when they belong to another task screen.",
                "Use only the exact planned routes and exact control labels. Do not invent routes, controls, requirements or screen content.",
            "Every public screen must be reachable from a primary destination, through a planned task action or an explicit secondary destination. Preserve every planned screen.",
                "Use context_fields only when the source screen has those exact planned fields and the next step needs their values.",
            ],
            "output_contract": 'Return {"primary_navigation":[{"route":"exact planned route","label":"exact planned title"}],"journeys":[{"source_route":"exact route","target_route":"exact route","action_label":"exact control label from source screen","purpose":"short reason grounded in planned task","context_fields":[]}],"secondary_navigation":[{"route":"planned route","label":"exact planned title"}]}. Keep secondary_navigation empty when journeys already connect those screens.'
        }, validate, cache_root, usage, progress)
        return planned
    except Exception as error:
        if progress:
            progress("Navigation planning used safe fallback; screen generation continues: " + str(error)[:180])
        fallback["note"] = "The route map request did not validate; use the focused menu and preserve screens. " + str(error)[:180]
        return fallback

