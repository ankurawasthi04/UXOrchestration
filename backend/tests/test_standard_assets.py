import json

from app.services import standard_assets
from app.services.contract_generation import add_external_asset_credits, enforce_standard_home_feature


def test_search_uses_only_short_public_page_labels_not_full_srs():
    plan={'screen_contract':{'source_text':'PRIVATE SECRET SOURCE TEXT', 'screens':[
        {'route':'/','title':'Farmer Support','sections':['Crop guidance','Market access','Contact']},
        {'route':'/account','title':'Personal Account','sections':['Private profile']}]}}
    assert standard_assets._queries(plan)==['farmer agriculture fields']
    assert 'PRIVATE' not in json.dumps(standard_assets._queries(plan))
    assert 'Personal' not in json.dumps(standard_assets._queries(plan))


def test_asset_search_drops_ui_scaffold_words_but_keeps_domain_terms():
    plan={'screen_contract':{'screens':[{'route':'/','title':'Movie Discovery',
        'sections':['Movie List','Search Filters','Movie Details','Body']} ]}}
    query=' '.join(standard_assets._queries(plan))
    assert 'cinema' in query and 'audience' in query
    assert not any(term in query.split() for term in ('body','list','search','filters','details'))


def test_route_asset_queries_include_relevant_content_screens_but_skip_policy_pages():
    plan={'screen_contract':{'screens':[
        {'route':'/','title':'Movie Discovery','sections':['Now showing']},
        {'route':'/movies','title':'Movie Catalogue','sections':['Movie List','Genre']},
        {'route':'/privacy','title':'Privacy Policy','sections':['Contact details']},
    ]}}
    queries=standard_assets._route_asset_queries(plan)
    assert [route for route,_ in queries]==['/','/movies']
    assert all(query for _,query in queries)


def test_only_approved_reusable_license_and_suitable_photo_are_selected():
    assert standard_assets._valid_record({'license':'by','license_url':'https://creativecommons.org/licenses/by/4.0/','foreign_landing_url':'https://source.example/a',
        'url':'https://images.example/a.jpg','width':1200,'height':700},'photograph')
    assert not standard_assets._valid_record({'license':'by-nc','license_url':'https://creativecommons.org/licenses/by-nc/4.0/','foreign_landing_url':'https://source.example/a',
        'url':'https://images.example/a.jpg','width':1200,'height':700},'photograph')
    assert not standard_assets._valid_record({'license':'cc0','license_url':'https://creativecommons.org/publicdomain/zero/1.0/','foreign_landing_url':'https://source.example/a',
        'url':'https://images.example/a.jpg','width':400,'height':200},'photograph')


def test_discovery_downloads_local_assets_and_keeps_license_provenance(monkeypatch,tmp_path):
    class Response:
        def __init__(self,category):self.category=category
        def raise_for_status(self):pass
        def json(self):
            return {'results':[{'title':'Relevant students campus learning '+self.category,'license':'by','license_version':'4.0',
                'license_url':'https://creativecommons.org/licenses/by/4.0/','foreign_landing_url':'https://source.example/item',
                'url':'https://images.example/'+self.category+'.jpg','creator':'Creator','creator_url':'https://source.example/creator',
                'attribution':'Creator CC BY 4.0','width':1200,'height':700,'provider':'Example'}]}
    calls=[]
    def request(url,params,**kwargs):calls.append(params);return Response(params['category'])
    monkeypatch.setattr(standard_assets,'_download_image',lambda url:(b'\xff\xd8\xff'+url.encode(),'image/jpeg'))
    selected,report=standard_assets.discover_standard_assets(
        {'screen_contract':{'screens':[{'route':'/','title':'Education portal','sections':['School access']}]}},
        tmp_path,'run-1',request=request)
    assert len(calls)==2
    assert report['status']=='ASSETS_SELECTED'
    external=[asset for asset in selected if asset.get('origin')=='openverse']
    assert len(external)==2
    assert all((tmp_path/asset['object_key']).is_file() for asset in external)
    assert all(asset['license']=='by' and asset['source_url']=='https://source.example/item' for asset in external)
    assert {asset['category'] for asset in external}=={'banner','illustration'}


def test_discovery_falls_back_to_wikimedia_when_openverse_has_no_usable_images(monkeypatch,tmp_path):
    class Response:
        def __init__(self,commons,query=''):self.commons=commons;self.query=query
        def raise_for_status(self):pass
        def json(self):
            if not self.commons:return {'results':[]}
            return {'query':{'pages':[{'title':'File:Relevant public service.jpg','imageinfo':[{
                    'url':'https://upload.wikimedia.org/'+self.query.replace(' ','_')+'.jpg','thumburl':'https://upload.wikimedia.org/'+self.query.replace(' ','_')+'.jpg',
                'width':1400,'height':800,'thumbwidth':1400,'thumbheight':800,
                'extmetadata':{'LicenseShortName':{'value':'CC BY 4.0'},
                    'LicenseUrl':{'value':'https://creativecommons.org/licenses/by/4.0/'},
                    'Artist':{'value':'Creator'},'ImageDescription':{'value':'Relevant education school access'}}}]}]}}
    calls=[]
    def request(url,params,**kwargs):
        calls.append(url)
        return Response(url==standard_assets.COMMONS_API,params.get('gsrsearch',''))
    monkeypatch.setattr(standard_assets,'_download_image',lambda url:(b'\xff\xd8\xff'+url.encode(),'image/jpeg'))
    selected,report=standard_assets.discover_standard_assets(
        {'screen_contract':{'screens':[{'route':'/','title':'Education services','sections':['School access']}] }},
        tmp_path,'run-commons',request=request)
    commons=[asset for asset in selected if asset.get('origin')=='wikimedia-commons']
    assert len(commons)==2
    assert all(asset['source_provider']=='Wikimedia Commons' for asset in commons)
    assert all((tmp_path/asset['object_key']).is_file() for asset in commons)
    assert calls.count(standard_assets.COMMONS_API)==2
    assert all(row['source_provider']=='Wikimedia Commons' for row in report['selected'])


def test_search_failure_is_non_blocking_and_identity_is_never_web_sourced(tmp_path):
    def unavailable(*_args,**_kwargs):raise OSError('network unavailable')
    selected,report=standard_assets.discover_standard_assets(
        {'screen_contract':{'screens':[{'route':'/','title':'Education portal','sections':['School access']}]}},
        tmp_path,'run-2',request=unavailable)
    assert selected==[]
    assert report['status']=='NO_USABLE_ASSETS'
    assert 'exact identified organization' in report['identity_policy']
    assert 'emblems are never substituted' in report['identity_policy']


def test_project_supplied_visual_prevents_automatic_replacement(tmp_path):
    supplied=[{'filename':'hero.png','category':'banner','path':'assets/hero.png','origin':'project-upload'}]
    selected,report=standard_assets.discover_standard_assets({},tmp_path,'run-3',supplied)
    assert selected==supplied
    assert report['status']=='PROJECT_ASSET_PRESENT'


def test_supplied_hero_does_not_suppress_distinct_collection_images(monkeypatch,tmp_path):
    class Response:
        def raise_for_status(self):pass
        def json(self):
            return {'results':[{'title':'Cinema audience theatre scene '+str(i),'license':'by','license_version':'4.0',
                'license_url':'https://creativecommons.org/licenses/by/4.0/','foreign_landing_url':'https://source.example/item/'+str(i),
                'url':'https://images.example/'+str(i)+'.jpg','creator':'Creator','attribution':'Creator CC BY 4.0',
                'width':1200,'height':700,'provider':'Example'} for i in range(4)]}
    calls=[]
    def request(url,params,**kwargs):calls.append(params);return Response()
    monkeypatch.setattr(standard_assets,'_download_image',lambda url:(b'\xff\xd8\xff'+url.encode(),'image/jpeg'))
    selected,report=standard_assets.discover_standard_assets(
        {'screen_contract':{'screens':[{'route':'/','title':'Movie Discovery','sections':['Movie List','Now showing']}]}},
        tmp_path,'run-collection',[{'filename':'hero.jpg','category':'banner','path':'assets/hero.jpg'}],request=request)
    supporting=[asset for asset in selected if asset.get('role')=='standard-content-visual']
    assert len(supporting)==standard_assets.MAX_COLLECTION_IMAGES
    assert len({asset['checksum'] for asset in supporting})==len(supporting)
    assert len(calls)==1
    assert len(report['selected'])==standard_assets.MAX_COLLECTION_IMAGES


def test_only_exact_named_organization_with_wikidata_logo_claim_gets_web_logo(monkeypatch,tmp_path):
    class Response:
        def __init__(self,data):self.data=data
        def raise_for_status(self):pass
        def json(self):return self.data
    def request(url,params,**kwargs):
        if url==standard_assets.WIKIDATA_API and params['action']=='wbsearchentities':
            return Response({'search':[{'id':'Q123','label':'Ministry of Test Services'}]})
        if url==standard_assets.WIKIDATA_API:
            return Response({'entities':{'Q123':{'claims':{
                'P154':[{'mainsnak':{'datavalue':{'value':'Test Ministry logo.png'}}}],
                'P856':[{'mainsnak':{'datavalue':{'value':'https://ministry.example.gov/'}}}]}}}})
        if url==standard_assets.COMMONS_API and params.get('titles'):
            return Response({'query':{'pages':[{'title':'File:Test Ministry logo.png','imageinfo':[{
                'thumburl':'https://upload.wikimedia.org/logo.png','url':'https://upload.wikimedia.org/logo.png',
                'width':512,'height':256,'thumbwidth':512,'thumbheight':256,
                'extmetadata':{'LicenseShortName':{'value':'Public domain'},
                    'LicenseUrl':{'value':'https://creativecommons.org/publicdomain/mark/1.0/'},
                    'Artist':{'value':'Government of Example'}}}]}]}})
        raise AssertionError('Visual search should be skipped when a project banner is supplied')
    monkeypatch.setattr(standard_assets,'_download_image',lambda _url:(b'\x89PNG\r\n\x1a\nimage','image/png'))
    selected,report=standard_assets.discover_standard_assets(
        {'identity':{'department':'Ministry of Test Services'}},tmp_path,'run-logo',
        [{'filename':'hero.png','category':'banner','path':'assets/hero.png'}],request=request)
    logo=next(asset for asset in selected if asset.get('category')=='logo')
    assert logo['source_provider']=='Wikimedia Commons + Wikidata'
    assert logo['official_website']=='https://ministry.example.gov/'
    assert logo['license']=='pdm'
    assert (tmp_path/logo['object_key']).is_file()
    assert report['selected'][0]['category']=='logo'


def test_standard_feature_uses_supplied_visual_and_inserts_image_credits():
    asset={'filename':'photo.jpg','name':'Community service','category':'banner','role':'standard-hero',
        'path':'assets/external/photo.jpg','origin':'openverse','source_url':'https://source.example/item',
        'creator':'Photographer','creator_url':'https://source.example/creator','license':'by',
        'license_version':'4.0','license_url':'https://creativecommons.org/licenses/by/4.0/'}
    markup=enforce_standard_home_feature('<section class="standard-home-hero"><h1>Welcome</h1><p>Source-backed purpose</p></section>',{'assets':[asset]})
    credited=add_external_asset_credits(markup,[asset])
    assert 'assets/external/photo.jpg' in credited
    assert 'alt=""' in credited
    assert 'Photographer' in credited and 'CC BY 4.0' in credited
    assert credited.count('external-asset-credit')==1


def test_standard_home_has_original_decorative_art_when_no_photo_is_available():
    markup=enforce_standard_home_feature('<h1>Find a service</h1><p>Explore public services</p>',{'assets':[]})
    assert 'standard-home-placeholder' in markup
    assert 'aria-hidden="true"' in markup
    assert '<svg' in markup
    existing=enforce_standard_home_feature('<section class="standard-home-hero"><h1>Welcome</h1><svg aria-hidden="true"></svg></section>',{'assets':[]})
    assert existing.count('standard-home-placeholder')==0


def test_standard_home_repairs_missing_page_heading_and_adds_a_selected_visual():
    asset={'filename':'campus.jpg','name':'Campus learning','category':'banner','path':'assets/campus.jpg'}
    markup=enforce_standard_home_feature('<section><h2>Courses</h2><p>Browse learning options.</p></section>',
        {'assets':[asset]},'Learning portal')
    assert '<h1>Learning portal</h1>' in markup
    assert 'data-ui-role="hero"' in markup
    assert 'src="assets/campus.jpg"' in markup


def test_standard_home_preserves_a_complete_custom_hero_without_nesting_another_grid():
    markup='<section class="hc-hero" data-ui-role="hero"><div class="hc-hero__inner"><div><h1>Find a movie</h1><p>Browse films.</p></div><figure><img src="assets/movie.jpg" alt="Cinema"></figure></div></section>'
    result=enforce_standard_home_feature(markup,{'assets':[{'category':'photograph','path':'assets/movie.jpg'}]})
    assert result.count('standard-home-hero')==0
    assert result.count('hc-hero')==2
    assert result.count('assets/movie.jpg')==1


def test_external_asset_credits_deduplicate_repeated_asset_records_and_existing_credit():
    asset={'path':'assets/external/photo.jpg','origin':'openverse','name':'Photo','creator':'Creator',
        'source_url':'https://source.example/item','creator_url':'https://source.example/creator',
        'license':'by','license_version':'4.0','license_url':'https://creativecommons.org/licenses/by/4.0/'}
    markup='<img src="assets/external/photo.jpg" alt=""><small class="external-asset-credit">Existing credit</small>'
    result=add_external_asset_credits(markup,[asset,dict(asset)])
    assert result.count('external-asset-credit')==1


def test_partial_html_preview_includes_shared_mock_runtime_before_screen_code():
    from app.services.contract_generation import mock_runtime, partial_preview_app_script
    runtime=mock_runtime({'collections':{'cities':[{'city':'Delhi'}]}},'run-123')
    script=partial_preview_app_script(runtime,'window.sharedReady=true;',['window.screenReady=!!window.PortalMock;'])
    assert script.index('window.PortalMock=') < script.index('window.sharedReady=true') < script.index('window.screenReady=')


def test_standard_image_search_rejects_unrelated_subjects():
    assert not standard_assets._relevant_record({'title':'Open sky survey and astronomy dataset'},'cinema audience theatre')
    assert standard_assets._relevant_record({'title':'Cinema audience watching a theatre performance'},'cinema audience theatre')


def test_openverse_assets_are_served_from_the_run_workspace(tmp_path):
    from app.services.visual_assets import asset_source
    workspace=tmp_path.resolve()
    asset={'origin':'openverse','object_key':'run-1/external-assets/image.jpg'}
    target=workspace/asset['object_key'];target.parent.mkdir(parents=True);target.write_bytes(b'image')
    assert asset_source(asset,workspace)==target


def test_external_credit_links_reject_non_https_destinations():
    asset={'origin':'openverse','path':'assets/external/photo.jpg','name':'Photo','creator':'Creator',
        'source_url':'javascript:alert(1)','creator_url':'http://creator.example','license':'by',
        'license_version':'4.0','license_url':'javascript:alert(2)'}
    result=add_external_asset_credits('<img src="assets/external/photo.jpg" alt="">',[asset])
    assert 'javascript:' not in result
    assert 'http://creator.example' not in result


def test_wikimedia_assets_receive_attribution_credits():
    asset={'origin':'wikimedia-commons','path':'assets/external/commons.jpg','name':'Public library','creator':'Artist',
        'source_url':'https://commons.wikimedia.org/wiki/File:Public_library.jpg','license':'by',
        'license_version':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/'}
    result=add_external_asset_credits('<img src="assets/external/commons.jpg" alt="">',[asset])
    assert 'href="https://commons.wikimedia.org/wiki/File:Public_library.jpg"' in result
    assert 'Artist' in result and 'CC BY 4.0' in result
