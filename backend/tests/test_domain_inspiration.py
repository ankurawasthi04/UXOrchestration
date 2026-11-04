from contextlib import contextmanager
from types import SimpleNamespace

from app.services import domain_inspiration as inspiration


def test_domain_terms_come_from_screen_labels_not_project_identity():
    plan={'project_name':'Confidential Product','screen_contract':{'public_title':'Confidential Product','screens':[
        {'title':'Movie Discovery','sections':['Search movies','Showtimes near you']},
        {'title':'Cinema and showtime browse','sections':['Cinema list','Showtime selection']},
    ]}}
    terms=inspiration._terms(plan)
    assert 'movie' in terms and 'cinema' in terms
    assert 'confidential' not in terms and 'product' not in terms


def test_domain_research_terms_adapt_to_unrelated_srs_domains():
    for screen in (
        {'title':'Course Catalogue','sections':['Browse courses','Enrolment status']},
        {'title':'Patient Appointments','sections':['Book appointment','Care history']},
    ):
        terms=inspiration._terms({'screen_contract':{'screens':[screen]}})
        assert terms and all(len(term)>2 for term in terms)
    course_terms=inspiration._terms({'screen_contract':{'screens':[{'title':'Course Catalogue','sections':['Browse courses','Enrolment status']} ]}})
    assert 'course' in course_terms and 'movie' not in course_terms


def test_bing_parser_extracts_distinct_reference_urls_only():
    parser=inspiration._BingResults()
    parser.feed('''<ul><li class="b_algo"><h2><a href="https://one.example/">One</a></h2><p>snippet</p></li>
    <li class="b_algo"><h2><a href="https://two.example/">Two</a></h2></li></ul>''')
    assert [item['url'] for item in parser.items]==['https://one.example/','https://two.example/']


def test_collect_inspiration_records_structural_patterns_and_limits_sources(monkeypatch):
    monkeypatch.setattr(inspiration,'_public_https_url',lambda value:value)
    search_html=''.join(
        f'<li class="b_algo"><h2><a href="https://site{i}.example/">Secret page title {i}</a></h2><p>Secret snippet</p></li>'
        for i in range(6))
    def search(url,**kwargs):
        return SimpleNamespace(text=search_html,raise_for_status=lambda:None)

    class StreamResponse:
        status_code=200
        headers={'content-type':'text/html; charset=utf-8'}
        encoding='utf-8'
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def raise_for_status(self):return None
        def iter_bytes(self):
            yield b'<header><nav></nav></header><main><section class="hero-carousel"><h1>Do not pass page copy</h1><div class="movie-card-grid"></div></section></main><footer></footer>'

    def stream(method,url,**kwargs):
        assert method=='GET' and kwargs['follow_redirects'] is False
        return StreamResponse()

    plan={'project_name':'Confidential Product','screen_contract':{'screens':[{'title':'Movie discovery','sections':['Search movies','Cinema showtimes']} ]}}
    report=inspiration.collect_domain_inspiration(plan,'STANDARD',request=search,streamer=stream)
    assert report['status']=='COMPLETE'
    assert len(report['sites'])==inspiration.MAX_SITES
    assert report['sites'][0]['structure']['nav']==1
    assert {'featured_intro','repeated_item_layout'} <= set(report['sites'][0]['patterns'])
    assert 'Confidential' not in report['search_query']
    assert 'Secret page title' not in str(report) and 'Secret snippet' not in str(report)


def test_search_failure_is_non_blocking():
    def unavailable(*args,**kwargs):raise OSError('search offline')
    report=inspiration.collect_domain_inspiration(
        {'screen_contract':{'screens':[{'title':'Course catalogue','sections':['Browse courses']}]}},
        'DBIM',request=unavailable)
    assert report['status']=='UNAVAILABLE'
    assert report['sites']==[]
    assert 'DBIM/GIGW rules take precedence' in report['authority']
