import json

from app.services.versioning import (
    apply_pending_route_states,
    apply_release_scope,
    create_version_plan,
    make_version_readme,
    merge_version_artifacts,
)


def _screen(route, title, audience="public", ids=None, interactions=None):
    name = title
    return {
        "route": route, "path": "index.html" if route == "/" else route.strip("/") + ".html",
        "title": title, "audience": audience, "requirement_ids": ids or [],
        "sections": [name + " section"], "fields": [], "controls": [],
        "interactions": interactions or [], "states": [],
    }


def test_release_slices_keep_each_route_and_requirement_once():
    screens = [
        _screen("/", "Discover", ids=["FR-01"]),
        _screen("/details", "Details", ids=["FR-02"]),
        _screen("/checkout", "Checkout", ids=["FR-03"]),
        _screen("/admin", "Admin", "staff", ids=["FR-04"]),
    ]
    contract = {"screens": screens, "navigation_plan": {"journeys": [
        {"source_route": "/", "target_route": "/details"},
        {"source_route": "/details", "target_route": "/checkout"},
    ]}}
    plan = create_version_plan(contract, capacity=4)
    flattened = [route for version in plan["versions"] for route in version["routes"]]
    assert flattened == ["/", "/details", "/checkout", "/admin"]
    assert len(flattened) == len(set(flattened))
    assert set(plan["requirement_ids"]) == {"FR-01", "FR-02", "FR-03", "FR-04"}
    assert plan["versions"][0]["routes"] == ["/", "/details"]


def test_large_release_plan_is_capped_at_seven_versions():
    screens = [
        _screen("/" if index == 0 else f"/public-{index}", f"Public {index}", ids=[f"FR-P-{index}"])
        for index in range(20)
    ] + [
        _screen(f"/staff-{index}", f"Staff {index}", "staff", ids=[f"FR-S-{index}"])
        for index in range(10)
    ]
    contract = {"screens": screens, "navigation_plan": {"journeys": []}}

    plan = create_version_plan(contract)

    assert len(plan["versions"]) == 7
    assert plan["selected_version_count"] == len(plan["versions"])
    flattened = [route for version in plan["versions"] for route in version["routes"]]
    assert len(flattened) == len(screens)
    assert set(flattened) == {screen["route"] for screen in screens}
    assert all(len({"staff" if route.startswith("/staff-") else "public" for route in version["routes"]}) == 1
               for version in plan["versions"])
    assert len(plan["versions"][0]["routes"]) > 1


def test_default_release_plan_selects_seven_for_high_complexity_srs():
    screens = []
    for index in range(30):
        screen = _screen("/" if index == 0 else f"/task-{index}", f"Task {index}")
        screen["fields"] = [f"field-{field}" for field in range(18)]
        screen["controls"] = [f"control-{control}" for control in range(18)]
        screen["interactions"] = [f"interaction-{interaction}" for interaction in range(40)]
        screens.append(screen)
    plan = create_version_plan({"screens": screens, "navigation_plan": {"journeys": []}})
    assert len(plan["versions"]) == 7


def test_up_to_five_screens_are_generated_in_one_run():
    for count in range(1, 6):
        screens = [_screen("/" if index == 0 else f"/s-{index}", f"S {index}",
                           "staff" if index == count - 1 and count > 2 else "public") for index in range(count)]
        plan = create_version_plan({"screens": screens, "navigation_plan": {"journeys": []}})
        assert len(plan["versions"]) == 1
        assert plan["versions"][0]["remaining_routes_after"] == []


def test_versions_carry_at_least_three_screens_and_v1_has_main_destinations():
    for count, expected in ((6, 2), (8, 2), (12, 3), (20, 5), (40, 7)):
        screens = [_screen("/" if index == 0 else f"/s-{index}", f"S {index}") for index in range(count)]
        primary = [{"route": f"/s-{index}", "label": f"S {index}"} for index in (count - 1, count - 2)]
        plan = create_version_plan({"screens": screens, "navigation_plan": {"journeys": [], "primary_navigation": primary}})
        assert len(plan["versions"]) == expected
        assert all(len(version["routes"]) >= 3 for version in plan["versions"])
        assert {"/", f"/s-{count - 1}", f"/s-{count - 2}"} <= set(plan["versions"][0]["routes"])
        flattened = [route for version in plan["versions"] for route in version["routes"]]
        assert sorted(flattened) == sorted(screen["route"] for screen in screens)


def test_release_scope_keeps_full_route_registry_and_filters_navigation():
    contract = {"screens": [_screen("/", "Home"), _screen("/next", "Next")],
                "navigation_plan": {"primary_navigation": [{"route": "/", "label": "Home"}, {"route": "/next", "label": "Next"}],
                                    "secondary_navigation": [], "journeys": [{"source_route": "/", "target_route": "/next"}]}}
    plan = {"screen_contract": contract, "page_manifest": contract["screens"], "navigation_plan": contract["navigation_plan"]}
    versioning = {"plan": create_version_plan(contract, capacity=2), "master_contract": contract,
                  "version_index": 0, "completed_routes": []}
    scoped = apply_release_scope(plan, versioning, 0)
    assert [item["route"] for item in scoped["screen_contract"]["screens"]] == ["/"]
    assert {item["route"] for item in scoped["page_manifest"]} == {"/", "/next"}
    assert [item["route"] for item in scoped["navigation_plan"]["primary_navigation"]] == ["/"]
    assert scoped["version_scope"]["deferred_routes"] == ["/next"]


def test_pending_routes_are_marked_and_hidden_from_preview_manifest():
    screens = [_screen("/", "Home", ids=["FR-01"]), _screen("/next", "Next page", ids=["FR-02"])]
    plan = create_version_plan({"screens": screens, "navigation_plan": {"journeys": []}}, capacity=2)
    files = {
        "index.html": "<html><main id=\"main\"><h1>Home generated</h1></main></html>",
        "next.html": "<html><main id=\"main\"><h1>Generic placeholder</h1></main></html>",
        "styles.css": "",
    }
    scoped = {"version_scope": {"routes": ["/"], "available_routes": ["/"]}}
    updated = apply_pending_route_states(files, contract={"screens": screens}, plan=scoped,
                                         version_plan=plan, version_index=0, technology="HTML")
    registry = json.loads(updated["pages.json"])
    assert {page["route"] for page in registry["pages"] if page["generated"]} == {"/"}
    assert "PLANNED SCREEN · VERSION 2" in updated["next.html"]
    assert "Generic placeholder" not in updated["next.html"]


def test_html_version_merge_keeps_previous_page_and_behavior():
    previous = {
        "pages.json": json.dumps({"pages": [{"route": "/", "path": "index.html"}]}),
        "index.html": "<html><header>old shell</header><main><h1>Previous home</h1></main><footer>old</footer></html>",
        "about.html": "<html><main><h1>New shell</h1></main></html>",
        "styles.css": ".old{color:red}",
        "app.js": 'window.PortalMock=window.PortalMock?.key==="old"?window.PortalMock:{initial:{"collections":{"old":[]}},key:"old",memory:null,read(){return this.initial},write(data){}};/*SCREEN_START:aaaaaaaaaaaaaaaa*/oldBehavior();/*SCREEN_END:aaaaaaaaaaaaaaaa*/',
        "screen-bindings.json": json.dumps({"/": "aaaaaaaaaaaaaaaa"}),
        "mock-data.json": json.dumps({"collections": {"movies": [{"id": "m1"}]}, "roles": []}),
    }
    current = {
        "pages.json": json.dumps({"pages": [{"route": "/", "path": "index.html"}, {"route": "/about", "path": "about.html"}]}),
        "index.html": "<html><header>new shell</header><main><h1>Current home candidate</h1></main><footer>new</footer></html>",
        "about.html": "<html><header>new shell</header><main><h1>About</h1></main><footer>new</footer></html>",
        "styles.css": ".new{color:blue}",
        "app.js": 'window.PortalMock=window.PortalMock?.key==="new"?window.PortalMock:{initial:{"collections":{"shows":[]}},key:"new",memory:null,read(){return this.initial},write(data){}};/*SCREEN_START:bbbbbbbbbbbbbbbb*/newBehavior();/*SCREEN_END:bbbbbbbbbbbbbbbb*/',
        "screen-bindings.json": json.dumps({"/about": "bbbbbbbbbbbbbbbb"}),
        "mock-data.json": json.dumps({"collections": {"shows": [{"id": "s1"}]}, "roles": []}),
    }
    result = merge_version_artifacts(previous, current, previous_routes=["/"], technology="HTML",
                                     fixtures={"collections": {"movies": [{"id": "m1"}], "shows": [{"id": "s1"}]}, "roles": []},
                                     namespace="portal-new")
    assert "new shell" in result["index.html"] and "Previous home" in result["index.html"]
    assert "oldBehavior()" in result["app.js"] and "newBehavior()" in result["app.js"]
    assert '"movies"' in result["app.js"] and '"shows"' in result["app.js"]
    assert "portal-new" in result["app.js"]
    assert set(json.loads(result["screen-bindings.json"])) == {"/", "/about"}


def test_react_version_merge_carries_screen_body_and_effect_behavior():
    previous_pages = [{"route": "/", "path": "index.html", "title": "Home", "content": "<h1>Earlier home</h1>"}]
    current_pages = [*previous_pages, {"route": "/about", "path": "about.html", "title": "About", "content": "<h1>About current</h1>"}]
    previous = {
        "pages.json": json.dumps({"pages": [{"route": "/", "path": "index.html"}]}),
        "src/main.jsx": 'const pages=' + json.dumps(previous_pages) + ';\nfunction App(){useEffect(()=>{window.PortalMock=window.PortalMock?.key==="old"?window.PortalMock:{initial:{"collections":{"old":[]}},key:"old",memory:null,read(){return this.initial},write(data){}};/*SCREEN_START:aaaaaaaaaaaaaaaa*/oldBehavior();/*SCREEN_END:aaaaaaaaaaaaaaaa*/},[route]);const page=pages[0];}',
        "styles.css": ".old{}", "mock-data.json": json.dumps({"collections": {"old": []}}),
    }
    current = {
        "pages.json": json.dumps({"pages": [{"route": "/", "path": "index.html"}, {"route": "/about", "path": "about.html"}]}),
        "src/main.jsx": 'const pages=' + json.dumps(current_pages) + ';\nfunction App(){useEffect(()=>{window.PortalMock=window.PortalMock?.key==="new"?window.PortalMock:{initial:{"collections":{"new":[]}},key:"new",memory:null,read(){return this.initial},write(data){}};/*SCREEN_START:bbbbbbbbbbbbbbbb*/newBehavior();/*SCREEN_END:bbbbbbbbbbbbbbbb*/},[route]);const page=pages[0];}',
        "styles.css": ".new{}", "mock-data.json": json.dumps({"collections": {"new": []}}),
    }
    result = merge_version_artifacts(previous, current, previous_routes=["/"], technology="REACT",
                                     fixtures={"collections": {"old": [], "new": []}}, namespace="portal-new")
    source = result["src/main.jsx"]
    from app.services.versioning import _react_pages
    pages, _ = _react_pages(source)
    assert pages[0]["content"] == "<h1>Earlier home</h1>"
    assert pages[1]["content"] == "<h1>About current</h1>"
    assert source.index("oldBehavior()") < source.index("},[route]);const page=")
    assert '"portal-new"' in source
    fixtures = json.loads(result["mock-data.json"])
    assert set(fixtures["collections"]) == {"old", "new"}


def test_readme_is_a_detailed_handoff_and_records_review_limits():
    screen = _screen("/", "Home", ids=["FR-01"], interactions=["Search records"])
    row = {"number": 1, "name": "Core user journey", "routes": ["/"], "requirement_ids": ["FR-01"],
           "remaining_routes_after": ["/admin"], "depends_on_routes": []}
    readme = make_version_readme(project_name="Portal", number=1, version=row,
                                 plan={"versions": [row]}, screens=[screen], complete=False,
                                 design_summary="A calm, editorial visual system.",
                                 quality_evidence={"status": "review required", "coverage": "MAPPED", "journeys": "NOT_CHECKED", "visual": "1 route reviewed", "findings": "1 finding"},
                                 assumptions=[{"message": "Use mock data for external service calls."}],
                                 source_fingerprint="abc123")
    assert "Remaining routes for later versions: `/admin`" in readme
    assert "Use mock data for external service calls." in readme
    assert "NOT_CHECKED" in readme and "1 finding" in readme
    assert "A calm, editorial visual system." in readme


def test_dbim_sites_are_generated_in_a_single_version():
    screens = [_screen("/" if index == 0 else f"/s-{index}", f"S {index}", "staff" if index > 15 else "public") for index in range(20)]
    plan = create_version_plan({"screens": screens, "navigation_plan": {"journeys": []}}, single_version=True)
    assert len(plan["versions"]) == 1 and len(plan["versions"][0]["routes"]) == 20
    assert plan["versions"][0]["remaining_routes_after"] == []
