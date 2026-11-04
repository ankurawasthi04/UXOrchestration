"""Find a small set of openly licensed, SRS-relevant images for Standard UI runs."""
from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import re
import socket
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

API = 'https://api.openverse.org/v1/images/'
COMMONS_API = 'https://commons.wikimedia.org/w/api.php'
WIKIDATA_API = 'https://www.wikidata.org/w/api.php'
LICENSES = {'cc0', 'pdm', 'by'}
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_ASSETS = 12
MAX_ROUTE_IMAGE_SEARCHES = 5
MAX_COLLECTION_IMAGES = 3
COLLECTION_TERMS = re.compile(
    r"\b(list|listing|catalog|catalogue|collection|gallery|results|browse|discover|"
    r"cards|featured|popular|trending|now showing|upcoming|currently showing)\b", re.I,
)
GENERIC = {
    'home','homepage','page','screen','portal','website','application','app','system','platform',
    'dashboard','information','management','user','users','service','services','online','public',
    'government','ministry','department','organisation','organization','policy','privacy','terms',
    'contact','help','support','feedback','about','login','register','profile','search','results',
    'details','form','view','list','data','content','general','module','section','and','for','the',
    'body','navigation','menu','header','footer','hero','banner','filter','filters','control','controls',
    'overview','introduction','landing','primary','secondary','field','fields','required','optional',
    'with','from','into','your','their','this','that','can','will','should','must','shall'
}


def _queries(plan: dict) -> list[str]:
    """Build a search query only from public-facing page/section labels, not raw SRS text."""
    screens = plan.get('screen_contract', {}).get('screens', [])
    labels=[]
    for screen in screens:
        if screen.get('route') != '/':
            continue
        labels.append(str(screen.get('title','')))
        labels.extend(str(item) for item in screen.get('sections',[])[:8])
    if not labels:
        labels.extend(str(page.get('title','')) for page in plan.get('page_manifest',[])[:8])
    project_name=str(plan.get('project_name') or '')
    if project_name:
        labels.insert(0,project_name)
    counts={};order=[]
    for label in labels:
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}",label.casefold()):
            if word not in GENERIC:
                if word not in counts:order.append(word)
                counts[word]=counts.get(word,0)+1
    terms=sorted(order,key=lambda word:(-counts[word],order.index(word)))[:4]
    if not terms:
        return []
    topic=' '.join(terms)
    domain_queries=(
        (r'\b(movie|cinema|film|ticket|entertainment|streaming)\b','cinema audience theatre'),
        (r'\b(health|hospital|clinic|patient|medical)\b','healthcare clinician patient'),
        (r'\b(education|student|school|scholarship|learning)\b','students campus learning'),
        (r'\b(travel|tourism|hotel|destination|booking)\b','travel destination landscape'),
        (r'\b(farmer|agriculture|crop|rural)\b','farmer agriculture fields'),
        (r'\b(bank|finance|payment|investment|insurance)\b','finance banking payment'),
    )
    for pattern,query in domain_queries:
        if re.search(pattern,topic,re.I):
            return [query]
    return [topic]


def _route_asset_queries(plan: dict) -> list[tuple[str,str]]:
    """Find a bounded set of page-specific visual topics from public screen labels."""
    screens=plan.get('screen_contract',{}).get('screens',[])
    if not screens:
        return [(route,query) for route,query in zip(('/',),_queries(plan))]
    selected=[]
    for screen in screens:
        route=str(screen.get('route') or '')
        if not route:continue
        title=str(screen.get('title',''))
        labels=[title,*[str(value) for value in screen.get('sections',[])[:8]]]
        content=' '.join(labels)
        if route!='/' and re.search(r'\b(policy|privacy|terms|copyright|sitemap|contact|help|support|login|sign.?in|profile|account|feedback|form)\b',content,re.I):
            continue
        query=next(iter(_queries({'screen_contract':{'screens':[{'route':'/','title':title,'sections':labels}]}})), '')
        if query and (route=='/' or re.search(r'\b(browse|discover|catalog|catalogue|list|detail|movie|film|cinema|show|product|service|course|destination|property|event|gallery|collection|search|result|scheme|program)\b',content,re.I)):
            selected.append((route,query))
        if len(selected)>=MAX_ROUTE_IMAGE_SEARCHES:break
    return selected


def _relevant_record(item: dict, query: str) -> bool:
    """Reject search results whose visible metadata has no connection to the requested topic."""
    words={word.casefold() for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}",query) if word.casefold() not in GENERIC}
    if not words:
        return False
    aliases={'cinema':{'movie','film','theatre','theater','screening'},'audience':{'viewer','spectator','cinemagoer'},
        'theatre':{'theater','cinema','stage'},'students':{'student','education','school','learner'},
        'campus':{'college','university','school'},'learning':{'education','training','classroom'},
        'healthcare':{'health','hospital','clinic','medical','patient'},'clinician':{'doctor','nurse','physician'},
        'travel':{'tourism','tourist','journey','destination'},'destination':{'travel','tourism','landscape'},
        'farmer':{'agriculture','farm','crop','rural'},'finance':{'bank','banking','payment','money'},
        'banking':{'bank','finance','payment'},'payment':{'transaction','finance','bank'}}
    accepted=set(words)
    for word in words:accepted.update(aliases.get(word,()))
    metadata=' '.join(str(item.get(key,'')) for key in ('title','description','attribution','creator'))
    metadata+=' '+' '.join(str(tag.get('name','') if isinstance(tag,dict) else tag) for tag in item.get('tags',[]) or [])
    haystack={word.casefold() for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}",metadata)}
    threshold=2 if len(words)>=4 else 1
    return len(accepted & haystack)>=threshold


def _public_https_url(url: str) -> str:
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Only credential-free HTTPS media URLs are allowed')
    try:
        addresses=socket.getaddrinfo(parsed.hostname,parsed.port or 443,type=socket.SOCK_STREAM)
    except OSError as error:
        raise ValueError('Media host could not be resolved') from error
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError('Media host must resolve only to public IP addresses')
    return url


def _safe_external_link(value: object) -> bool:
    if not isinstance(value,str): return False
    parsed=urlsplit(value)
    return parsed.scheme=='https' and bool(parsed.hostname) and not parsed.username and not parsed.password


def _download_image(url: str) -> tuple[bytes,str]:
    current=url
    headers={'User-Agent':'UXOrchestration/1.0 (Standard UI asset discovery; contact: support@example.invalid)'}
    for _ in range(4):
        _public_https_url(current)
        with httpx.stream('GET',current,headers=headers,timeout=12,follow_redirects=False) as response:
            if response.status_code in (301,302,303,307,308):
                location=response.headers.get('location')
                if not location: raise ValueError('Media redirect omitted its destination')
                current=urljoin(current,location)
                continue
            response.raise_for_status()
            content_type=response.headers.get('content-type','').split(';',1)[0].strip().lower()
            if content_type not in ('image/jpeg','image/png','image/webp'):
                raise ValueError('Unsupported image content type')
            length=response.headers.get('content-length')
            if length and int(length)>MAX_IMAGE_BYTES: raise ValueError('Image exceeds download limit')
            data=bytearray()
            for chunk in response.iter_bytes(64*1024):
                data.extend(chunk)
                if len(data)>MAX_IMAGE_BYTES: raise ValueError('Image exceeds download limit')
            raw=bytes(data)
            valid=(content_type=='image/jpeg' and raw.startswith(b'\xff\xd8\xff')) or \
                  (content_type=='image/png' and raw.startswith(b'\x89PNG\r\n\x1a\n')) or \
                  (content_type=='image/webp' and len(raw)>12 and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP')
            if not valid: raise ValueError('Downloaded bytes do not match an allowed image format')
            return raw,content_type
    raise ValueError('Too many media redirects')


def _valid_record(item: dict, category: str) -> bool:
    license_id=str(item.get('license','')).casefold()
    if license_id not in LICENSES or not _safe_external_link(item.get('foreign_landing_url')) or not _safe_external_link(item.get('url')) or not _safe_external_link(item.get('license_url')):
        return False
    if category=='photograph':
        try:
            width,height=int(item.get('width') or 0),int(item.get('height') or 0)
        except (ValueError,TypeError):
            return False
        return width>=700 and height>=350 and width/max(height,1)>=1.25
    return True


def _commons_record(page: dict) -> dict | None:
    info=(page.get('imageinfo') or [{}])[0]
    meta=info.get('extmetadata') or {}
    plain=lambda key:html.unescape(re.sub(r'<[^>]*>','',str((meta.get(key) or {}).get('value','')))).strip()
    license_name=plain('LicenseShortName')
    license_key=license_name.casefold()
    if any(term in license_key for term in ('share-alike','share alike','noncommercial','non-commercial','no derivatives','no-derivatives')):
        return None
    if 'public domain' in license_key:license_id='pdm'
    elif 'cc0' in license_key:license_id='cc0'
    elif 'creative commons attribution' in license_key or re.match(r'cc by(?:\s|$)',license_key):license_id='by'
    else:return None
    title=str(page.get('title') or 'Wikimedia Commons image')
    creator=plain('Artist') or 'Wikimedia Commons contributor'
    return {'title':plain('ImageDescription') or title.removeprefix('File:'),'license':license_id,
        'license_version':license_name,'license_url':plain('LicenseUrl'),
        'foreign_landing_url':'https://commons.wikimedia.org/wiki/'+title.replace(' ','_'),
        'url':info.get('thumburl') or info.get('url'),'creator':creator,'creator_url':None,
        'attribution':plain('Attribution') or creator or title,
        'width':info.get('thumbwidth') or info.get('width'),'height':info.get('thumbheight') or info.get('height'),
        'provider':'Wikimedia Commons'}


def _commons_records(query: str, request) -> list[dict]:
    """Normalize openly licensed Wikimedia Commons search results to Openverse's shape."""
    response=request(COMMONS_API,params={
        'action':'query','generator':'search','gsrsearch':'filetype:bitmap '+query,
        'gsrnamespace':6,'gsrlimit':10,'prop':'imageinfo','iiprop':'url|extmetadata',
        'iiurlwidth':1600,'format':'json','formatversion':2,
    },headers={'User-Agent':'UXOrchestration/1.0 (Standard UI asset discovery)'},timeout=12,
        follow_redirects=False)
    response.raise_for_status()
    return [record for page in response.json().get('query',{}).get('pages',[])
            if (record:=_commons_record(page))]


def _verified_organization_logo(organization: str, request) -> dict | None:
    """Use a Commons logo only for an exact Wikidata name with an official site and logo claim."""
    search=request(WIKIDATA_API,params={'action':'wbsearchentities','search':organization,'language':'en',
        'format':'json','limit':8},headers={'User-Agent':'UXOrchestration/1.0 (Standard UI asset discovery)'},
        timeout=12,follow_redirects=False)
    search.raise_for_status()
    entities=[row for row in search.json().get('search',[]) if str(row.get('label','')).strip().casefold()==organization.strip().casefold()]
    for entity in entities:
        entity_id=entity.get('id')
        if not re.fullmatch(r'Q\d+',str(entity_id or '')):continue
        detail=request(WIKIDATA_API,params={'action':'wbgetentities','ids':entity_id,'props':'claims','format':'json'},
            headers={'User-Agent':'UXOrchestration/1.0 (Standard UI asset discovery)'},timeout=12,follow_redirects=False)
        detail.raise_for_status()
        claims=detail.json().get('entities',{}).get(entity_id,{}).get('claims',{})
        logo_claims=claims.get('P154',[])
        official_sites=claims.get('P856',[])
        if not logo_claims or not official_sites:continue
        website=next((str(row.get('mainsnak',{}).get('datavalue',{}).get('value','')) for row in official_sites
                      if _safe_external_link(str(row.get('mainsnak',{}).get('datavalue',{}).get('value','')))),None)
        filename=next((str(row.get('mainsnak',{}).get('datavalue',{}).get('value','')) for row in logo_claims
                       if row.get('mainsnak',{}).get('datavalue',{}).get('value')),None)
        if not website or not filename:continue
        commons=request(COMMONS_API,params={'action':'query','titles':'File:'+filename,'prop':'imageinfo',
            'iiprop':'url|extmetadata','iiurlwidth':512,'format':'json','formatversion':2},
            headers={'User-Agent':'UXOrchestration/1.0 (Standard UI asset discovery)'},timeout=12,follow_redirects=False)
        commons.raise_for_status()
        pages=commons.json().get('query',{}).get('pages',[])
        record=_commons_record(pages[0]) if pages else None
        if record and _safe_external_link(record.get('foreign_landing_url')) and _safe_external_link(record.get('url')) and _safe_external_link(record.get('license_url')):
            record['title']=organization+' logo'
            record['official_website']=website
            return record
    return None


def discover_standard_assets(plan: dict, workspace: Path, run_id: str,
                             existing: list[dict] | None = None,
                             progress=None,
                             request=httpx.get) -> tuple[list[dict],dict]:
    """Download at most one hero photo and one illustration; failures never fail UI generation."""
    selected=[dict(asset) for asset in (existing or [])]
    report={'provider':'Openverse with Wikimedia Commons and Wikidata identity lookup','status':'SKIPPED','queries':[],'selected':[],'rejected':[],
            'limits':{'max_images':MAX_ASSETS,'max_bytes_each':MAX_IMAGE_BYTES,
                      'allowed_licenses':sorted(LICENSES)},
            'identity_policy':'An organization logo is sourced only for an exact identified organization with a Wikidata logo claim and official website; emblems are never substituted.'}
    organization=(plan.get('identity') or {}).get('department') or (plan.get('identity') or {}).get('ministry')
    needs_logo=bool(organization and not any(asset.get('category')=='logo' for asset in selected))
    has_visual=any(asset.get('category') in ('banner','illustration','photograph') for asset in selected)
    screen_routes=[str(s.get('route')) for s in plan.get('screen_contract',{}).get('screens',[]) if s.get('route')]
    screens=(plan.get('screen_contract') or {}).get('screens',[])
    has_collection=any(
        COLLECTION_TERMS.search(' '.join([str(screen.get('title','')),*[str(x) for x in screen.get('sections',[])]]))
        for screen in screens if isinstance(screen,dict)
    )
    # A supplied hero is a brand/content asset to preserve, not a reason to
    # skip supporting imagery for a page that visibly presents collections.
    if has_visual and not needs_logo and not has_collection and len(screen_routes)<=1:
        report['status']='PROJECT_ASSET_PRESENT'
        report['note']='A project-supplied visual is already available; automatic image discovery was skipped.'
        return selected,report
    route_queries=_route_asset_queries(plan)
    queries=[{'route':route,'query':query} for route,query in route_queries]
    report['queries']=queries
    if not route_queries and not needs_logo:
        report['status']='NO_RELEVANT_SEARCH_TERMS'
        return selected,report
    root=(workspace/run_id/'external-assets').resolve()
    root.mkdir(parents=True,exist_ok=True)

    if needs_logo:
        if progress:progress('Looking for the exact organization logo from a verified identity record')
        try:
            item=_verified_organization_logo(str(organization),request)
            if item:
                data,content_type=_download_image(item['url'])
                extension={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp'}[content_type]
                digest=hashlib.sha256(data).hexdigest()
                name='standard-logo-'+digest[:16]+extension
                (root/name).write_bytes(data)
                asset={'filename':name,'name':str(item.get('title') or organization+' logo')[:240],
                    'category':'logo','role':'standard-logo','path':'assets/external/'+name,
                    'object_key':(Path(run_id)/'external-assets'/name).as_posix(),
                    'content_type':content_type,'checksum':digest,'origin':'wikimedia-commons',
                    'source_provider':'Wikimedia Commons + Wikidata','source_url':item['foreign_landing_url'],
                    'official_website':item['official_website'],'download_url':item['url'],
                    'creator':str(item.get('creator') or 'Wikimedia Commons contributor')[:240],
                    'license':item['license'],'license_version':item['license_version'],
                    'license_url':item['license_url'],'attribution':str(item.get('attribution') or '')[:1000],
                    'suggested_alt':str(organization)+' logo'}
                selected.append(asset)
                report['selected'].append({k:asset.get(k) for k in
                    ('filename','category','role','path','source_provider','source_url','official_website','creator','license','license_version','license_url','attribution')})
        except Exception as error:
            report['rejected'].append({'category':'logo','provider':'Wikimedia Commons + Wikidata',
                                       'reason':'Verified identity lookup unavailable: '+str(error)[:180]})

    searches=[]
    selected_routes={str(asset.get('route')) for asset in selected if asset.get('route')}
    for route,topic in route_queries:
        screen=next((item for item in screens if isinstance(item,dict) and str(item.get('route'))==route),{})
        labels=' '.join([str(screen.get('title','')),*[str(x) for x in screen.get('sections',[])]] )
        collection=bool(COLLECTION_TERMS.search(labels))
        route_has_asset=route in selected_routes
        if route=='/' and has_visual:
            # Preserve the chosen hero while finding a small, varied pool for
            # repeated content cards when this route contains a collection.
            if collection:
                searches.append(('photograph',topic,route,'standard-content-visual'))
            continue
        if route_has_asset:
            if collection:
                searches.append(('photograph',topic,route,'standard-content-visual'))
            continue
        searches.append(('photograph',topic,route,'standard-hero' if route=='/' else 'standard-route-visual'))
        if route=='/':searches.append(('illustration',topic+' illustration',route,'standard-illustration'))
        if collection:
            searches.append(('photograph',topic,route,'standard-content-visual'))

    def try_results(results,category,query,route,role,max_results=1):
        added=0
        for item in results:
            if not isinstance(item,dict) or not _valid_record(item,category):
                continue
            if not _relevant_record(item,query):
                report['rejected'].append({'title':str(item.get('title') or '')[:120],
                    'reason':'Image metadata did not match the SRS-derived visual topic.'})
                continue
            try:
                data,content_type=_download_image(item['url'])
            except Exception as error:
                report['rejected'].append({'title':str(item.get('title',''))[:120],
                                           'reason':'Asset download rejected: '+str(error)[:180]})
                continue
            extension={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp'}[content_type]
            digest=hashlib.sha256(data).hexdigest()
            if any(asset.get('checksum')==digest for asset in selected):
                continue
            name=('standard-photo-' if category=='photograph' else 'standard-illustration-')+digest[:16]+extension
            (root/name).write_bytes(data)
            path='assets/external/'+name
            if role=='standard-route-visual':role='standard-route-visual-'+re.sub(r'[^a-z0-9]+','-',route.strip('/').lower()).strip('-')[:48]
            provider=str(item.get('provider') or 'Openverse')
            origin='wikimedia-commons' if provider=='Wikimedia Commons' else 'openverse'
            asset={'filename':name,'name':str(item.get('title') or role)[:240],
                'category':'banner' if category=='photograph' else 'illustration','role':role,
                'route':route,
                'path':path,'object_key':(Path(run_id)/'external-assets'/name).as_posix(),
                'content_type':content_type,'checksum':digest,'origin':origin,
                'source_provider':provider,
                'source_url':str(item.get('foreign_landing_url')),
                'download_url':str(item.get('url')),'creator':str(item.get('creator') or 'Unknown creator')[:240],
                'creator_url':item.get('creator_url') if _safe_external_link(item.get('creator_url')) else None,'license':str(item.get('license')),
                'license_version':str(item.get('license_version') or ''),
                'license_url':str(item.get('license_url') or ''),
                'attribution':str(item.get('attribution') or '')[:1000],
                'width':item.get('width'),'height':item.get('height'),
                'suggested_alt':str(item.get('title') or 'Illustrative image')[:240]}
            selected.append(asset);report['selected'].append({k:asset.get(k) for k in
                ('filename','category','role','path','source_provider','source_url','creator','creator_url','license','license_version','license_url','attribution','width','height')})
            added+=1
            if added>=max_results:
                break
        return added

    for category,query,route,role in searches:
        if len(report['selected'])>=MAX_ASSETS: break
        if progress:progress('Searching public image libraries for a relevant '+category+' to enrich the Standard UI')
        try:
            response=request(API,params={'q':query,'license':','.join(sorted(LICENSES)),
                'page_size':10,'category':category,'mature':'false',
                **({'aspect_ratio':'wide'} if category=='photograph' else {})},
                headers={'User-Agent':'UXOrchestration/1.0 (Standard UI asset discovery)'},timeout=12,
                follow_redirects=False)
            response.raise_for_status()
            results=response.json().get('results',[])
        except Exception as error:
            report['rejected'].append({'category':category,'reason':'Search unavailable: '+str(error)[:180]})
            results=[]
        max_results=MAX_COLLECTION_IMAGES if role=='standard-content-visual' else 1
        added=try_results(results,category,query,route,role,max_results=max_results) if results else 0
        if added<max_results:
            try:
                commons_results=_commons_records(query,request)
            except Exception as error:
                report['rejected'].append({'category':category,'provider':'Wikimedia Commons',
                                           'reason':'Fallback search unavailable: '+str(error)[:180]})
            else:
                try_results(commons_results,category,query,route,role,max_results=max_results-added)
    report['status']='ASSETS_SELECTED' if report['selected'] else 'NO_USABLE_ASSETS'
    if not report['selected']:
        report['note']='No suitable rights-cleared internet assets could be retrieved. Standard UI will use built-in icons and abstract artwork; retry with network access or supply approved assets.'
    return selected,report


def attribution_report(assets: list[dict]) -> dict:
    return {'assets':[{'filename':a.get('filename'),'path':a.get('path'),'title':a.get('name'),
        'category':a.get('category'),'role':a.get('role'),'route':a.get('route'),'provider':a.get('source_provider'),'official_website':a.get('official_website'),
        'creator':a.get('creator'),'creator_url':a.get('creator_url'),'source_url':a.get('source_url'),
        'license':a.get('license'),'license_version':a.get('license_version'),
        'license_url':a.get('license_url'),'attribution':a.get('attribution'),
        'review_note':'Openverse metadata is provided by its sources and requires human rights/context review.'}
        for a in assets if a.get('origin') in ('openverse','wikimedia-commons')]}
