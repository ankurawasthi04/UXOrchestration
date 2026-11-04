from app.services.contract_generation import bind_screen_navigation

PAGES=[{'route':'/','path':'index.html'},{'route':'/records/detail','path':'record.html'}]


def test_react_submission_navigation_stays_in_app_and_keeps_record_query():
    assert bind_screen_navigation("window.location.href='/records/detail?id=R-1';",'REACT',PAGES)=='window.location.hash="/records/detail?id=R-1";'


def test_html_navigation_uses_manifest_file_without_leaving_preview_root():
    assert bind_screen_navigation("location.href='/';",'HTML',PAGES)=='location.href="index.html";'


def test_external_and_unknown_destinations_are_not_reinterpreted():
    code="location.href='https://example.org/'; location.href='/unknown';"
    assert bind_screen_navigation(code,'REACT',PAGES)==code
