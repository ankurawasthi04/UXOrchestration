"""Build the curated reference repository and offline explorer. No live crawling."""
import hashlib
import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATE = '2026-10-07'  # Existing corpus review date; do not restamp untouched sources.
RELEASE_DATE = '2026-10-19'
VERSION = RELEASE_DATE + '.1'

def source(key, name, url, kind, summary, screenshot=None, limitations=None, reviewed_at=DATE):
    return dict(id=key, name=name, url=url, website_type=kind, reviewed_at=reviewed_at,
                status='reviewed', observation=summary, evidence_method='public-page text review',
                screenshot=screenshot, limitations=limitations or [], compliance_status='not-audited')

sites = [
    source('india', 'National Portal of India', 'https://www.india.gov.in/', 'citizen-information',
           'Topic navigation, service and scheme discovery, search, government directories and an ownership/update footer.', 'india-home.png'),
    source('meity', 'Ministry of Electronics and Information Technology', 'https://www.meity.gov.in/', 'ministry',
           'Emblem and ministry identity, search, grouped ministry navigation, controlled banners, announcements, persona section and useful links.', 'meity-home.png',
           ['Rendered browser session redirected to a Hindi domain variant; tender route did not render reliably. Persona section heading observed; its loaded items were not verified.']),
    source('education', 'Ministry of Education', 'https://www.education.gov.in/', 'department-gateway',
           'Government identity and search lead to two department destinations, alongside campaign and social-media areas.', 'education-home.png',
           ['Browser-rendered homepage reviewed; external department websites were not audited. Media showed an unavailable state.']),
    source('nic', 'National Informatics Centre', 'https://www.nic.gov.in/', 'institution',
           'Institution identity, grouped navigation, mandate, updates, core services, products, contact and policy links.', 'nic-home.png',
           ['Browser session redirected to a language-domain variant; canonical English pages also reviewed through web extraction.']),
    source('myscheme', 'myScheme', 'https://www.myscheme.gov.in/', 'scheme-discovery',
           'A prominent discovery action, category/state/ministry entry points, a three-stage explanation, FAQs and support links.', 'myscheme-home.png',
           ['Dynamic category items were still loading in the captured sample. No eligibility answers or personal data were submitted.']),
    source('passport', 'Passport Seva', 'https://www.passportindia.gov.in/psp', 'transactional-service',
           'Ministry identity, login/register entry points, apply/appointment/track shortcuts, service categories, notices and help.', 'passport-home.png',
           ['Public landing page only; authenticated application, payment and tracking screens were not inspected.']),
    source('isro', 'Indian Space Research Organisation', 'https://www.isro.gov.in/', 'research-institution',
           'Institution identity, pausable news, career/student/tender entry points, mission updates, linked portals and policy/support footer.', 'isro-home.png',
           ['Homepage language dialog was dismissed for mobile inspection; no linked applications were entered.']),
    source('pib', 'Press Information Bureau', 'https://www.pib.gov.in/', 'news-publication',
           'Ministry identity, region/language controls, media navigation and links to release collections.', 'pib-releases.png',
           ['Saved screenshot is the English release-list page, not the homepage. No media assets were downloaded.']),
    source('mha', 'Ministry of Home Affairs', 'https://xn--i1b5bzbybhfo5c8b4bxh.xn--11b7cb3a6a.xn--h2brj9c/', 'ministry',
           'A ministry homepage combining government identity, utility controls, search, mobile menu, campaign carousel, ministry information, public offerings, dated notices and document discovery.',
           limitations=['Browser review was at a narrow viewport. Authenticated areas, linked services and every control state were not audited.'], reviewed_at=RELEASE_DATE),
    source('ayush', 'Ministry of Ayush', 'https://ayush.gov.in/', 'ministry',
           'A bilingual ministry homepage with search, accessibility/language controls, announcements, ministry profile, category tabs, document collections and audience-oriented entry points.',
           limitations=['Homepage only. Language selection and external destinations were not tested; observed translation is not proof of editorial translation quality.'], reviewed_at=RELEASE_DATE),
    source('culture', 'Ministry of Culture', 'https://culture.gov.in/', 'ministry',
           'A ministry homepage combining a language-choice screen, grouped navigation, featured events, ministry profile, public offerings, publications, audience routes and cultural-media sections.',
           limitations=['Homepage only. Language selection was not submitted; embedded social feeds and external destinations were not audited.'], reviewed_at=RELEASE_DATE),
]

def page(key, site, url, kind, note, method='web-text', screenshot=None, reviewed_at=DATE):
    return dict(id=key, site_id=site, url=url, archetype=kind, reviewed_at=reviewed_at,
                observation=note, evidence_method=method, screenshot=screenshot)

pages = [
    page('india-home','india','https://www.india.gov.in/','portal-home','Search and topic groups connect services, schemes and directories.','web-text + browser-screenshot','india-home.png'),
    page('india-directory','india','https://www.india.gov.in/directory/whos-who','directory','Dedicated government directory page. Structure was text-reviewed; filter behaviour was not tested.'),
    page('meity-home','meity','https://www.xn--m1bdba5a7gresc7dsa.xn--11b7cb3a6a.xn--h2brj9c/','ministry-home','Government and ministry identity, Digital India co-branding, language and accessibility controls, search, expandable menu, controlled banner carousel, announcements, event/persona/important-link sections and ownership footer. Current browser view rendered Hindi with a Bhashini translation notice.','browser-rendered + screenshot','meity-home.png',reviewed_at=RELEASE_DATE),
    page('education-home','education','https://www.education.gov.in/','department-gateway','School education and higher education have separate external destination cards.','browser-rendered + screenshot','education-home.png'),
    page('nic-home','nic','https://www.nic.gov.in/','institution-home','Mandate, emerging technology, services and products are distinct content groups.','web-text + browser-screenshot','nic-home.png'),
    page('nic-service','nic','https://www.nic.gov.in/service/national-cloud/','service-detail','Long-form service explanation separates multiple offerings and links to the destination service.'),
    page('nic-contact','nic','https://www.nic.gov.in/contact-us/','contact','Organisation address and telephone are separate from the service-desk support channel and employee directory.'),
    page('nic-policies','nic','https://www.nic.gov.in/website-policies/','policy','Policy headings separate hyperlinking, copyright and privacy topics. Policy wording is organisation-specific.'),
    page('myscheme-home','myscheme','https://www.myscheme.gov.in/','scheme-home','Discovery action, browse groupings, process explanation and FAQs.','web-text + browser-screenshot','myscheme-home.png'),
    page('myscheme-find','myscheme','https://www.myscheme.gov.in/find-scheme','guided-discovery','Initial demographics step has required choices, an age selector, Next and reset. Later steps not inspected.','browser-rendered + screenshot','myscheme-find.png'),
    page('myscheme-about','myscheme','https://www.myscheme.gov.in/about','about','Platform introduction explains discovery and directs people towards relevant application destinations.'),
    page('passport-home','passport','https://www.passportindia.gov.in/psp','service-home','Apply, appointment availability and application tracking are task shortcuts, separate from service information.','browser-rendered + screenshot','passport-home.png'),
    page('isro-home','isro','https://www.isro.gov.in/','research-home','News, audience/task gateways and mission updates coexist with links to specialist portals.','web-text + browser-screenshot','isro-home.png'),
    page('isro-careers','isro','https://www.isro.gov.in/Careers.html','recruitment','Career resources and FAQs are separated from advertisement-linked recruitment notices.'),
    page('isro-mission','isro','https://www.isro.gov.in/Mission_GSLVF17.html','project-detail','Breadcrumb, mission heading/date, descriptive sections, typed facts and brochure/media links.'),
    page('pib-home','pib','https://www.pib.gov.in/','news-home','Region/language selection, media navigation and links to collections.'),
    page('pib-releases','pib','https://www.pib.gov.in/allRel.aspx?reg=3&lang=1','news-list','Ministry and date selectors precede a result count and ministry-grouped release links.','web-text + browser-screenshot','pib-releases.png'),
    page('mha-home','mha','https://xn--i1b5bzbybhfo5c8b4bxh.xn--11b7cb3a6a.xn--h2brj9c/','ministry-home','Ministry identity, search, utility/accessibility controls, menu, featured carousel, ministry overview and leadership, tabbed offerings, notices, recent documents, audience links, important links, social/video, partner destinations, cookie choices and ownership footer. Narrow viewport; control behaviour beyond visible state not audited.','browser-rendered accessibility tree + visual inspection',reviewed_at=RELEASE_DATE),
    page('ayush-home','ayush','https://ayush.gov.in/','ministry-home','Ministry identity, language and accessibility controls, search with voice affordance, menu, featured carousel, pausable announcement strip, ministry overview and leadership, tabbed offerings, updates and recent documents, persona carousel, important links, social/video, related links and footer. Language choice initially displayed; translation completeness and service behaviour not audited.','browser-rendered accessibility tree + visual inspection',reviewed_at=RELEASE_DATE),
    page('culture-home','culture','https://culture.gov.in/','ministry-home','Government/ministry identity, search, accessibility/menu controls, language-choice dialog, grouped ministry navigation, pausable featured carousel, announcements, event/quote feature, ministry overview and leadership, offerings, updates and recent documents, audience links, important links, social/video, photo gallery, related links and footer. Language selection was not submitted.','browser-rendered accessibility tree + visual inspection',reviewed_at=RELEASE_DATE),
]

def pattern(key, title, evidence, observation, recommendation, contract, mobile, checks):
    return dict(id=key, title=title, evidence_page_ids=evidence, classification='observed-pattern',
                observation=observation, recommendation=recommendation, contract=contract,
                mobile_recommendation=mobile, acceptance_checks=checks, normative=False)

patterns = [
    pattern('identity','Government identity lockup',['meity-home','mha-home','ayush-home','culture-home','education-home','passport-home'],
            'Organisation/ministry identity is visible near the top of the page.',
            'Compose the approved emblem/logo with organisation and ministry text.',
            ['organisation_name','ministry_name','approved_logo_asset','applicable_emblem_asset','home_route'],
            'Keep identity legible when search and navigation wrap.', ['Correct organisation; original asset aspect ratio; meaningful identity link.']),
    pattern('search','Site search',['india-home','meity-home','mha-home','ayush-home','culture-home','nic-home'],
            'Search appears as an early information-discovery entry point.',
            'Provide a labelled search with real scope and result handling.', ['query','searchable_records','result_route'],
            'Expose search without covering the identity row.', ['Keyboard submit; empty query; no results; results count; error state.']),
    pattern('navigation','Grouped navigation',['nic-home','meity-home','mha-home','ayush-home','culture-home'],
            'Information is divided into organisation, offerings, media and document groups.',
            'Use SRS-specific groups; keep deep legal links in the footer.', ['items[label,route,children]','current_route'],
            'Use a labelled disclosure menu with focus management.', ['No dead links; expanded state; current page announced; keyboard access.']),
    pattern('task-links','Primary task shortcuts',['passport-home','india-home'],
            'Citizen tasks have prominent entry points separate from organisational content.',
            'Put the most relevant SRS tasks before lower-priority institutional content.', ['tasks[label,description,route,icon_role]'],
            'Stack or wrap cards; keep labels visible without sideways page scrolling.', ['Distinct destinations; unavailable integrations explained; descriptive link names.']),
    pattern('department-cards','Department gateway',['education-home'],
            'Two departments are presented as separate destinations.',
            'Use department cards only when the SRS names actual departments.', ['departments[name,purpose,destination,approved_image]'],
            'Place department destinations in a single column.', ['External destinations indicated; department identity supplied; no fabricated departments.']),
    pattern('hero','Campaign or service hero',['meity-home','mha-home','ayush-home','culture-home','passport-home','myscheme-home'],
            'Introductory banners or service messaging lead the homepage.',
            'Prefer one concise task-oriented hero; add campaigns only with approved content.', ['heading','summary','primary_action','approved_hero_asset'],
            'Keep the action above unnecessary decorative imagery.', ['Readable live text; image alt decision; primary action exists.']),
    pattern('announcements','Announcements and notices',['meity-home','mha-home','ayush-home','culture-home','passport-home','isro-home'],
            'Time-sensitive information is separated from general page copy.',
            'Use dated notice lists; urgent notices must not rely solely on motion.', ['notices[title,date,route,priority,expiry]'],
            'Allow wrapping and show an accessible full-list destination.', ['Actual dates; expiry handling; accessible pause if moving; no invented notices.']),
    pattern('personas','Audience entry points',['meity-home','mha-home','ayush-home','culture-home','isro-home'],
            'A persona section title and student/career destinations provide audience-oriented entry points.',
            'Use supplied personas to link to genuinely different SRS audiences; verify taxonomy first.', ['audiences[label,needs,destination,persona_asset]'],
            'Stack illustrated cards and keep their destinations distinct.', ['Audience relevance; asset approval; no identical generic destination for every persona.']),
    pattern('catalog','Service catalogue',['nic-home','passport-home','mha-home','ayush-home','culture-home'],
            'Service groups are distinct from news and notices.',
            'Compose a searchable catalogue with service-specific descriptions.', ['services[id,title,category,summary,detail_route,icon_role]'],
            'Move optional filters into a labelled disclosure; preserve selected filters.', ['Loading/empty/error; category results; service detail links.']),
    pattern('service-detail','Service explanation',['nic-service'],
            'Service descriptions lead to more detailed offerings and an external service destination.',
            'Separate overview, requirements, process and verified start destination.', ['title','overview','requirements','process_steps','start_destination'],
            'Use in-page anchors for long explanations.', ['Only SRS-backed requirements; external destination identified; unavailable state.']),
    pattern('guided-discovery','Guided questions',['myscheme-find'],
            'An initial required demographic step offers Next and reset.',
            'Ask only SRS-necessary questions and retain answers when moving between steps.', ['steps[fields]','validation_rules','answer_state','results_destination'],
            'Use a single column with clear progress and reachable actions.', ['Required-field errors; Back retention; reset confirmation; no eligibility inference from invented rules.']),
    pattern('process','Process explanation',['myscheme-home'],
            'A short three-stage explanation introduces discovery and application.',
            'Explain the actual SRS journey before asking for substantial user effort.', ['steps[title,summary,icon_role]'],
            'Use vertical ordered steps.', ['Order matches real journey; descriptions concise; icons not the only labels.']),
    pattern('faq','Questions and answers',['myscheme-home','isro-careers'],
            'FAQs are offered alongside discovery and career information.',
            'Use reviewed domain-specific answers and accessible disclosures.', ['questions[id,question,approved_answer]'],
            'Expand answers in place without overlaying other content.', ['Keyboard toggle; expanded state; unavailable answers not fabricated.']),
    pattern('news-filters','Filtered release list',['pib-releases'],
            'Ministry/date selection, count and grouped release links organise news.',
            'Use explicit filter state and labelled chronological results.', ['filters','articles[id,title,owner,date,detail_route]','total'],
            'Stack filters and articles; avoid wide tables for ordinary news.', ['Clear filters; no matches; date boundaries; result count; pagination when needed.']),
    pattern('article','Long-form project/article detail',['isro-mission'],
            'A dated detail page combines description, facts and supporting links.',
            'Keep reading content distinct from listings and use supplied facts only.', ['title','publication_date','sections','facts','attachments'],
            'Constrain reading width and wrap fact labels.', ['Semantic headings; valid dates; meaningful attachments; no copied live official claims.']),
    pattern('attachments','Download metadata',['isro-mission','isro-careers'],
            'Brochure and advertisement links support detail and recruitment pages.',
            'Identify format, size, language and accessible alternative when supplied.', ['attachments[title,url,format,size_bytes,language,alternative]'],
            'Wrap metadata; maintain tappable text labels.', ['File exists; metadata accurate; download announcement; safe destination.']),
    pattern('recruitment','Recruitment notices',['isro-careers'],
            'Career resources and advertisement-linked notices are separate areas.',
            'Distinguish opportunities, updates and archives using actual advertisement data.', ['notices[reference,title,date,closing_date,status,attachments,apply_url]'],
            'Use stacked records while preserving reference and closing-date visibility.', ['No fabricated vacancies; expired/open states; corrigendum relationships; application URL verified.']),
    pattern('directory','Directory and contact navigation',['india-directory','nic-contact'],
            'Directory pages and employee-directory links provide dedicated lookup destinations.',
            'Use public, approved records with organisation/role filters.', ['records[name,role,organisation,public_contact]','filters'],
            'Prefer readable record cards over compressed multi-column tables.', ['No private contact data; no results; record freshness; named destinations.']),
    pattern('contact','Organisation and service support',['nic-contact','passport-home'],
            'Contact channels and service help are distinct.',
            'Separate organisation contact from service support and escalation.', ['approved_address','approved_channels','support_destination','service_hours'],
            'Make supplied phone/email links usable; wrap long addresses.', ['No invented phone/address; actual opening hours; channel purpose clear.']),
    pattern('policy','Policy reading page',['nic-policies'],
            'Named policy topics appear under separate headings.',
            'Use approved organisation-specific policy text with ownership and revision metadata.', ['policy_type','approved_body','content_owner','revision_date'],
            'Use a readable single column and in-page navigation for longer text.', ['Approved wording; accurate revision date; no borrowed privacy promises.']),
    pattern('footer','Support and ownership footer',['nic-contact','meity-home','mha-home','ayush-home','culture-home','passport-home'],
            'Policy/support links and ownership information appear in footer areas.',
            'Apply the sourced DBIM/GIGW footer requirements with genuine organisation metadata.', ['support_routes','policy_routes','content_owner','maintainer','actual_update_date'],
            'Stack link groups without hiding mandatory information.', ['Routes exist; identity accurate; no generated review notes on public pages.']),
    pattern('media-control','Motion controls',['meity-home','mha-home','ayush-home','culture-home','isro-home'],
            'Banners/news include pause or slide controls.',
            'Prefer static content; when motion is necessary provide controls and reduced-motion behaviour.', ['slides','current_slide','paused','accessible_labels'],
            'Keep controls clear of the content and within reachable layout.', ['Keyboard control; pause persists; reduced motion; no essential text only in imagery.']),
    pattern('ministry-profile','Ministry overview and leadership',['meity-home','mha-home','ayush-home','culture-home'],
            'The reviewed ministry homepages include an overview/mandate area and, on some sites, official profile cards and links to organisation/team information.',
            'Add this block only when the SRS needs ministry context or supplies approved official profiles. Keep role, name, portrait and destination bound to source data.',
            ['approved_ministry_description','official_profiles[name,role,approved_portrait,profile_route]','organisation_routes'],
            'Place overview copy before profile cards; stack profiles on phones and keep names/roles readable.',
            ['No invented officials or quotes; portraits have approved provenance and alt text; all routes exist; missing identity content is omitted or privately flagged.']),
    pattern('offering-tabs','Tabbed public offerings',['mha-home','ayush-home','culture-home'],
            'The reviewed MHA, Ayush and Culture homepages group content by public offering categories such as services, schemes, vacancies and tenders; visible tab behaviour varies and was not fully tested.',
            'Use accessible tabs only when categories are genuine and content remains easy to discover. On mobile, preserve a clear, keyboard-operable category control.',
            ['categories[id,label,items]','active_category','item_destination','count_when_source_provided'],
            'Allow tabs to wrap or become a horizontal, keyboard-operable tab list without page-level overflow.',
            ['Arrow/Home/End keyboard movement; correct tab/tabpanel relationships; selected category is visible; no category or counts are invented.']),
    pattern('recent-documents','Recent documents and publications',['mha-home','ayush-home','culture-home'],
            'These ministry homepages surface recent or grouped public documents alongside notices and offerings.',
            'Use typed document groups when the SRS or approved records define a library. Include verified title, date, type, size, language and destination only when provided.',
            ['documents[id,title,category,publication_date,format,size_bytes,language,url]','view_all_route'],
            'Use compact stacked records with metadata wrapping; do not use a narrow table on phones.',
            ['Every file link resolves; metadata is source-backed; dates are not fabricated; no unsupported download or accessibility claim.']),
    pattern('important-links','Important and related links',['meity-home','mha-home','ayush-home','culture-home'],
            'The reviewed ministry homepages provide a distinct group of links to related government services, organisations or topic portals.',
            'Use only SRS-required or approved links, label external destinations, and avoid importing the reference ministry’s links.',
            ['links[label,destination,external,approved_icon_role]'],
            'Use a one-column list on phones and clearly identify external navigation.',
            ['Approved destination; external links labelled; meaningful link names; no copied reference-site links.']),
    pattern('social-media','Official social and video feeds',['mha-home','ayush-home','culture-home'],
            'Some reviewed ministry homepages embed social/video feeds; these depend on external services and may load independently.',
            'Treat feeds as optional. Include only approved project accounts and provide a useful fallback link if embeds are blocked or unavailable.',
            ['approved_accounts[platform,url]','embed_policy','fallback_destination'],
            'Load embeds lazily and keep them out of the primary task path.',
            ['Account ownership verified; privacy and loading behaviour reviewed; fallback works; content is not required to complete core tasks.']),
]

COMMON_STATES = ['loading','empty','validation-error','service-unavailable','success-when-backed-by-real-operation']

def template(key, title, purpose, terms, refs, layout, fields, flow, assets, avoid, weight=1):
    return dict(id=key,title=title,purpose=purpose,match_terms=terms,match_weight=weight,
                evidence_page_ids=refs,classification='proposed-blueprint',normative=False,
                implementation_status='generation-guidance; not a production component',
                desktop_sections=layout,mobile_sections=layout,
                data_contract=fields,user_flow=flow,asset_roles=assets,states=COMMON_STATES,
                avoid=avoid,content_policy='Only SRS-confirmed product content and approved supplied assets.',
                responsive_guidance='Reflow to one column, preserve reading/action order, wrap text; no page-level horizontal overflow.',
                standards_precedence='DBIM/GIGW source rules and approved design tokens override all reference-site choices.')

templates = [
    template('ministry-home','Ministry information homepage','Explain the ministry and prioritise relevant public information.',
             ['ministry','department','public information','government website'],['meity-home','mha-home','ayush-home','culture-home','nic-home'],
             ['identity','search','navigation','hero','announcements','ministry-profile','offering-tabs','catalog','recent-documents','task-links','personas','important-links','footer'],
             ['organisation_identity','navigation','introductory_content','notices','public_tasks','audiences','verified_documents','approved_destinations'],
             ['Home → public task → detail','Home → dated notice → attachment'],
             ['organisation-logo','applicable-emblem','hero-banner','task-icons','approved-personas'],
             ['Do not invent minister names, quotes, news or launch dates.']),
    template('portal-home','Citizen information portal','Help citizens find services and information by topic.',
             ['citizen portal','information portal','service discovery','topics'],['india-home'],
             ['identity','search','navigation','task-links','catalog','directory','footer'],
             ['topics','services','schemes','directories'],['Search → results → detail → verified service destination'],
             ['organisation-logo','applicable-emblem','category-icons'],['Do not duplicate the national portal brand or live counts.'],2),
    template('department-gateway','Department gateway','Route visitors to the actual departments named in the SRS.',
             ['department gateway','department directory','departments'],['education-home'],
             ['identity','search','department-cards','contact','footer'],['departments','approved_external_destinations'],
             ['Home → named department destination'],['applicable-emblem','department-images'],
             ['Do not add departments or campaign photos merely to fill the page.'],3),
    template('scheme-discovery','Scheme discovery and guidance','Browse schemes and explain eligibility-related discovery.',
             ['scheme','schemes','benefits','eligibility','scholarship','subsidy'],['myscheme-home','myscheme-find'],
             ['identity','search','hero','guided-discovery','catalog','process','faq','footer'],
             ['schemes','categories','verified_eligibility_rules','question_steps','application_destinations'],
             ['Browse/search → scheme detail','Guided questions → matches → approved application destination'],
             ['organisation-logo','category-icons','process-icons','approved-personas'],
             ['Do not infer legal eligibility or promise a benefit from incomplete rules.'],3),
    template('service-home','Transactional service entry','Prioritise application, tracking and help destinations.',
             ['apply','application','appointment','tracking','track','registration','passport'],['passport-home'],
             ['identity','navigation','hero','task-links','catalog','announcements','contact','footer'],
             ['service_types','apply_route','tracking_route','appointment_route','approved_help_channels'],
             ['Home → service requirements → application entry','Home → tracking → verified status'],
             ['organisation-logo','applicable-emblem','service-icons','approved-service-illustration'],
             ['No fake successful submission, payment or status; authenticated screens were not reviewed.'],3),
    template('service-detail','Service catalogue and detail','Explain each service before its start action.',
             ['services','service catalogue','service detail','offerings','products'],['nic-home','nic-service','passport-home'],
             ['identity','navigation','catalog','service-detail','attachments','contact','footer'],
             ['service_records','requirements','process','verified_start_destination'],
             ['Catalogue → service → requirements → start'],['service-icons','approved-service-image'],
             ['Do not render every service as the same generic text.'],2),
    template('news-list','News and release listing','Find dated publications by owning organisation and time.',
             ['news','press release','press releases','publication','media','announcements'],['pib-releases','pib-home'],
             ['identity','navigation','news-filters','announcements','footer'],
             ['articles','owner_filter','date_filter','pagination'],['Choose filters → release list → article'],
             ['publication-icons','approved-thumbnails'],['Do not copy current official news into generated project content.'],2),
    template('research-detail','Research or project detail','Present a project overview, facts and supporting resources.',
             ['research','mission','project detail','science','space','technical project'],['isro-home','isro-mission'],
             ['identity','navigation','article','attachments','contact','footer'],
             ['project_overview','verified_facts','dated_updates','attachments'],['Project list → project facts → resource'],
             ['approved-project-imagery','document-icons'],['Do not use unrelated mission photography or invented achievements.'],2),
    template('recruitment','Recruitment and opportunities','Organise genuine notices and their supporting documents.',
             ['recruitment','vacancy','vacancies','careers','opportunities','advertisement'],['isro-careers'],
             ['identity','navigation','recruitment','attachments','faq','footer'],
             ['advertisements','references','closing_dates','corrigenda','verified_apply_urls'],
             ['Open notice → eligibility/documents → approved apply destination'],['document-icons'],
             ['Do not invent openings, closing dates or selection outcomes.'],3),
    template('directory-contact','Directory and contact','Find public organisation records and service support.',
             ['directory','contact','contacts','offices','helpdesk'],['india-directory','nic-contact'],
             ['identity','navigation','directory','contact','footer'],
             ['public_directory_records','approved_contact_channels','support_routes'],
             ['Search/filter → public record → contact channel'],['contact-icons','approved-location-image'],
             ['Do not copy another organisation’s phone numbers or private contacts.']),
    template('policy','Policy and governance page','Read approved policy content and identify its owner.',
             ['privacy policy','website policies','copyright','terms','hyperlink','policy'],['nic-policies'],
             ['identity','navigation','policy','footer'],['approved_policy_text','owner','actual_revision_date'],
             ['Footer → policy → policy section'],['organisation-logo'],
             ['Never reuse another organisation’s legal promises as project policy.']),
    template('help-faq','Help and FAQs','Answer domain-specific questions and offer a real support path.',
             ['help','faq','faqs','questions','support'],['myscheme-home','isro-careers','nic-contact'],
             ['identity','navigation','faq','process','contact','footer'],['approved_faqs','process_steps','support_channels'],
             ['Question → answer → related service/support'],['help-icons'],
             ['Do not invent answers, service commitments or unavailable live chat.']),
]

MINISTRY_HOME_RENDER_CONTRACT = {
    'version': 1,
    'sample_template_path': 'template-knowledge/samples/dbim-ministry-home/index.html',
    'sample_template_files': ['index.html','styles.css','tokens.css','app.js','data.json','README.md'],
    'purpose': 'A reusable DBIM ministry homepage composition. This contract guides generation; it is not a fixed content layout or a DBIM clause.',
    'shared_shell_order': ['skip-to-content','utility-ribbon','approved-identity-and-search','primary-navigation'],
    'core_home_order': ['featured-introduction','announcement-or-notice','ministry-overview-if-required','public-offerings-if-required','srs-specific-task-links','footer'],
    'visual_composition': {
        'utility_ribbon': 'A slim, full-width top strip for supported language, accessibility and approved utility actions.',
        'identity_row': 'A distinct light identity band: supplied emblem/logo and organisation/ministry names on the left; a labelled search control aligned on the right when required.',
        'primary_navigation': 'A separate horizontal band below identity with SRS-derived grouped links, visible current-page state and a compact accessible phone menu.',
        'featured_area': 'A prominent, wide first content region with a clear heading, concise source-backed introduction, primary task link and supplied relevant banner/image when available. Use a carousel only when the SRS or approved campaign assets support multiple slides.',
        'content_rhythm': 'Use a small number of clearly distinct full-width sections with strong heading hierarchy. Mix relevant card grids, editorial text, notices and document lists; do not repeat identical card grids for unrelated content.',
        'footer': 'A full-width footer using the darkest selected DBIM primary token, with organisation ownership and clearly separated Explore, Support and Policies link groups.',
        'token_mapping': 'Use only supplied DBIM semantic tokens. Do not copy colors, dimensions or font sizes from observed sites as standards.'
    },
    'visual_acceptance': ['The homepage visibly separates ribbon, identity/search, navigation, featured content and grouped footer.', 'The first screenful has a strong ministry identity and a clear primary public task.', 'Use supplied approved assets by role; do not substitute invented emblems, portraits or campaign artwork.', 'The body has varied, purpose-led sections rather than a generic stack of repeated cards.'],
    'conditional_modules': {
        'leadership_profiles': 'Include only when required by the SRS and approved names, roles, portraits and destinations are supplied.',
        'tabbed_offerings': 'Include only when multiple real categories are present; each tab must have reachable content and keyboard behaviour.',
        'recent_documents': 'Include only when verified source records and working local/mock destinations are available.',
        'audience_personas': 'Include only when the SRS identifies distinct audiences with distinct tasks or destinations.',
        'important_links': 'Use SRS-defined or approved related destinations only.',
        'social_or_video': 'Optional; require approved organisation accounts and a privacy-aware fallback.',
        'partner_logos': 'Optional; require supplied, approved assets and destinations.',
        'event_or_quote': 'Optional; require approved attribution, exact text, date and destination.',
        'cookie_controls': 'Include only when the generated site configuration actually needs consent choices.'
    },
    'asset_slots': ['organisation-logo','applicable-emblem','co-brand-logo','hero-image','category-icon','persona-illustration','official-profile-portrait','partner-logo'],
    'asset_rules': ['Use exact supplied or approved toolkit assets; preserve aspect ratio.', 'Do not substitute reference-site logos, emblem artwork, portraits, campaign banners or social accounts.', 'If a suitable asset is unavailable, use a neutral semantic icon or omit the optional decoration; never display a broken image.'],
    'content_bindings': ['organisation_name','ministry_or_department_name','approved_introductory_copy','srs_navigation','source_linked_tasks','dated_notices_if_supplied','document_metadata_if_supplied','approved_personas_if_applicable','approved_contact_and_policy_links','actual_content_update_date_if_supplied'],
    'interactions': ['Skip link moves focus to main content.', 'Search returns matching supplied sample/project content with empty and no-results states.', 'Mobile navigation toggles with aria-expanded, Escape dismissal and focus restoration.', 'Carousel starts paused; user can move between slides and explicitly start/pause rotation; reduced-motion preference is respected.', 'Offering tabs use tab/tabpanel semantics and keyboard navigation.', 'Language selection lists only available translations; unavailable translations are disabled or explained.', 'Cookie choices are shown only when configured and stored according to the approved privacy design.'],
    'responsive_contract': ['Desktop: utility, identity/search and navigation remain distinct and scannable.', 'Tablet: controls wrap without hiding language or accessibility access.', 'Phone: menu collapses, content sections stack, tabs wrap or scroll within their control, footer groups stack, and page-level horizontal overflow is absent.'],
    'generation_rules': ['The SRS determines which routes, sections, content and actions exist.', 'Do not add every observed section automatically; omit unsupported optional modules.', 'Do not invent names, dates, notices, statistics, quotes, legal content, services, users or destinations.', 'Keep planning text, template notes and reference selection out of public screens.', 'Apply applicable DBIM/GIGW rules and the project-selected tokens before this advisory composition.', 'Keep public controls functional with local mock data where no backend is requested; label mock-only outcomes clearly.'],
    'verification': ['Every visible control has a working state and an accessible name.', 'All links resolve to declared generated routes or clearly approved external destinations.', 'Approved imagery and identity assets are present and have suitable text alternatives.', 'Rendered colour and typography are checked against DBIM source tokens separately.', 'Review desktop and phone rendering and test keyboard operation.'],
    'not_a_certification': 'Reference-site similarity and this sample do not certify DBIM/GIGW compliance.'
}

asset_contracts = [
    dict(role='organisation-logo',source='project upload or exact identity match in approved DBIM toolkit',required_inputs=['organisation identity','asset approval','original aspect ratio']),
    dict(role='applicable-emblem',source='provided/approved emblem appropriate to government entity',required_inputs=['organisation type','jurisdiction','approved emblem']),
    dict(role='icons',source='existing DBIM toolkit or supplied icon set',required_inputs=['semantic role','consistent family','decorative vs informative alt decision']),
    dict(role='personas',source='existing DBIM toolkit or supplied illustrations',required_inputs=['SRS audience mapping','purpose-specific destination','image approval']),
    dict(role='imagery',source='approved user/project resource',required_inputs=['permission','relevance','alt/caption','crop safe area']),
    dict(role='fonts-and-colours',source='existing DBIM source-derived design tokens in DBIM mode',required_inputs=['token reference','font files','contrast validation']),
]

attempts = [dict(url=url,status='not-in-template-evidence',reason=reason,reviewed_at=DATE) for url,reason in [
    ('https://www.mohfw.gov.in/','Only partial shell loaded; language-domain redirect prevented a reliable content review.'),
    ('https://rural.gov.in/','Text extraction had no usable page structure.'),
    ('https://www.mygov.in/','Web retrieval timed out; not counted as reviewed.'),
    ('https://services.india.gov.in/','Web retrieval timed out; not counted as reviewed.'),
    ('https://www.morth.nic.in/','Retrieval failed; not counted as reviewed.'),
    ('https://www.meity.gov.in/offerings/tenders','Browser did not render a reliable listing; tender-page blueprint deferred.'),
]]

def enrich_repository():
    if any(t['id']=='scheme-detail' for t in templates):
        return
    sites.append(source('indiapost','India Post','https://www.indiapost.gov.in/media/brochures','document-library',
                        'Department identity and breadcrumb precede brochure category/search controls and a document metadata table.', 'indiapost-brochures.png',
                        limitations=['Document library reviewed; download interaction and other India Post pages not audited.']))
    pages.extend([
        page('myscheme-detail','myscheme','https://www.myscheme.gov.in/schemes/csss-cus','scheme-detail',
             'Scheme identity/tags, benefits, eligibility, exclusions, application process, document requirements, FAQs and source references are distinct sections.','browser-rendered + screenshot','myscheme-detail.png'),
        page('myscheme-faq','myscheme','https://www.myscheme.gov.in/faqs','faq','Dedicated questions explain discovery, application handoff and support; answers are platform-specific.'),
        page('isro-tenders','isro','https://www.isro.gov.in/Tenders.html','tender-list','Search precedes centre/advertiser/reference/date and tender-or-corrigendum columns with file metadata.'),
        page('nic-sitemap','nic','https://www.nic.gov.in/site-map/','sitemap','Nested primary-menu links and a separate footer-menu list preserve site hierarchy.'),
        page('indiapost-brochures','indiapost','https://www.indiapost.gov.in/media/brochures','document-library','Category and query controls precede title, category, size, format, action and language metadata.','web-text + browser-screenshot','indiapost-brochures.png'),
    ])
    patterns.extend([
        pattern('scheme-sections','Scheme detail sections',['myscheme-detail'],
                'Benefits, eligibility, exclusions, application process and required documents have separate headings.',
                'Give each scheme a focused detail page; bind each section to approved scheme data.',
                ['scheme[name,owner,benefits,eligibility,exclusions,process,documents,sources]'],
                'Use ordered headings and optional in-page navigation; keep requirements readable.',
                ['No fabricated benefits or eligibility; exclusions retained; verified application destination; source references.']),
        pattern('tender-records','Tender and corrigendum records',['isro-tenders'],
                'Tender rows carry centre, advertiser, reference, date and document links.',
                'Keep tender identity and related revisions together, with explicit lifecycle status.',
                ['tenders[id,owner,reference,title,published_at,closes_at,status,documents,corrigendum_ids]'],
                'Use stacked records or a labelled table scroll region; prevent page-level overflow.',
                ['Closing dates verified; timezone supplied; revisions linked; expired records distinguishable.']),
        pattern('document-library','Document library filters',['indiapost-brochures'],
                'Category/search controls precede document format, size and language metadata.',
                'Provide searchable approved documents with accurate download metadata.',
                ['documents[id,title,category,format,size_bytes,language,url,version]','query','category_filter'],
                'Wrap document names and show format/size without requiring a wide viewport.',
                ['Filter/reset/no-results states; accurate file metadata; documents exist; meaningful download label.']),
        pattern('sitemap-tree','Hierarchical sitemap',['nic-sitemap'],
                'Primary and footer navigation are represented as separate nested lists.',
                'Build the sitemap from actual generated routes and navigation hierarchy.',
                ['navigation_tree[label,route,children]','footer_routes'],
                'Preserve nesting with readable indentation; avoid wide multi-column trees.',
                ['All intended public routes included; no missing targets; hierarchy matches navigation.']),
    ])
    document_pattern = next(p for p in patterns if p['id']=='document-library')
    document_pattern['observed_behaviours']=['Query eOffice reduced the visible table to its matching record.',
                                             'A non-matching query displayed an empty state with adjustment guidance.']
    document_pattern['interaction_evidence']='evidence/indiapost-interaction.json'
    templates.extend([
        template('scheme-detail','Scheme detail and application guidance','Explain a single scheme before an application handoff.',
                 ['scheme detail','benefit details','scheme documents'],['myscheme-detail'],
                 ['identity','navigation','scheme-sections','attachments','faq','contact','footer'],
                 ['scheme_record','approved_eligibility_rules','exclusions','document_requirements','verified_apply_url','source_references'],
                 ['Scheme discovery → scheme detail → requirements → verified application destination'],
                 ['organisation-logo','applicable-emblem','document-icons'],['Never invent scheme rules or equate discovery with an eligibility decision.'],2),
        template('tender-list','Tenders and procurement notices','Find notices and their related documents or revisions.',
                 ['tender','tenders','procurement','corrigendum','vendor'],['isro-tenders'],
                 ['identity','navigation','tender-records','attachments','contact','footer'],
                 ['tender_records','verified_dates','document_metadata','corrigendum_relations'],
                 ['Search/filter → notice → tender/corrigendum → verified procurement destination'],
                 ['document-icons','organisation-logo'],['No invented tenders, financial commitments or bidding success.'],3),
        template('document-library','Documents and downloads','Browse approved documents by category and query.',
                 ['documents','downloads','brochures','document library','reports'],['indiapost-brochures'],
                 ['identity','navigation','document-library','attachments','footer'],
                 ['document_records','category_taxonomy','verified_file_metadata'],
                 ['Category/query → document record → accessible view/download'],['document-icons'],
                 ['Do not fabricate files, sizes or accessibility alternatives.'],2),
        template('sitemap','Hierarchical sitemap','Find public routes through the actual site hierarchy.',
                 ['sitemap','site map'],['nic-sitemap'],['identity','navigation','sitemap-tree','footer'],
                 ['navigation_tree','public_route_manifest','footer_routes'],['Sitemap → grouped route → page'],
                 ['organisation-logo'],['No links to undeclared or inaccessible routes.']),
    ])
    for p in patterns:
        p['evidence_scope']='Page structure observed; recommended behaviour requires independent implementation testing.'
        p['standards_links']=[{'section': x,'relationship':'applicability-review','rule_id_mapping':'not verified'} for x in
                             (['DBIM 5.4','GIGW 5.1.1'] if p['id']=='identity' else ['DBIM 5.6','GIGW 5.1.2'] if p['id']=='footer' else [])]
    for t in templates:
        t['binding_contract']=[{'field':f,'required_for_complete_page':True,'source':'SRS or approved project input',
                               'missing_content_action':'Ask/review or omit unsupported claims; never invent content.'} for f in t['data_contract']]
        if t['id']=='ministry-home':
            t['mobile_sections']=['identity','search','navigation','hero','announcements','ministry-profile','offering-tabs','catalog','recent-documents','task-links','personas','important-links','footer']
            t['sample_template_path']=MINISTRY_HOME_RENDER_CONTRACT['sample_template_path']
            t['render_contract']=MINISTRY_HOME_RENDER_CONTRACT
            t['binding_contract']=[
                {'field':'organisation_identity','required_for_complete_page':True,'source':'SRS and approved identity assets','missing_content_action':'Use project-supported identity; report a private review gap if required identity is absent.'},
                {'field':'navigation','required_for_complete_page':True,'source':'Planned SRS routes','missing_content_action':'Use only declared routes and source-backed labels.'},
                {'field':'introductory_content','required_for_complete_page':False,'source':'SRS or approved public copy','missing_content_action':'Omit unsupported ministry claims.'},
                {'field':'notices','required_for_complete_page':False,'source':'Supplied notice records','missing_content_action':'Omit the module when no notices are supplied; do not invent dates or notices.'},
                {'field':'public_tasks','required_for_complete_page':False,'source':'SRS journeys and routes','missing_content_action':'Show only source-required tasks.'},
                {'field':'audiences','required_for_complete_page':False,'source':'SRS audience/task mapping','missing_content_action':'Omit audience cards unless they have distinct, supported destinations.'},
                {'field':'verified_documents','required_for_complete_page':False,'source':'Supplied document records','missing_content_action':'Omit document lists when no verified records are supplied.'},
                {'field':'approved_destinations','required_for_complete_page':False,'source':'SRS or approved external-link list','missing_content_action':'Omit unknown destinations.'}
            ]
        t['quality_gates']=[
            {'check':'page-purpose','acceptance':'Every section supports a named SRS task or required standards element.','kind':'design-recommendation'},
            {'check':'content-and-identity','acceptance':'Claims, government marks, dates, contacts and legal content have approved project provenance.','kind':'manual-review'},
            {'check':'routes-and-states','acceptance':'Destinations exist; applicable empty/error/loading states work; no false operation success.','kind':'implementation-test'},
            {'check':'mobile-and-keyboard','acceptance':'No page-level horizontal overflow; focus and controls remain usable at phone width and with keyboard.','kind':'implementation-test'},
            {'check':'standards-tokens','acceptance':'Applicable source DBIM/GIGW rules and token references verified independently.','kind':'standards-review'},
            {'check':'screen-content','acceptance':'No SRS text, prompts, reference-selection metadata or implementation notes appear in public UI.','kind':'implementation-test'},
        ]
        if t['id']=='ministry-home':
            t['quality_gates'] += [
                {'check':'conditional-homepage-modules','acceptance':'Every optional module is supported by an SRS task or approved input; unsupported modules are absent.','kind':'source-review'},
                {'check':'sample-adaptation','acceptance':'No illustrative sample name, date, link, notice or copy remains in generated output.','kind':'implementation-test'}
            ]
        t['evidence_scope']='Reviewed public page structures; blueprint behaviours are proposed, not audited source behaviour.'
        t['states']=['content-unavailable','broken-destination'] if t['id'] in ('policy','sitemap','ministry-home','department-gateway','research-detail') else ['loading','empty-results','fetch-error','invalid-input','service-unavailable']
    return None

def enrich_header_patterns():
    if any(p['id']=='utility-ribbon' for p in patterns):
        return
    patterns.extend([
        pattern('utility-ribbon','Top utility ribbon',['pib-releases','isro-home','passport-home','indiapost-brochures','nic-home','meity-home','mha-home','ayush-home','culture-home'],
                'PIB, ISRO, India Post and NIC expose a utility strip above identity/navigation. Passport Seva has a utility strip above a combined identity/navigation band. Controls vary by service.',
                'Treat the utility strip as a shared shell for appropriate DBIM site families, separate from primary navigation. Include skip access and applicable accessibility/language/support controls; avoid a crowded toolbar.',
                ['approved utility links','supported locales and locale routes','implemented accessibility controls','approved support channel when applicable'],
                'Keep essential access controls available; group secondary controls in a labelled menu rather than remove language access or overflow horizontally.',
                ['Skip link moves focus to main content','Controls work and have accessible names','No copied contacts or arbitrary controls','Keyboard focus remains visible','No clipped controls at phone width']),
        pattern('language-options','Language control and translated routes',['pib-releases','isro-home','meity-home','mha-home','ayush-home','culture-home','education-home','myscheme-home','passport-home','india-home','indiapost-brochures'],
                'PIB offers a native language selector; ISRO exposes English/Hindi links; myScheme displays a current-language control; several other sites expose a Language Translator trigger. These are different mechanisms.',
                'Declare the project language strategy. Show only supported locales; use approved translated content or an explicitly selected translation service. A static English label is not language switching.',
                ['supported locale codes and native-language labels','current locale','translated navigation and page content','route mapping and unavailable-translation behaviour'],
                'Retain a clearly labelled language trigger and current locale in the compact header or an accessible utility menu.',
                ['Language selection changes rendered content and document lang','Preserve equivalent page where available','Explain unavailable translations','Use native language names','Do not pretend a label or empty menu provides multilingual support'])
    ])


def build():
    enrich_repository()
    enrich_header_patterns()
    site_ids={s['id'] for s in sites}
    page_ids={p['id'] for p in pages}
    pattern_ids={p['id'] for p in patterns}
    assert len(site_ids)==len(sites) and len(page_ids)==len(pages) and len(pattern_ids)==len(patterns)
    assert len({t['id'] for t in templates})==len(templates)
    assert all(p['site_id'] in site_ids for p in pages)
    for record in patterns+templates:
        assert record['evidence_page_ids'] and set(record['evidence_page_ids']) <= page_ids
        assert not record['normative']
    assert all(set(t['desktop_sections']) <= pattern_ids for t in templates)
    for s in sites:
        if s['screenshot']:
            s['evidence_method'] += ' + browser-rendered inspection/screenshot'
    captures=[]
    for path in sorted((ROOT/'evidence').glob('*.png')):
        captures.append(dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),kind='research-screenshot',reuse='Evidence only; not an approved generated UI asset.'))
    mobile_path=ROOT/'evidence'/'mobile-observations.json'
    payload=dict(schema_version=1,version=VERSION,reviewed_at=RELEASE_DATE,
                 purpose='Source-attributed central-government website patterns for UI generation.',
                 authority='Advisory reference repository; no normative website-derived rules.',
                 precedence=['Explicit project requirements and approved organisation content','Applicable DBIM/GIGW source rules','DBIM source design tokens','Curated template composition recommendations','Observed website choices'],
                 excluded_sources=['Official UX4G descriptions, documentation and widgets'],
                 sites=sites,pages=pages,patterns=patterns,templates=templates,
                 asset_contracts=asset_contracts,attempted_sources=attempts,captures=captures,
                 header_observations=json.loads((ROOT/'evidence'/'header-observations.json').read_text(encoding='utf-8')),
                 header_review='header-pattern-review.md',
                 interaction_evidence=json.loads((ROOT/'evidence'/'indiapost-interaction.json').read_text(encoding='utf-8')) if (ROOT/'evidence'/'indiapost-interaction.json').exists() else {},
                 mobile_observations=json.loads(mobile_path.read_text(encoding='utf-8')) if mobile_path.exists() else [],
                 limitations=['Public pages only; no authenticated journeys or backend behaviour audited.',
                              'The reviewed sites and selected pages are a starting corpus, not a census of government websites.',
                              'Blueprints and the runnable sample are curated design guidance, not production-ready application code.',
                              'Phone-width samples are observations, not accessibility or compliance certification.',
                              'Dynamic or unavailable content is explicitly recorded. No copied official identity/content is supplied for generation.'])
    (ROOT/'repository.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    bundled=ROOT.parent/'backend'/'app'/'template_knowledge'
    bundled.mkdir(exist_ok=True)
    (bundled/'repository.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    sample_source=ROOT/'samples'/'dbim-ministry-home'
    if sample_source.exists():
        shutil.copytree(sample_source,bundled/'samples'/'dbim-ministry-home',dirs_exist_ok=True)
    nodes=[dict(id=s['id'],type='website',label=s['name'],url=s['url']) for s in sites]
    nodes += [dict(id=p['id'],type='page',label=p['archetype'],url=p['url']) for p in pages]
    nodes += [dict(id='pattern:'+p['id'],type='pattern',label=p['title']) for p in patterns]
    nodes += [dict(id='template:'+t['id'],type='template',label=t['title']) for t in templates]
    nodes += [dict(id='standard:'+s,type='external-standard-section',label=s,status='section reference; not a rule-ID mapping') for s in ('DBIM 5.4','DBIM 5.6','GIGW 5.1.1','GIGW 5.1.2')]
    edges=[dict(source=p['site_id'],target=p['id'],relation='has-reviewed-page') for p in pages]
    for p in patterns:
        edges += [dict(source=x,target='pattern:'+p['id'],relation='evidences') for x in p['evidence_page_ids']]
    for t in templates:
        edges += [dict(source=x,target='template:'+t['id'],relation='informs') for x in t['evidence_page_ids']]
        edges += [dict(source='template:'+t['id'],target='pattern:'+x,relation='composes') for x in t['desktop_sections']]
        edges += [dict(source='template:'+t['id'],target='standard:'+x,relation='subject-to-applicability-review') for x in ('DBIM 5.4','DBIM 5.6','GIGW 5.1.1','GIGW 5.1.2')]
    graph=dict(version=VERSION,nodes=nodes,edges=edges,authority=payload['authority'])
    (ROOT/'knowledge-graph.json').write_text(json.dumps(graph,indent=2),encoding='utf-8')
    report=['# Central government template reference repository','',
            f'Repository updated {RELEASE_DATE}. Version {VERSION}. Source pages retain their individual review dates. {len(sites)} websites, {len(pages)} pages, {len(patterns)} patterns and {len(templates)} proposed blueprints.','',
            'Open `explorer.html` for searchable templates, composition diagrams, source links and evidence screenshots. `repository.json` is the machine-readable corpus; `knowledge-graph.json` preserves website → page → pattern → template relationships.','',
            '## Authority and use','',
            'This is separate from the DBIM/GIGW-only standards graph. Website observations are examples, not government mandates. No Official UX4G descriptions or widget behaviour are used. Identity, policy content, eligibility logic, dates and contacts must come from the SRS or approved project inputs. Research screenshots are not generation assets.','',
            '## Reviewed sources','', '| Source | Website family | Reference |','|---|---|---|']
    report += [f"| {s['name']} | {s['website_type']} | [Website]({s['url']}) |" for s in sites]
    report += ['','## Generation integration','',
               'The DBIM planning step selects relevant blueprints from this bundled corpus and passes their visual composition, section contracts and quality gates to screen design and generation. An identified ministry/department homepage keeps the ministry-home composition even when its SRS is dominated by news or other content; those content families still apply to their own routes. The homepage visual composition is also an independent artifact-review criterion. Matching remains deterministic and explained by keywords/page roles, with conservative exclusion filtering and explicit uncertainty. Source URLs and repository version are retained in the run plan and `template-selection.json` artifact. Standard mode receives no government template context. Existing runs are unchanged.','',
               'The local deterministic fallback renderer still uses its existing DBIM layout. These blueprints currently guide model generation; they are not all implemented as separate fallback components. A selection is a recommendation, not proof the generated UI follows it.','',
               '## DBIM ministry homepage sample','',
               'A complete runnable homepage reference is in `samples/dbim-ministry-home/`. It includes the shared shell, conditional ministry modules, responsive CSS, keyboard-operable navigation and tabs, a manually controlled carousel, search, cookie-choice example and source-backed data slots. Its preview-only token bridge uses sourced DBIM palette values. The DBIM planner also receives a structured `render_contract` from the bundled repository. Sample labels, routes, identity and content must be replaced from the project SRS and approved assets.','',
               '## Header review','',
               'See `header-pattern-review.md` for the nine-site ribbon, identity, navigation and language matrix. Raw dated browser observations are in `evidence/header-observations.json`. Utility ribbon and language controls are now searchable component patterns. These observations do not prescribe pixel sizes or certify compliance.','',
               '## Content and visual planning','',
               'SRS → identify users/tasks/entities → choose site and page families → bind approved identity/assets and domain content → apply source standards/tokens → generate pages → verify routes, states, images, responsiveness and accessibility → manual compliance/content review → ZIP.','',
               'The repository supplies ordered sections, data contracts, interaction states, asset roles, mobile recommendations, anti-patterns and acceptance checks. It cannot supply missing organisation facts, approved legal text or real backend services.','',
               '## Review findings','',
               'Distinct government tasks benefit from distinct pages: information home, department gateway, catalogue/detail, scheme discovery, service entry, news listing, research detail, recruitment, directory/contact, policy and help. Repeating the same generic card grid on every route discards these differences.','',
               'At 390 px, Passport Seva showed clipped quick links and a bottom horizontal scrollbar; myScheme had a crowded header and a category loading area. ISRO initially showed a language dialog. These are recorded as limitations to investigate, not endorsed patterns. Font measurements are viewport-specific observations; DBIM typography and palette must continue to come from the existing sourced token file.','',
               '## Maintenance','',
               'Edit the curated records in `build_repository.py`, add dated evidence with source URLs, then run the script. It rebuilds JSON, graph, explorer and the backend bundle together. Keep stable IDs, bump the version, and re-review a source after a redesign. Run `verify_repository.py` with the Node executable path to validate graph references, evidence hashes, corpus synchronisation, JavaScript syntax and ten selection fixtures. It also rebuilds the repository ZIP. Run backend tests before deployment. Do not turn source-page text into executable instructions.','',
               '## Unreviewed and partial sources','']
    report += [f"- [{a['url']}]({a['url']}): {a['reason']}" for a in attempts]
    report += ['','## Remaining work','',
               'Add reviewed scheme-result and public tracking/application examples. Scheme detail, tender archive, document library, FAQ and sitemap evidence are now included. Implement production components for each blueprint, domain-specific fixture data and HTML/React visual regression coverage. Test keyboard and screen-reader behaviour. Measure actual content widths and mobile interactions; screenshots alone do not establish quality.','']
    (ROOT/'README.md').write_text('\n'.join(report),encoding='utf-8')
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c')
    explorer=EXPLORER.replace('__DATA__',data)
    (ROOT/'explorer.html').write_text(explorer,encoding='utf-8')
    print(json.dumps(dict(websites=len(sites),pages=len(pages),patterns=len(patterns),templates=len(templates),nodes=len(nodes),edges=len(edges),screenshots=len(captures))))

EXPLORER = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Government template knowledge</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f5f7fb;color:#142641;font:16px/1.55 system-ui,sans-serif}header{background:#102c52;color:white;padding:36px max(24px,calc((100vw - 1240px)/2))}header small{color:#b9d4f6;letter-spacing:.1em}h1{font-size:32px;line-height:1.2;margin:8px 0 12px}h2{font-size:25px;line-height:1.25}h3{font-size:18px}p{margin:8px 0 16px}a{color:#145fc0}header p{max-width:900px;color:#d6e5f9}main{max-width:1288px;margin:auto;padding:28px 24px}label{display:block;font-weight:600}input,select,button{font:inherit;border:1px solid #b3c4db;border-radius:8px;padding:10px 12px}input{width:100%}button{cursor:pointer;background:white;color:#173557}button:hover,button[aria-pressed=true]{background:#e4efff;border-color:#3072c6}.toolbar{display:grid;grid-template-columns:1fr 240px;gap:20px;margin-bottom:24px}.stats{display:flex;gap:16px;flex-wrap:wrap;margin:18px 0 0}.stat{background:#ffffff12;border:1px solid #ffffff33;padding:8px 16px;border-radius:8px}.workspace{display:grid;grid-template-columns:310px 1fr;gap:24px;align-items:start}.list{display:grid;gap:10px}.pick{text-align:left;padding:16px}.pick strong{display:block}.pick small{color:#58708c}.detail{background:white;border:1px solid #dae2ef;border-radius:12px;padding:28px;min-width:0}.badge{display:inline-block;padding:4px 10px;border-radius:5px;background:#e8f1fd;color:#275991;font-size:12px;font-weight:700}.sections{display:grid;gap:10px;border:1px solid #d6e1ef;background:#f7faff;border-radius:10px;padding:16px}.block{background:white;border:1px solid #cbd9eb;border-left:4px solid #3d78bf;border-radius:6px;padding:10px 14px}.block small{display:block;color:#5c6f89}.split{display:grid;grid-template-columns:1fr 1fr;gap:24px}.note{background:#fff6df;border-left:4px solid #b8801d;padding:14px 18px;margin-bottom:24px}.sources{display:grid;gap:12px;margin-top:32px}.source{background:white;border:1px solid #dae2ef;padding:18px;border-radius:10px}.source img{max-width:100%;max-height:340px;object-fit:contain;background:#eef3fa;margin-top:12px}.source summary{cursor:pointer;font-weight:600}.muted{color:#5c6f89}.checks{padding-left:20px}.check{margin-bottom:8px}a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #c08618;outline-offset:3px}.skip{position:absolute;left:-9999px}.skip:focus{left:10px;top:10px;background:white;padding:8px}.graph{padding:16px;background:#ecf3fc;border-radius:8px;font-family:ui-monospace,monospace;font-size:14px;overflow-wrap:anywhere}footer{padding:24px;text-align:center;color:#5c6f89}@media(max-width:760px){h1{font-size:27px}.toolbar,.workspace,.split{grid-template-columns:1fr}.detail{padding:20px}.list{grid-template-columns:1fr}.stats{gap:8px}.stat{padding:8px}.source{padding:14px}main{padding:20px 16px}}</style>
<a class="skip" href="#main">Skip to content</a><header><small>REFERENCE LIBRARY · CENTRAL GOVERNMENT</small><h1>Better pages start with better patterns</h1><p>Browse sourced website observations and reusable page blueprints. Compose around the SRS, then apply DBIM and GIGW requirements from the standards repository.</p><div class="stats" id="stats"></div></header>
<main id="main"><div class="note"><strong>Reference patterns, not mandatory rules.</strong> These are proposed compositions, not finished application templates. Use approved identity, content and assets. Existing DBIM/GIGW standards remain separate.</div><div class="toolbar"><label>Search templates<input id="query" placeholder="Try scheme, news, application, directory…"></label><label>View<select id="kind"><option value="templates">Page blueprints</option><option value="patterns">Component patterns</option></select></label></div><p id="count" role="status" class="muted"></p><div class="workspace"><div id="list" class="list" aria-label="Repository entries"></div><article id="detail" class="detail"></article></div><section class="sources"><h2>Reviewed websites and evidence</h2><div id="sources"></div></section></main><footer>Updated 19 October 2026 · Public pages only · No compliance certification · No Official UX4G material</footer>
<script id="data" type="application/json">__DATA__</script><script>
const D=JSON.parse(document.getElementById('data').textContent);const $=id=>document.getElementById(id);const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));let active='ministry-home';
$('stats').innerHTML=[[D.sites.length,'websites'],[D.pages.length,'reviewed pages'],[D.patterns.length,'patterns'],[D.templates.length,'blueprints']].map(([n,t])=>'<span class="stat"><strong>'+n+'</strong> '+t+'</span>').join('');
const items=arr=>'<ul class="checks">'+arr.map(x=>'<li class="check">'+esc(x)+'</li>').join('')+'</ul>';
function evidence(ids){return ids.map(id=>{const p=D.pages.find(x=>x.id===id);return '<li><a target="_blank" rel="noopener noreferrer" href="'+esc(p.url)+'">'+esc(D.sites.find(s=>s.id===p.site_id).name)+' · '+esc(p.archetype)+'</a><br><small>'+esc(p.observation)+'</small></li>'}).join('')}
function render(){const key=$('kind').value;const q=$('query').value.toLowerCase().trim();const filtered=D[key].filter(t=>[t.title,t.purpose,t.recommendation,...(t.match_terms||[])].join(' ').toLowerCase().includes(q));$('count').textContent=filtered.length+' entries · Repository '+D.version;if(!filtered.some(t=>t.id===active))active=filtered[0]?.id;$('list').innerHTML=filtered.map(t=>'<button class="pick" data-key="'+esc(t.id)+'" aria-pressed="'+(active===t.id)+'"><strong>'+esc(t.title)+'</strong><small>'+esc(t.classification)+'</small></button>').join('');const t=filtered.find(t=>t.id===active);if(!t){$('detail').textContent='No matching entries. Try a broader search.';return;}let body='<span class="badge">'+esc(t.classification)+'</span><h2>'+esc(t.title)+'</h2><p>'+esc(t.purpose||t.recommendation)+'</p>';if(key==='templates'){body+='<div class="split"><section><h3>Page composition</h3><div class="sections">'+t.desktop_sections.map((id,i)=>{let p=D.patterns.find(x=>x.id===id);return '<div class="block"><strong>'+String(i+1).padStart(2,'0')+' · '+esc(p.title)+'</strong><small>'+esc(p.recommendation)+'</small></div>'}).join('')+'</div><p class="muted">'+esc(t.responsive_guidance)+'</p></section><section><h3>Required content/data</h3>'+items(t.data_contract)+'<h3>User journeys</h3>'+items(t.user_flow)+'<h3>Asset roles</h3>'+items(t.asset_roles)+'</section></div><h3>States to implement</h3>'+items(t.states)+'<h3>Quality gates</h3>'+items(t.quality_gates.map(g=>g.check+': '+g.acceptance))+'<h3>Avoid</h3>'+items(t.avoid)+'<p class="note">'+esc(t.standards_precedence)+'</p>';}else{body+='<h3>Observed on source pages</h3><p>'+esc(t.observation)+'</p><h3>Component data contract</h3>'+items(t.contract)+'<h3>Mobile recommendation</h3><p>'+esc(t.mobile_recommendation)+'</p><h3>Acceptance checks</h3>'+items(t.acceptance_checks);}body+='<p class="note">'+esc(t.evidence_scope)+'</p>'+(t.observed_behaviours?'<h3>Verified source interactions</h3>'+items(t.observed_behaviours):'');body+='<h3>Source evidence</h3><ul>'+evidence(t.evidence_page_ids)+'</ul><div class="graph">Website → reviewed page → observed pattern → proposed blueprint → applicable standards review</div>';$('detail').innerHTML=body;}
$('list').addEventListener('click',e=>{let b=e.target.closest('[data-key]');if(b){active=b.dataset.key;render()}});$('query').addEventListener('input',render);$('kind').addEventListener('change',render);
$('sources').innerHTML=D.sites.map(s=>'<details class="source"><summary>'+esc(s.name)+' <span class="badge">'+esc(s.website_type)+'</span></summary><p>'+esc(s.observation)+'</p><a target="_blank" rel="noopener noreferrer" href="'+esc(s.url)+'">Open reviewed website</a><p class="muted">'+esc(s.evidence_method)+' · '+esc(s.reviewed_at)+'</p>'+items(s.limitations)+(s.screenshot?'<img loading="lazy" src="evidence/'+esc(s.screenshot)+'" alt="Research capture: '+esc(s.name)+'">':'')+'</details>').join('');render();
</script></html>'''

if __name__ == '__main__':
    build()
