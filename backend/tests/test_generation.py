from app.models import UIMode
from app.schemas import LLMConfigurationUpdate
from app.services.generation import generate_project
from app.services.llm import decrypt_api_key, encrypt_api_key
from app.services.providers import PROVIDER_BY_ID, PROVIDERS
from app.services.workflow import load_agent_guidance, planning_route, review_route


def test_standard_mode_never_enters_dbim_planning_or_review():
    assert planning_route(UIMode.STANDARD.value) == "standard_plan"
    assert review_route(UIMode.STANDARD.value) == "standard_review"


def test_dbim_content_heading_sizes_are_source_tokens_and_resist_screen_overrides():
    from app.services.contract_generation import dbim_content_typography
    css=dbim_content_typography({'typography':[{'platform':'desktop','scale_type':'Heading 1','size_px':36},
        {'platform':'mobile','scale_type':'Heading 1','size_px':24}]})
    assert 'main h1{font-size:36px!important}' in css
    assert '@media(max-width:700px){main h1{font-size:24px!important}}' in css
    assert dbim_content_typography({}).strip()=='@media(max-width:700px){}'

def test_standard_shell_defines_every_shared_semantic_colour():
    from app.services.contract_generation import undefined_css_variables
    files=generate_project('One page','STANDARD',{'page_manifest':[{'route':'/','path':'index.html','title':'Example'}]})
    assert not undefined_css_variables('p{color:var(--ink);background:var(--surface);border-color:var(--muted)}a{color:var(--primary)}section{background:var(--soft)}',files['styles.css'])
    assert undefined_css_variables('p{color:var(--invented)}','')==['--invented']
    assert not undefined_css_variables('p{color:var(--optional,red)}','')


def test_standard_shell_uses_prompt_builder_theme_tokens_across_every_page():
    theme={'primary':'#5B3FC0','primary_hover':'#4930A5','accent':'#F06A65','canvas':'#F7F5FC',
        'surface':'#FFFFFF','ink':'#25213A','muted':'#6D6880','border':'#E7E2F0','soft':'#F0ECF8',
        'success':'#16836B','warning':'#A96713','error':'#C34352'}
    plan={'project_name':'Ticket studio','page_manifest':[{'route':'/','path':'index.html','title':'Discover'},
        {'route':'/history','path':'history.html','title':'History'}],
        'agent_prompts':{'global_brief':{'visual_system':{'theme_tokens':theme}}}}
    files=generate_project('', 'STANDARD', plan)
    assert '--primary:#5B3FC0' in files['styles.css']
    assert '--accent:#F06A65' in files['styles.css']
    assert 'background:var(--page)' in files['styles.css']
    assert files['styles.css'].count('--primary:#5B3FC0')>=1


def test_standard_shell_has_responsive_shared_navigation_and_grouped_footer():
    pages=[{'route':'/','path':'index.html','title':'Home'},
           {'route':'/services','path':'services.html','title':'Services'},
           {'route':'/help','path':'help.html','title':'Help'},
           {'route':'/privacy','path':'privacy.html','title':'Privacy Policy'}]
    files=generate_project('Portal','STANDARD',{'project_name':'Example Portal','page_manifest':pages})
    home=files['index.html']
    assert 'class="brand-home"' in home and 'Example Portal' in home
    assert 'data-menu' in home and 'aria-controls="primary-navigation"' in home
    assert 'aria-current="page"' in home
    assert 'Help and support' in home and 'Information' in home
    assert 'language-control' not in home and 'data-text=' not in home
    assert '@media(max-width:700px)' in files['styles.css']
    assert 'Escape' in files['app.js'] and "classList.toggle('is-open'" in files['app.js']


def test_standard_navigation_hides_workflow_state_and_staff_routes_but_keeps_pages_generated():
    pages=[{'route':'/','path':'index.html','title':'Discover'},
           {'route':'/catalogue','path':'catalogue.html','title':'Catalogue'},
           {'route':'/help','path':'help.html','title':'Help'},
           {'route':'/checkout','path':'checkout.html','title':'Checkout'},
           {'route':'/status','path':'status.html','title':'Status'},
           {'route':'/internal/review','path':'review.html','title':'Review queue','audience':'staff'}]
    files=generate_project('', 'STANDARD', {'page_manifest':pages})
    home=files['index.html']
    nav=home.split('id="primary-navigation"',1)[1].split('</nav>',1)[0]
    footer=home.split('<footer',1)[1].split('</footer>',1)[0]
    assert 'Catalogue' in nav and 'Help' in nav
    assert 'Checkout' not in nav and 'Status' not in nav and 'Review queue' not in nav
    assert 'Checkout' not in footer and 'Status' not in footer and 'Review queue' not in footer
    assert all(path in files for path in ('checkout.html','status.html','review.html'))


def test_standard_navigation_overflow_is_grouped_without_losing_public_destinations():
    pages=[{'route':'/','path':'index.html','title':'Discover'}]+[
        {'route':'/'+str(i),'path':str(i)+'.html','title':'Section '+str(i)} for i in range(1,10)]
    files=generate_project('', 'STANDARD', {'page_manifest':pages})
    home=files['index.html']
    nav=home.split('id="primary-navigation"',1)[1].split('</nav>',1)[0]
    assert '<summary>More</summary>' in nav
    assert all('href="'+str(i)+'.html"' in nav for i in range(1,10))


def test_dbim_mode_retrieves_rules_before_dbim_planning_and_review():
    assert planning_route(UIMode.DBIM.value) == "retrieve_dbim"
    assert review_route(UIMode.DBIM.value) == "dbim_review"


def test_generated_preview_escapes_requirement_markup():
    files = generate_project("<script>alert(1)</script>", UIMode.STANDARD.value, {"project_name": "Demo"})
    assert "<script>" not in files["index.html"]
    assert "alert(1)" not in files["index.html"]


def test_srs_analysis_returns_editable_standardized_requirements(monkeypatch):
    import json
    from types import SimpleNamespace
    from app.services import llm

    response = {
        "modules": [{"name": "Accounts", "purpose": "Manage users", "functional_requirements": ["FR-001: Users can sign in"], "workflows": ["Sign in"], "data_entities": ["User"]}],
        "user_roles": ["Administrator"],
        "functional_requirements": ["FR-001: Users can sign in"],
        "non_functional_requirements": ["NFR-001: Pages must be responsive"],
        "integrations": [],
        "acceptance_criteria": ["AC-001: Invalid credentials show an error"],
        "security_privacy_accessibility": ["Use accessible form labels"],
        "assumptions": [],
        "open_questions": ["Which identity provider is required?"],
    }
    monkeypatch.setattr(llm, "_provider_request", lambda *_args, **_kwargs: (json.dumps(response), {}))

    result = llm.analyze_srs_with_llm("SRS text", "Current notes", SimpleNamespace())

    assert "## Modules\n### Accounts" in result
    assert "FR-001: Users can sign in" in result
    assert "## Non-functional Requirements" in result
    assert "## Open Questions" in result


def test_asset_classifier_returns_supported_editable_suggestions(monkeypatch):
    import json
    from types import SimpleNamespace
    from app.services import llm

    response = {"assets": [{"index": 0, "category": "font", "reason": "WOFF2 font file"}, {"index": 1, "category": "unknown", "reason": "Unclear"}]}
    monkeypatch.setattr(llm, "_provider_request", lambda *_args, **_kwargs: (json.dumps(response), {}))

    result = llm.classify_assets_with_llm([{"index": 0, "filename": "display.woff2"}, {"index": 1, "filename": "mystery.bin"}], SimpleNamespace())

    assert result == [{"index": 0, "category": "font", "reason": "WOFF2 font file"}, {"index": 1, "category": "other", "reason": "Unclear"}]


def test_llm_api_key_is_encrypted_at_rest(monkeypatch, tmp_path):
    from app.services import llm

    monkeypatch.setattr(llm.settings, "workspace_root", str(tmp_path))
    encrypted = encrypt_api_key("test-secret")
    assert "test-secret" not in encrypted
    assert decrypt_api_key(encrypted) == "test-secret"


def test_llm_endpoint_rejects_embedded_credentials():
    try:
        LLMConfigurationUpdate(api_base_url="https://user:password@example.com/v1", model="sample")
    except ValueError:
        return
    raise AssertionError("Endpoint credentials must not be accepted in URLs")


def test_llm_endpoint_requires_https_for_remote_hosts():
    try:
        LLMConfigurationUpdate(api_base_url="http://provider.example/v1", model="sample")
    except ValueError:
        return
    raise AssertionError("Remote model endpoints must use HTTPS")


def test_provider_catalog_includes_major_native_and_compatible_providers():
    provider_ids = {provider["id"] for provider in PROVIDERS}
    assert {"openai", "eyq-incubator", "google-gemini", "anthropic", "xai", "inception", "custom"} <= provider_ids
    assert PROVIDER_BY_ID["google-gemini"]["protocol"] == "gemini"
    assert PROVIDER_BY_ID["anthropic"]["protocol"] == "anthropic"
    assert PROVIDER_BY_ID["eyq-incubator"]["protocol"] == "eyq"


def test_provider_configuration_accepts_catalog_ids_and_legacy_alias():
    for provider in ("openai", "eyq-incubator", "google-gemini", "anthropic", "xai", "inception", "openai-compatible"):
        value = LLMConfigurationUpdate(provider=provider, api_base_url="https://api.example.com/v1", model="sample")
        assert value.provider in PROVIDER_BY_ID


def test_native_provider_adapters_use_expected_auth_and_routes(monkeypatch):
    from types import SimpleNamespace
    from app.services import llm

    calls = []

    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload
        is_error = False

        def json(self):
            return self.payload

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if "/openai/deployments/" in url:
            return FakeResponse({"choices": [{"message": {"content": "OK"}}]})
        if url.endswith("/messages"):
            return FakeResponse({"content": [{"type": "text", "text": "OK"}]})
        return FakeResponse({"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})

    monkeypatch.setattr(llm, "decrypt_api_key", lambda _value: "unit-test-key")
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    from contextlib import nullcontext
    from app.services.provider_throttle import ProviderGate
    monkeypatch.setattr(ProviderGate,'slot',lambda self,timeout:nullcontext())
    for provider, expected_route, expected_header in (
        ("google-gemini", "/models/gemini-test:generateContent", "x-goog-api-key"),
        ("anthropic", "/messages", "x-api-key"),
        ("azure-openai", "/openai/deployments/gpt-test/chat/completions?api-version=2024-10-21", "api-key"),
        ("eyq-incubator", "/openai/deployments/gpt-test/chat/completions?api-version=2025-01-01-preview", "api-key"),
    ):
        configuration = SimpleNamespace(provider=provider, api_base_url="https://provider.example", model="gpt-test" if provider in {"azure-openai", "eyq-incubator"} else "gemini-test" if provider == "google-gemini" else "claude-test", api_version="2025-01-01-preview" if provider == "eyq-incubator" else "2024-10-21", api_key_encrypted="encrypted")
        llm._provider_request(configuration, [{"role": "user", "content": "Hello"}], 8)
        url, request = calls[-1]
        assert url.endswith(expected_route)
        assert request["headers"][expected_header] == "unit-test-key"


def test_agent_guidance_role_selection_is_mode_specific():
    class FakeQuery:
        def filter(self, *_args):
            return self

        def all(self):
            return []

    class FakeSession:
        def query(self, _model):
            return FakeQuery()

    assert load_agent_guidance(FakeSession(), UIMode.STANDARD.value) == []
    assert load_agent_guidance(FakeSession(), UIMode.DBIM.value) == []


def test_child_agent_guidance_is_loaded_as_parent_role_specialization():
    from types import SimpleNamespace
    from app.models import Agent
    from app.services.workflow import guidance_by_role
    root=SimpleNamespace(id='root',key='master-orchestrator',is_master=True,parent=None,children=[])
    fixed=SimpleNamespace(id='fixed',key='standard-ui',name='Standard UI Agent',is_master=False,parent=root,children=[],enabled=True,
        prompt_versions=[SimpleNamespace(version=1,format='markdown',content='Use the shared visual system.')])
    child=SimpleNamespace(id='child',key='accessibility-specialist',name='Accessibility specialist',is_master=False,parent=fixed,children=[],enabled=True,
        prompt_versions=[SimpleNamespace(version=1,format='markdown',content='Review keyboard and focus behavior.')])
    fixed.children=[child]
    class FakeQuery:
        def filter(self,*_args):return self
        def all(self):return [fixed]
    class FakeSession:
        def query(self,_model):return FakeQuery()
    guidance=load_agent_guidance(FakeSession(),UIMode.STANDARD.value)
    assert any(item.get('profile_of')=='standard-ui' and item['agent_name']==child.name for item in guidance)
    combined=guidance_by_role(guidance)['standard-ui']
    assert fixed.prompt_versions[0].content in combined
    assert child.prompt_versions[0].content in combined


def test_dbim_header_html_and_react_preserve_access_and_navigation():
    for technology in ('HTML','REACT'):
        files = generate_project('Pages: Services, About', 'DBIM', {'project_name':'Information portal','ui_technology':technology})
        markup = files['index.html'] if technology == 'HTML' else files['src/main.jsx']
        script = files['app.js'] if technology == 'HTML' else files['src/main.jsx']
        assert 'current-language' in markup
        assert 'primary-navigation' in markup
        assert 'data-menu' in markup
        assert 'aria-expanded' in markup
        assert "e.key==='Escape'" in script
        assert 'main.focus()' in script
        assert '.utility .current-language{display:inline-block}' in files['styles.css']
    html_files = generate_project('Pages: Services', 'DBIM', {'project_name':'Information portal'})
    from html.parser import HTMLParser
    class HeaderParser(HTMLParser):
        def __init__(self):
            super().__init__(); self.utility_depth = 0; self.search_in_utility = False
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == 'div':
                if attrs.get('class') == 'utility': self.utility_depth = 1
                elif self.utility_depth: self.utility_depth += 1
            if tag == 'form' and 'data-search' in attrs and self.utility_depth: self.search_in_utility = True
        def handle_endtag(self, tag):
            if tag == 'div' and self.utility_depth: self.utility_depth -= 1
    parser=HeaderParser();parser.feed(html_files['index.html'])
    assert not parser.search_in_utility
    assert 'header-search' in html_files['index.html']


def test_language_control_has_icon_contract_and_honest_partial_translation():
    import json
    for technology in ('HTML','REACT'):
        files=generate_project('English and Hindi interface. Pages: Contact', 'DBIM', {'project_name':'Supplied organisation','ui_technology':technology})
        source=files['index.html'] if technology=='HTML' else files['src/main.jsx']
        assert 'data-language' in source and 'language-icon' in source
        assert 'data-language-note' in source
        assert json.loads(files['language-report.json'])['status']=='PARTIAL_TRANSLATION_REVIEW_REQUIRED'
        script=files['app.js'] if technology=='HTML' else files['src/main.jsx']
        assert 'ui_lang' in script and 'document.documentElement.lang=locale' in script
        assert 'Supplied organisation' not in json.dumps(__import__('app.services.ui_language',fromlist=['HINDI_UI']).HINDI_UI)
    standard=generate_project('', 'STANDARD', {'project_name':'Standard site'})
    assert 'language-report.json' not in standard and 'data-language' not in standard['index.html']


def test_unapproved_fixture_content_dates_are_cleared_recursively_but_approved_values_remain():
    from app.services.contract_generation import sanitize_unapproved_content_dates
    fixtures={'collections':{'pages':[
        {'title':'Home','last_updated':'2026-10-22','content':{'reviewDate':'2026-10-21'}},
        {'title':'Policy','lastUpdated':'2025-04-12'},
    ]}}
    corrections=sanitize_unapproved_content_dates(fixtures,'The content was last updated on 2025-04-12.')
    assert len(corrections)==2
    assert fixtures['collections']['pages'][0]['last_updated'] is None
    assert fixtures['collections']['pages'][0]['content']['reviewDate'] is None
    assert fixtures['collections']['pages'][1]['lastUpdated']=='2025-04-12'


def test_content_date_label_is_not_treated_as_an_invented_date_value():
    from app.services.contract_generation import sanitize_unapproved_content_dates
    fixtures={'collections':{'pages':[{'Last updated':None,'reviewDate':'Date unavailable'}]}}
    assert sanitize_unapproved_content_dates(fixtures,'')==[]
