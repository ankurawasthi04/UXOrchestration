"""Collect bounded, non-normative structural inspiration from peer websites."""
from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import base64
import ipaddress
import re
import socket
from urllib.parse import parse_qs, urlsplit, urlunsplit

import httpx


SEARCH_URL = 'https://www.bing.com/search'
MAX_SITES = 3
MAX_PAGE_BYTES = 1_000_000
TIMEOUT_SECONDS = 8
STOP_WORDS = set('''a an and are as at be by can for from how in into is it of on or the this to with website web app application system platform online interface design discovery browse selection list detail details page screen route task status success error action form'''.split())
PATTERNS = {
    'featured_intro': re.compile(r'hero|banner|masthead|featured|carousel|slider', re.I),
    'search_and_discovery': re.compile(r'search|filter|facet|discover|browse|sort', re.I),
    'repeated_item_layout': re.compile(r'card|tile|grid|listing|result|catalog|collection', re.I),
    'stepwise_task_flow': re.compile(r'checkout|booking|step|wizard|progress|payment', re.I),
    'trust_and_reviews': re.compile(r'review|rating|testimonial|trust|verified', re.I),
    'account_and_history': re.compile(r'account|profile|history|booking|reservation', re.I),
    'editorial_content': re.compile(r'article|news|story|editorial|publication', re.I),
    'support_and_contact': re.compile(r'support|help|contact|faq|assistance', re.I),
}
SEARCH_HOSTS = {'bing.com', 'www.bing.com', 'google.com', 'www.google.com'}


class _BingResults(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.current = None
        self.result_depth = 0
        self.anchor = False
        self.paragraph = False
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get('class', '').split()
        if tag == 'li' and self.current is None and 'b_algo' in classes:
            self.current = {'url': '', 'title': '', 'snippet': ''}
            self.result_depth = 1
        elif self.current is not None and tag == 'li':
            self.result_depth += 1
        if self.current is None:
            return
        if tag == 'h2':
            self.capture = 'title'
        elif tag == 'a' and self.capture == 'title':
            self.current['url'] = attrs.get('href', '')
            self.anchor = True
        elif tag == 'p' and not self.current['snippet']:
            self.capture = 'snippet'
            self.paragraph = True

    def handle_endtag(self, tag):
        if self.current is None:
            return
        if tag == 'a':
            self.anchor = False
        if tag == 'p':
            self.paragraph = False
            if self.capture == 'snippet':
                self.capture = None
        if tag == 'h2' and self.capture == 'title':
            self.capture = None
        if tag == 'li':
            self.result_depth -= 1
            if self.result_depth <= 0:
                if self.current.get('url'):
                    self.items.append(self.current)
                self.current = None

    def handle_data(self, data):
        if self.current is None or self.capture not in ('title', 'snippet'):
            return
        key = self.capture
        self.current[key] = (self.current[key] + ' ' + data).strip()[:500]


class _PageSignals(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = Counter()
        self.pattern_hits = set()
        self.in_title = False
        self.title = ''

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags[tag] += 1
        if tag == 'title':
            self.in_title = True
        clues = ' '.join(str(attrs.get(name, '')) for name in ('class', 'id', 'role', 'aria-label', 'data-testid'))
        for name, pattern in PATTERNS.items():
            if pattern.search(clues):
                self.pattern_hits.add(name)

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False

    def handle_data(self, data):
        if self.in_title and len(self.title) < 240:
            self.title = (self.title + ' ' + data).strip()[:240]


def _terms(plan: dict) -> list[str]:
    contract = plan.get('screen_contract') or {}
    screens = contract.get('screens') or []
    weighted = Counter()
    for screen in screens[:24]:
        title = str(screen.get('title') or '')
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", title.casefold()):
            if word not in STOP_WORDS:
                weighted[word] += 4
        for label in (screen.get('sections') or [])[:6]:
            for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", str(label).casefold()):
                if word not in STOP_WORDS:
                    weighted[word] += 1
    return [word for word, _ in weighted.most_common(6)]


def _public_https_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Only public HTTPS pages are eligible for inspection')
    if parsed.port not in (None, 443):
        raise ValueError('Non-standard HTTPS ports are not eligible for inspection')
    try:
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    except OSError as error:
        raise ValueError('Reference host could not be resolved') from error
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError('Reference host must resolve only to public IP addresses')
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or '/', parsed.query, ''))


def _unwrap_bing_url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.hostname or '').casefold() not in ('www.bing.com', 'bing.com') or parsed.path != '/ck/a':
        return value
    wrapped = parse_qs(parsed.query).get('u', [''])[0]
    if not wrapped.startswith('a1'):
        return value
    try:
        encoded = wrapped[2:]
        encoded += '=' * (-len(encoded) % 4)
        decoded = base64.urlsafe_b64decode(encoded).decode('utf-8')
        return decoded if decoded.startswith('https://') else value
    except (ValueError, UnicodeDecodeError):
        return value


def _search(query: str, request=httpx.get) -> list[dict]:
    response = request(SEARCH_URL, params={'q': query, 'count': 12},
                       headers={'User-Agent': 'Mozilla/5.0 UXOrchestration domain inspiration'},
                       timeout=TIMEOUT_SECONDS, follow_redirects=False)
    response.raise_for_status()
    parser = _BingResults()
    parser.feed(response.text[:2_000_000])
    results = []
    hosts = set()
    for item in parser.items:
        try:
            url = _public_https_url(_unwrap_bing_url(item['url']))
        except (ValueError, OSError):
            continue
        host = (urlsplit(url).hostname or '').casefold()
        if host in SEARCH_HOSTS or any(host == blocked or host.endswith('.' + blocked) for blocked in SEARCH_HOSTS):
            continue
        if host in hosts:
            continue
        hosts.add(host)
        results.append({'url': url, 'host': host})
        if len(results) == MAX_SITES:
            break
    return results


def _inspect(url: str, streamer=httpx.stream) -> dict:
    safe_url = _public_https_url(url)
    with streamer('GET', safe_url, headers={'User-Agent': 'Mozilla/5.0 UXOrchestration domain inspiration'},
                  timeout=TIMEOUT_SECONDS, follow_redirects=False) as response:
        if response.status_code in (301, 302, 303, 307, 308):
            raise ValueError('Reference page redirected; the destination was not followed')
        response.raise_for_status()
        content_type = response.headers.get('content-type', '').split(';', 1)[0].casefold()
        if content_type not in ('text/html', 'application/xhtml+xml'):
            raise ValueError('Reference is not an HTML page')
        chunks = []
        total = 0
        for chunk in response.iter_bytes():
            total += len(chunk)
            if total > MAX_PAGE_BYTES:
                break
            chunks.append(chunk)
        body = b''.join(chunks).decode(response.encoding or 'utf-8', errors='replace')
    signals = _PageSignals()
    signals.feed(body)
    tags = {name: signals.tags[name] for name in ('header', 'nav', 'main', 'footer', 'section', 'form', 'button', 'input', 'img', 'h1', 'h2')}
    return {'host': urlsplit(safe_url).hostname, 'url': safe_url,
            'structure': tags, 'patterns': sorted(signals.pattern_hits)}


def collect_domain_inspiration(plan: dict, mode: str, progress=None, request=httpx.get, streamer=httpx.stream) -> dict:
    """Research up to three related websites using only SRS task labels."""
    terms = _terms(plan)
    report = {'version': 1, 'status': 'SKIPPED', 'mode': mode,
              'authority': 'Advisory design inspiration only. The SRS defines behavior and content; DBIM/GIGW rules take precedence in DBIM mode.',
              'query_terms': terms, 'sites': [], 'common_patterns': [], 'limitations': [],
              'use_policy': ['Use observed structures as optional layout inspiration only.',
                             'Do not copy page text, branding, visual assets, links, prices, claims, or product rules.',
                             'Do not add a screen or feature unless the SRS requires it.',
                             'Use only approved project assets; observed identity and colors are not approved inputs.']}
    if not terms:
        report['status'] = 'NO_DOMAIN_TERMS'
        report['limitations'].append('No public-facing screen labels were available to form a domain query.')
        return report
    query = ' '.join(terms) + ' website'
    report['search_query'] = query
    if progress:
        progress('Searching for public websites in the SRS domain')
    try:
        candidates = _search(query, request)
    except Exception as error:
        report['status'] = 'UNAVAILABLE'
        report['limitations'].append('Public website search was unavailable: ' + str(error)[:180])
        return report
    for index, candidate in enumerate(candidates, start=1):
        if progress:
            progress(f'Inspecting peer website {index} of {len(candidates)}')
        try:
            report['sites'].append(_inspect(candidate['url'], streamer))
        except Exception as error:
            report['limitations'].append(candidate['host'] + ': ' + str(error)[:140])
    counts = Counter(pattern for site in report['sites'] for pattern in site['patterns'])
    report['common_patterns'] = [{'pattern': name, 'sites_observed': count}
                                 for name, count in counts.most_common(8)]
    report['status'] = 'COMPLETE' if report['sites'] else 'NO_ACCESSIBLE_SITES'
    if report['sites']:
        report['limitations'].append('Structural metadata only; no reference page was copied or used as a visual/compliance authority.')
    return report
