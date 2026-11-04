import pytest

from app.services.navigation_planning import fallback_navigation_plan, validate_navigation_plan
from app.services.generation import _primary_navigation_pages
from app.services.contract_generation import screen_generation_context, missing_journey_links, complete_journey_links
from app.services.generation import generate_project


def _screens():
    return [
        {"title": "Movie Discovery", "route": "/", "audience": "public", "controls": ["View Details"]},
        {"title": "Movie Details", "route": "/movie-details", "audience": "public", "controls": ["Book Tickets"]},
        {"title": "Showtime Selection", "route": "/showtimes", "audience": "public", "controls": ["Choose Seats"]},
        {"title": "Seat Selection", "route": "/seats", "audience": "public", "controls": ["Continue to Checkout"]},
        {"title": "Booking History", "route": "/bookings", "audience": "public", "controls": ["View Booking"]},
        {"title": "Operations Dashboard", "route": "/operations", "audience": "staff", "controls": []},
    ]


def test_fallback_navigation_excludes_task_steps_and_staff_routes():
    result = fallback_navigation_plan(_screens())
    routes = [item["route"] for item in result["primary_navigation"]]
    assert "/" in routes
    assert "/movie-details" not in routes
    assert "/showtimes" not in routes
    assert "/seats" not in routes
    assert "/operations" not in routes


def test_navigation_plan_requires_exact_routes_titles_and_controls():
    screens = _screens()
    valid = {
        "primary_navigation": [{"route": "/", "label": "Movie Discovery"},
                               {"route": "/bookings", "label": "Booking History"}],
        "journeys": [{"source_route": "/", "target_route": "/movie-details",
                      "action_label": "View Details", "purpose": "Open a selected movie", "context_fields": []},
                     {"source_route": "/movie-details", "target_route": "/showtimes",
                      "action_label": "Book Tickets", "purpose": "Choose a show", "context_fields": []},
                     {"source_route": "/showtimes", "target_route": "/seats",
                      "action_label": "Choose Seats", "purpose": "Choose seats for a show", "context_fields": []},
                     {"source_route": "/seats", "target_route": "/bookings",
                      "action_label": "Continue to Checkout", "purpose": "Complete the planned booking task", "context_fields": []}],
        "secondary_navigation": [],
    }
    assert validate_navigation_plan(valid, screens)["source"] == "planner"
    with pytest.raises(ValueError, match="planned routes"):
        validate_navigation_plan({**valid, "journeys": [{**valid["journeys"][0], "target_route": "/invented"}]}, screens)
    with pytest.raises(ValueError, match="exactly match"):
        validate_navigation_plan({**valid, "journeys": [{**valid["journeys"][0], "action_label": "Continue"}]}, screens)
    with pytest.raises(ValueError, match="unconnected routes"):
        validate_navigation_plan({**valid, "journeys": valid["journeys"][:1]}, screens)


def test_shared_navigation_uses_plan_and_omits_unselected_routes():
    pages = [{"title": s["title"], "route": s["route"], "path": s["route"].strip("/") + ".html" or "index.html"}
             for s in _screens()]
    planned = {"primary_navigation": [{"route": "/", "label": "Movie Discovery"},
                                       {"route": "/bookings", "label": "Booking History"}]}
    primary, overflow = _primary_navigation_pages(pages, planned)
    assert [p["route"] for p in primary] == ["/", "/bookings"]
    assert overflow == []


def test_generic_fallback_links_primary_tasks_only_from_home():
    pages = [{"title": "Movie Discovery", "route": "/", "path": "index.html"},
             {"title": "Movie Catalogue", "route": "/movies", "path": "movies.html"},
             {"title": "Movie Details", "route": "/movie-details", "path": "movie-details.html"},
             {"title": "Seat Selection", "route": "/seats", "path": "seats.html"}]
    plan = {"project_name": "Movie", "page_manifest": pages, "ui_technology": "HTML",
            "navigation_plan": {"primary_navigation": [{"route": "/", "label": "Movie Discovery"},
                                                        {"route": "/movies", "label": "Movie Catalogue"}]}}
    files = generate_project("", "STANDARD", plan)
    assert 'href="movies.html"' in files["index.html"]
    assert 'href="movie-details.html"' not in files["index.html"]
    assert 'href="seats.html"' not in files["index.html"]
    assert 'href="movie-details.html"' not in files["movie-details.html"]


def test_route_context_contains_only_its_task_actions():
    screen = _screens()[0]
    plan = {"page_manifest": [], "navigation_plan": {
        "primary_navigation": [{"route": "/", "label": "Movie Discovery"}],
        "journeys": [{"source_route": "/", "target_route": "/movie-details",
                      "action_label": "View Details", "purpose": "Open movie", "context_fields": []},
                     {"source_route": "/movie-details", "target_route": "/showtimes",
                      "action_label": "Book Tickets", "purpose": "Choose show", "context_fields": []}],
    }}
    context = screen_generation_context(screen, plan, {"requirements": []}, {})
    assert [edge["action_label"] for edge in context["navigation"]["outgoing_task_actions"]] == ["View Details"]
    assert context["navigation"]["instruction"].startswith("Global navigation contains major destinations only")


def test_planned_task_actions_need_real_links_to_the_target():
    screen = {"route": "/", "controls": ["View Details"]}
    plan = {"ui_technology": "HTML", "page_manifest": [{"route": "/details", "path": "details.html"}],
            "navigation_plan": {"journeys": [{"source_route": "/", "target_route": "/details",
                                                 "action_label": "View Details", "context_fields": []}]}}
    assert missing_journey_links('<a href="details.html?movie=1">View Details</a>', screen, plan, "HTML") == []
    assert missing_journey_links('<button>View Details</button>', screen, plan, "HTML") == plan["navigation_plan"]["journeys"]
    assert missing_journey_links('<a href="#/details">View Details</a>', screen, plan, "REACT") == []


def test_missing_task_action_gets_a_visible_contextual_link():
    screen = {"route": "/", "controls": ["View Details"]}
    plan = {"ui_technology": "HTML", "page_manifest": [{"route": "/details", "path": "details.html"}],
            "navigation_plan": {"journeys": [{"source_route": "/", "target_route": "/details",
                                                 "action_label": "View Details", "context_fields": []}]}}
    markup, javascript, stylesheet, repaired = complete_journey_links(
        "<main><h1>Movies</h1></main>", "", "", screen, plan, "HTML")
    assert repaired == [{"action": "View Details", "target": "/details", "kind": "link-added"}]
    assert '<a class="journey-action" href="details.html">View Details</a>' in markup
    assert "nav.journey-actions" in stylesheet
    assert missing_journey_links(markup, screen, plan, "HTML") == []


def test_matching_task_button_gets_a_working_route_binding():
    screen = {"route": "/", "controls": ["View Details"]}
    plan = {"ui_technology": "REACT", "page_manifest": [{"route": "/details", "path": "details.html"}],
            "navigation_plan": {"journeys": [{"source_route": "/", "target_route": "/details",
                                                 "action_label": "View Details", "context_fields": []}]}}
    markup, javascript, stylesheet, repaired = complete_journey_links(
        '<main><button type="button">View Details</button></main>', "", "", screen, plan, "REACT")
    assert 'data-journey-target="#/details"' in markup
    assert 'location.hash="#/details"' in javascript
    assert repaired[0]["kind"] == "button-bound"
    assert missing_journey_links(markup, screen, plan, "REACT") == []


def test_matching_task_anchor_is_corrected_to_the_planned_destination():
    screen = {"route": "/", "controls": ["View Details"]}
    plan = {"ui_technology": "HTML", "page_manifest": [{"route": "/details", "path": "details.html"}],
            "navigation_plan": {"journeys": [{"source_route": "/", "target_route": "/details",
                                                 "action_label": "View Details", "context_fields": []}]}}
    markup, _, _, repaired = complete_journey_links(
        '<a href="wrong.html">View Details</a>', "", "", screen, plan, "HTML")
    assert 'href="details.html"' in markup
    assert repaired[0]["kind"] == "link-target-fixed"
    assert missing_journey_links(markup, screen, plan, "HTML") == []


def test_navigation_planner_is_visible_before_prompt_and_screen_workers():
    from app.services.simple_poc import task_graph
    specification = {"mode": "STANDARD", "fingerprint": "fixture",
                     "screens": [{"title": "Movie Discovery", "route": "/", "requirement_ids": ["REQ-1"]}],
                     "navigation_plan": {"source": "planner", "primary_navigation": [{"route": "/", "label": "Movie Discovery"}], "journeys": []},
                     "agent_prompts": {"route_prompts": {"/": {}}}}
    graph = task_graph(specification)
    tasks = graph["tasks"]
    nav = next(task for task in tasks if task["capability"] == "navigation-planning")
    prompts = next(task for task in tasks if task["capability"] == "prompt-building")
    screen = next(task for task in tasks if task["capability"] == "screen-implementation")
    assert nav["parent_agent"] == "planner"
    assert nav["status"] == "ACCEPTED"
    assert nav["id"] in prompts["depends_on"]
    assert "prompt-build" in screen["depends_on"]
