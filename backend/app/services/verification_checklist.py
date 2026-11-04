"""Source-linked verification procedures; coverage is separate from conformity.

Procedures are application review instructions, not additional normative rules.
The complete extracted source block remains the acceptance criterion, including
its exceptions, figures and distinction between mandates/recommendations.
"""
from collections import Counter, defaultdict


# Each GIGW statement has a review task, evidence to retain and review owner.
# Automated checks can support these tasks; they do not close the whole clause.
GIGW_TASKS = {
 '5.1.1': ('Compare emblem/logo ratio, colour and placement against approved artwork and entitlement.', 'Approved identity artwork and entitlement; screenshots and dimensions.', 'Identity owner'),
 '5.1.2': ('Inspect ownership information on the homepage and every important entry page; confirm the named owner.', 'Entry-page screenshots and approved ownership statement.', 'Content owner'),
 '5.1.3': ('Inventory reproduced third-party documents and check that their sources are identified.', 'Document inventory with attribution and source links.', 'Content owner'),
 '5.1.4': ('Check permission for every copyrighted item against the material actually published.', 'Rights register and permission/licence records.', 'Content owner'),
 '5.1.5': ('Inspect the displayed update/review date and compare it with the actual content review record.', 'Homepage screenshot and dated review/change record.', 'Content owner'),
 '5.1.6': ('Inspect every downloadable item for the required title, size, format and usage information.', 'Download inventory and metadata screenshots.', 'Content reviewer'),
 '5.1.7': ('Review each listed content type for all information prescribed in the source clause and its referenced sections.', 'Content-type inventory and completed field comparison.', 'Content reviewer'),
 '5.1.8': ('Compare expiry dates with published announcements, tenders, recruitment notices, news and releases.', 'Publication/expiry register and removal or archival records.', 'Content owner'),
 '5.1.9': ('Compare About Us content with the required organisational information; verify factual accuracy.', 'Approved organisational information and page comparison.', 'Content owner'),
 '5.1.10': ('Check Contact Us details, important functionaries and the prescribed information for completeness and accuracy.', 'Approved contact directory and page screenshots.', 'Content owner'),
 '5.1.11': ('Exercise the feedback form in a test environment and trace acknowledgement, routing and response handling.', 'Form test results and approved response workflow/SLA records.', 'Service owner'),
 '5.1.12': ('Inspect required National Portal and relevant government links; verify destinations.', 'Link inventory, location screenshots and destination test results.', 'Website tester'),
 '5.1.13': ('Test every route, key interaction and regional-language font in the supported browser/OS matrix.', 'Browser/OS/version matrix, screenshots and test results.', 'Website tester'),
 '5.1.14': ('Open Help from every route and confirm it describes the actual website functions.', 'Route-to-Help tests and reviewed help content.', 'Website tester'),
 '5.1.15': ('Inspect CSS usage and test responsive layouts across widths and orientations.', 'Stylesheet inspection and responsive screenshots.', 'Website tester'),
 '5.1.16': ('Disable stylesheets in a test browser and verify readable content and meaningful reading order.', 'Unstyled screenshots and reading-order results.', 'Accessibility reviewer'),
 '5.1.17': ('Inspect each document title, language and prescribed metadata; check that values describe the page.', 'Per-route metadata inventory and content review.', 'Website tester'),
 '5.1.18': ('Compare every homepage/subpage content requirement in the referenced guidelines with the planned and generated routes.', 'SRS-to-source-requirement-to-page comparison, including missing content.', 'Content reviewer'),
 '5.1.19': ('Inspect all data-table relationships, headers and markup; verify screen-reader navigation.', 'Table inventory, DOM inspection and screen-reader results.', 'Accessibility reviewer'),
 '5.1.20': ('Print each distinct page layout to A4 and inspect clipping, reading order and required content.', 'A4 print/PDF samples and layout review.', 'Website tester'),
 '5.1.21': ('Verify the production domain and the organisation-category exceptions stated in the source.', 'Production domain/DNS and authorised organisation category.', 'Deployment owner'),
 '5.1.22': ('Determine applicable government-platform integrations, then test their approved production or sandbox workflows.', 'Integration applicability decisions, configuration and end-to-end results.', 'Integration owner'),
 '5.1.23': ('Compare identity, navigation and interaction conventions across all applicable digital touchpoints.', 'Touchpoint inventory and consistency review.', 'Design reviewer'),
 '5.1.24': ('Determine applicable social-media integration and verify links or embedded workflows.', 'Approved official account list and integration tests.', 'Content owner'),
 '5.1.25': ('Review spelling, grammar and meaning in every supported language with a competent language reviewer.', 'Language review results and approved corrections.', 'Language reviewer'),
 '5.2.1': ('Inventory non-text content and assess equivalent alternatives, decorative exceptions and accessible names.', 'Media inventory, alternatives and screen-reader review.', 'Accessibility reviewer'),
 '5.2.2': ('Review prerecorded audio-only/video-only alternatives and the source exceptions.', 'Media inventory and equivalent transcript/alternative comparison.', 'Accessibility reviewer'),
 '5.2.3': ('Play all prerecorded synchronised media and assess caption accuracy and synchronisation.', 'Caption files and playback review results.', 'Accessibility reviewer'),
 '5.2.4': ('Compare time-based media with its alternative/audio description and apply the source exceptions.', 'Media-to-alternative comparison.', 'Accessibility reviewer'),
 '5.2.5': ('Verify caption provision during live audio in synchronised media.', 'Live-media caption workflow and representative recordings/tests.', 'Accessibility reviewer'),
 '5.2.6': ('Play prerecorded synchronised video and verify required audio descriptions.', 'Audio-description track and playback review.', 'Accessibility reviewer'),
 '5.2.7': ('Compare visual relationships with semantic headings, lists, tables and form associations.', 'DOM/accessibility-tree and screen-reader comparison.', 'Accessibility reviewer'),
 '5.2.8': ('Compare DOM/screen-reader sequence with the meaningful visual reading sequence.', 'Reading-order review for every distinct layout.', 'Accessibility reviewer'),
 '5.2.9': ('Review instructions for reliance solely on sensory characteristics such as location, shape or sound.', 'Instruction inventory and corrected text.', 'Accessibility reviewer'),
 '5.2.10': ('Test portrait and landscape operation; document any essential-orientation exception.', 'Orientation screenshots and interaction tests.', 'Website tester'),
 '5.2.11': ('Inspect the programmatically identified purpose of each user-information input.', 'Input inventory and purpose/autocomplete inspection.', 'Accessibility reviewer'),
 '5.2.12': ('Review errors, charts, links and status indications with colour removed; verify another identifying cue.', 'Colour-independent screenshots and semantic review.', 'Accessibility reviewer'),
 '5.2.13': ('Test autoplay audio duration and available pause/stop/volume mechanisms against the source.', 'Audio playback and control test results.', 'Website tester'),
 '5.2.14': ('Measure text contrast in normal, hover, focus, selected, error and disabled states; review image-text and source exceptions.', 'Foreground/background ratios, font metrics, states and exception rationale.', 'Accessibility reviewer'),
 '5.2.15': ('Resize text to the source-required level and check every route and control for loss of content or function.', 'Text-resize screenshots and interaction results.', 'Website tester'),
 '5.2.16': ('Inventory images of text and determine whether real text can provide the same presentation under the source exceptions.', 'Image-text inventory and necessity/exception decisions.', 'Accessibility reviewer'),
 '5.2.17': ('Check reflow at the source-required dimensions, including vertical-language and essential two-dimensional exceptions.', 'Reflow measurements, screenshots and exception decisions.', 'Website tester'),
 '5.2.18': ('Measure control/graphical-object contrast against adjacent colours in each applicable state and review exceptions.', 'Control-state contrast ratios and exception rationale.', 'Accessibility reviewer'),
 '5.2.19': ('Override text spacing to the source values and test for clipping, overlap or lost functionality.', 'Spacing overrides, screenshots and interaction results.', 'Website tester'),
 '5.2.20': ('Exercise hover/focus-triggered content for dismissibility, hoverability and persistence, with source exceptions.', 'Tooltip/menu/popover state tests.', 'Website tester'),
 '5.2.21': ('Operate every feature using only the keyboard, including menus, dialogs, forms, carousels and error recovery.', 'Feature-by-feature keyboard test matrix.', 'Accessibility reviewer'),
 '5.2.22': ('Enter and leave every component using the keyboard; verify there is no keyboard trap.', 'Component entry/exit and focus-restoration tests.', 'Accessibility reviewer'),
 '5.2.23': ('Inventory single-character shortcuts and test the required disable/remap/focus safeguards.', 'Shortcut inventory and safeguard results.', 'Accessibility reviewer'),
 '5.2.24': ('Inventory time limits; test the required adjustment/extension/disable mechanisms and exceptions.', 'Timeout workflow tests and exception decisions.', 'Service tester'),
 '5.2.25': ('Test moving, blinking, scrolling and auto-updating content for the required pause/stop/hide controls and exceptions.', 'Motion/update inventory and control tests.', 'Website tester'),
 '5.2.26': ('Inspect flashing media and animations against the source frequency/threshold rules.', 'Media/animation analysis and specialist threshold evidence where needed.', 'Accessibility reviewer'),
 '5.2.27': ('Use bypass mechanisms with the keyboard and confirm focus reaches the intended content.', 'Skip-link/landmark tests on each repeated layout.', 'Accessibility reviewer'),
 '5.2.28': ('Compare each page title with its actual topic or purpose, including client-side route changes.', 'Route/title inventory and semantic review.', 'Content reviewer'),
 '5.2.29': ('Traverse each route/state and verify focus order preserves meaning and operation.', 'Focus-order and dialog restoration test results.', 'Accessibility reviewer'),
 '5.2.30': ('Review link purpose from its accessible text and allowed context, including repeated generic link labels.', 'Link inventory and screen-reader contextual review.', 'Accessibility reviewer'),
 '5.2.31': ('Verify multiple page-location methods and identify process-step exceptions from the source.', 'Navigation/search/sitemap tests and exception decisions.', 'Website tester'),
 '5.2.32': ('Compare headings and labels with the content or input purpose they describe.', 'Heading/label inventory and semantic review.', 'Content reviewer'),
 '5.2.33': ('Traverse every keyboard-operable control and inspect the visible focus indicator in all relevant states.', 'Focus screenshots and complete traversal results.', 'Accessibility reviewer'),
 '5.2.34': ('Test multipoint/path gestures using a single-pointer alternative; review essential exceptions.', 'Gesture inventory and alternative interaction tests.', 'Website tester'),
 '5.2.35': ('Test pointer cancellation, activation timing, undo/reversal and source exceptions.', 'Pointer action/abort/undo test matrix.', 'Website tester'),
 '5.2.36': ('Compare visible labels with computed accessible names, including symbols and translated labels.', 'Visible-label/accessibility-name pairs and comparison.', 'Accessibility reviewer'),
 '5.2.37': ('Identify motion-operated functions and test UI alternatives and motion-disable mechanisms.', 'Motion-function inventory and alternative tests.', 'Website tester'),
 '5.2.38': ('Inspect the default document language on each route and after language switching.', 'Rendered document language inventory.', 'Accessibility reviewer'),
 '5.2.39': ('Inspect language changes within passages and apply the proper-name/technical-term exceptions.', 'Passage-language markup and language review.', 'Language reviewer'),
 '5.2.40': ('Focus every component and verify it does not unexpectedly change context.', 'Focus-triggered interaction test results.', 'Website tester'),
 '5.2.41': ('Change component settings and check context changes against the prior-warning/source conditions.', 'Setting-change tests and warning text.', 'Website tester'),
 '5.2.42': ('Compare repeated navigation order across routes and supported languages.', 'Route/language navigation-order comparison.', 'Website tester'),
 '5.2.43': ('Compare names and identification of controls with the same function across routes.', 'Cross-route component naming inventory.', 'Accessibility reviewer'),
 '5.2.44': ('Submit invalid test data and verify the erroneous field and error are identified in text.', 'Form/error-state test results.', 'Service tester'),
 '5.2.45': ('Inspect every input for adequate labels, instructions and required-format guidance.', 'Input/instruction inventory and usability review.', 'Content reviewer'),
 '5.2.46': ('Exercise known input errors and verify useful correction suggestions with the source exceptions.', 'Error/suggestion matrix and exception decisions.', 'Service tester'),
 '5.2.47': ('Identify consequential transactions/data changes and test required review, correction, confirmation or reversibility.', 'Transaction inventory and prevention/recovery tests in a sandbox.', 'Service owner'),
 '5.2.48': ('Validate markup parsing, nesting, identifiers and the requirements stated in this GIGW edition.', 'Source validation results; do not substitute a different standard edition.', 'Website tester'),
 '5.2.49': ('Inspect names, roles, values and state-change notifications for every native/custom component.', 'Accessibility-tree and assistive-technology interaction results.', 'Accessibility reviewer'),
 '5.2.50': ('Trigger status messages and verify assistive technology announces them without moving focus unnecessarily.', 'Live-region/status-message and screen-reader tests.', 'Accessibility reviewer'),
 '5.3.1': ('Verify current security-audit clearance covers the actual deployed application and required authority.', 'Valid audit clearance, scope, date and release/deployment match.', 'Security owner'),
 '5.3.2': ('Review deployed hosting protections for confidentiality, integrity and availability.', 'Hosting/security configuration, operational assurance and test records.', 'Security owner'),
 '5.3.3': ('Verify the prescribed security/privacy policies and contingency plan are defined and approved.', 'Approved policies, contingency plan and publication mapping.', 'Security owner'),
 '5.4.1': ('Verify appointment and responsibilities of the Web Information Manager.', 'WIM nomination and responsibility records.', 'Organisation owner'),
 '5.4.2': ('Check official stationery and publicity for promotion of the website address.', 'Representative approved stationery/publicity samples.', 'Organisation owner'),
 '5.4.3': ('Compare every prescribed policy/plan with WIM approval and implemented procedures.', 'Policy inventory, approval records and implementation evidence.', 'Web Information Manager'),
 '5.4.4': ('Review external-link indications and the operational mechanism for checking linked-content accuracy.', 'Link samples, approved review procedure and review records.', 'Content owner'),
 '5.4.5': ('Review content for offensive/discriminatory material and verify moderation/approval controls.', 'Content review and moderation/approval records.', 'Content owner'),
 '5.4.6': ('Compare language versions and publication timestamps for simultaneous updates.', 'Translation comparison and release/update history.', 'Language/content owner'),
 '5.4.7': ('Test internal/external links and error destinations; verify ongoing monitoring.', 'Link test results and monitoring/review records.', 'Website owner'),
 '5.4.8': ('Follow links and verify no destination is an under-construction page.', 'Destination inventory and content review.', 'Website tester'),
 '5.4.9': ('Inspect all downloadable documents and test accessibility in the provided formats.', 'Document inventory and accessibility test results.', 'Accessibility reviewer'),
 '5.4.10': ('Test the language selector, Unicode rendering and complete bilingual content against approved translations.', 'Language-switch tests, Unicode/font checks and approved content comparison.', 'Language reviewer'),
}

# Technical checks are feasible for these clauses but are never presumed to
# exist merely because a manual procedure is available.
GIGW_MANUAL = {'5.1.3','5.1.4','5.1.7','5.1.8','5.1.9','5.1.23','5.1.25',
              '5.2.2','5.2.3','5.2.4','5.2.5','5.2.6','5.2.9','5.2.16','5.2.32','5.2.39',
              '5.3.1','5.3.2','5.4.1','5.4.2','5.4.3','5.4.5','5.4.6'}
GIGW_EXTERNAL = {'5.1.3','5.1.4','5.1.8','5.1.21','5.1.22','5.3.1','5.3.2','5.3.3',
                '5.4.1','5.4.2','5.4.3','5.4.4','5.4.5','5.4.6','5.4.7'}
KNOWN_AUTOMATION = {
    ('DBIM',ref) for ref in ('2.1','4.1','4.3.1','4.3.2','5.4','5.6','6.1.1','7.5.1')
} | {('GIGW',ref) for ref in ('5.1.16','5.1.20','5.2.1','5.2.14','5.2.15','5.2.17','5.2.19','5.2.21','5.2.38','5.2.49','5.4.10')}

DBIM_PLANS = {
 'reference': ('Read the scope/objectives and apply them when determining website applicability; do not score introductory information as a technical failure.', 'Recorded website scope and organisation category.', 'Standards reviewer'),
 'colors': ('Inventory rendered colours by role and compare selected-group, shade, functional usage and contrast with this source block and its figures.', 'Colour/role inventory, computed values, screenshots and selected palette.', 'Design reviewer'),
 'icons': ('Inventory every icon; compare size, format, style consistency, colour, toolkit provenance and contextual meaning with this block.', 'Icon catalogue, asset provenance, dimensions and usage screenshots.', 'Design/asset reviewer'),
 'typography': ('Compare computed fonts, language glyphs, sizes, weight, alignment, case and text roles with the relevant source tables/figures.', 'Font assets, computed-style inventory and multilingual viewport screenshots.', 'Design/language reviewer'),
 'identity': ('Select the applicable identity/header variant and compare artwork, dimensions, spacing, colours and required elements with the source figure.', 'Approved ministry/department names, artwork, emblem entitlement and measured screenshots.', 'Identity owner'),
 'footer': ('Check every prescribed footer item, colour, ownership lineage, destination and actual update date on each layout.', 'Footer screenshots, destination tests, approved ownership and content-update records.', 'Content/design reviewer'),
 'imagery': ('Inventory images and compare file size, alternatives, headshot treatment and visual-quality guidance with the source block.', 'Image assets/byte sizes, screenshots, alt-text review and any approved portraits.', 'Asset/content reviewer'),
 'licensing': ('Verify permission/licensing for each published image against its actual use.', 'Asset rights register and permission/licence records.', 'Asset owner'),
 'content': ('Compare information architecture, grouping, tone, text and content completeness with the SRS, this source block and its referenced examples.', 'SRS-to-page inventory, approved content and editorial review.', 'Content reviewer'),
 'responsive': ('Test the source mobile optimisation requirements across widths, orientations, text resize and touch interactions.', 'Responsive screenshots and interaction tests.', 'Website tester'),
 'seo': ('Inspect prescribed metadata and discovery features; confirm the actual production indexing configuration where needed.', 'Per-route metadata and production discovery/indexing evidence.', 'Website/deployment owner'),
 'lifecycle': ('Compare content ownership, review, approval, updating and archival practices with the source process.', 'Approved lifecycle workflow and dated publication/review/archival records.', 'Content owner'),
 'ccps': ('Confirm applicability and compare banner/post/overlay location, order, size and behaviour with the source; verify approved content and CCPS integration.', 'Approved CCPS content, placement measurements and integration/subscription evidence.', 'Content/integration owner'),
 'language': ('Test language selection and visibility, Unicode/font rendering, navigation consistency and the meaning/completeness of every supported translation.', 'Route/language matrix, switch tests and approved translations.', 'Language reviewer'),
 'consent': ('Inspect cookies/storage and exercise consent, rejection, withdrawal and personalisation states against the source conditions.', 'Cookie/storage inventory, consent-state tests and approved privacy/personalisation policy.', 'Privacy/service owner'),
 'accessibility': ('Review all corresponding GIGW accessibility checklist items with keyboard and assistive technology, including states not covered by automation.', 'Accessibility test matrix, automated findings and manual/screen-reader results.', 'Accessibility reviewer'),
 'search': ('Compare search visibility, input, results, empty/error states and navigation with this source block; use representative SRS queries.', 'Search test cases, result relevance and accessibility review.', 'Website tester'),
 'performance': ('Measure the source performance requirements on representative devices/networks and inspect rendering, caching, scripts and deployed infrastructure.', 'Performance traces/metrics, device/network conditions and deployment configuration.', 'Performance/deployment owner'),
 'analytics': ('Confirm permitted analytics, consent and data handling; review the source metrics, reporting and operational review process.', 'Approved analytics configuration, consent tests and reporting/review records.', 'Analytics/privacy owner'),
 'ministry': ('Compare the applicable ministry/department information architecture, personas, tagging, homepage and content sections with the source annexure and SRS.', 'Organisation applicability, persona/content map, approved content and page/section comparison.', 'Content/design owner'),
 'forms': ('Compare every form with the prescribed layout, controls, instructions, validation, error, submission and confirmation behaviour.', 'Form inventory and valid/invalid/keyboard/assistive-technology test matrix.', 'Service/accessibility tester'),
 'governance': ('Verify that the prescribed CIO responsibilities have assigned owners and operational evidence.', 'Role assignments, approved procedures and review/assurance records.', 'Organisation/CIO owner'),
}


def dbim_family(ref):
    if ref in ('1','1.1','1.2'): return 'reference'
    if ref.startswith('2'): return 'colors'
    if ref.startswith('3'): return 'icons'
    if ref.startswith('4'): return 'typography'
    if ref=='5.6': return 'footer'
    if ref.startswith('5'): return 'identity'
    if ref=='6.1.3': return 'licensing'
    if ref.startswith('6'): return 'imagery'
    if ref=='7.2.1': return 'responsive'
    if ref=='7.2.2': return 'seo'
    if ref=='7.3': return 'lifecycle'
    if ref.startswith('7.4'): return 'ccps'
    if ref.startswith('7.5'): return 'language'
    if ref.startswith('7.6'): return 'consent'
    if ref.startswith('7'): return 'content'
    if ref.startswith('8'): return 'accessibility'
    if ref.startswith('9'): return 'search'
    if ref.startswith(('10.5','10.6')): return 'analytics'
    if ref.startswith('10'): return 'performance'
    if ref.startswith('A'): return 'ministry'
    if ref=='B': return 'forms'
    if ref=='E': return 'governance'
    raise ValueError('No website verification procedure for DBIM '+ref)


def build_checklist(rules, applicability, findings, mode, sources):
    grouped=defaultdict(list)
    for f in findings: grouped[(f['standard'],f['clause'])].append(f)
    entries=[]
    for rule in rules.values():
        standard=rule['standard'].upper();ref=rule['reference']
        if standard=='DBIM' and mode!='DBIM': continue
        app,reason=applicability[rule['id']]
        if app=='EXCLUDED': continue  # Explained separately in the report.
        family=dbim_family(ref) if standard=='DBIM' else None
        task,evidence,owner=DBIM_PLANS[family] if family else GIGW_TASKS[ref]
        technical=family not in ('reference','licensing','lifecycle','governance') if family else ref not in GIGW_MANUAL
        external=family in ('identity','footer','licensing','lifecycle','ccps','consent','analytics','ministry','governance') if family else ref in GIGW_EXTERNAL
        checks=grouped[(standard,ref)]
        executed=[f for f in checks if f['status'] in ('PASSED','MISSING','NON_COMPLIANT','NOT_APPLICABLE') and f['method'] in ('Source inspection','Rendered Chromium measurement')]
        failed=[f for f in checks if f['status'] in ('MISSING','NON_COMPLIANT')]
        reference=family=='reference'
        available=bool(executed or (standard,ref) in KNOWN_AUTOMATION)
        coverage='PARTIAL' if executed else 'AVAILABLE_NOT_EXECUTED' if available else 'NOT_IMPLEMENTED' if technical else 'HUMAN_JUDGMENT'
        verification='REFERENCE_INFORMATION' if reference else 'AUTOMATED_PLUS_REVIEW' if executed else 'EXTERNAL_EVIDENCE' if external else 'MANUAL_REVIEW'
        status='REFERENCE_INFORMATION' if reference else 'NEEDS_CORRECTION' if failed else 'PARTLY_CHECKED' if executed else 'AWAITING_EVIDENCE' if external else 'AWAITING_MANUAL_REVIEW'
        pages=rule.get('evidence',{}).get('pdf_pages',[])
        steps=[
            'Confirm applicability from the SRS, organisation category and intended website features; record any source-defined exception. Missing output alone is not evidence of non-applicability.',
            task,
            'Compare every obligation in the source block below, including referenced sections, tables and figures. Preserve the distinction between mandatory requirements and recommendations.',
            'Record the reviewer, affected routes/states, observed evidence, outcome and any exception rationale; close failures before declaring conformity.',
        ]
        entries.append({'id':rule['id'],'standard':standard,'clause':ref,'title':rule['label'],
                        'applicability':app,'applicability_reason':reason,'category':checks[0]['category'] if checks else 'General',
                        'status':status,'verification_method':verification,'automation_coverage':coverage,
                        'automation_gap':bool(technical and not available and not reference),
                        'manual_review_required':not reference,'external_evidence_required':external,
                        'automation_limit':'Existing tests cover named subchecks only; semantic meaning, source exceptions and untested states still require review.' if executed else
                            'An automated subcheck exists, but no current executed evidence is available for this output. Run validation and use the manual procedure for the remaining obligations.' if available else
                            'Technical subchecks may be automated, but no current executed test covers this clause. Use the stated manual procedure; this remains an automation implementation gap.' if technical and not reference else
                            'Website automation cannot establish the required approval, meaning or organisational evidence. A responsible reviewer must verify it.' if not reference else
                            'Scope/reference information; retain it for interpretation rather than scoring it as an executable requirement.',
                        'review_steps':steps,'evidence_required':evidence,'review_owner':owner,
                        'acceptance_criteria':rule['text'],'source_pages':pages,
                        'source_url':sources[standard]+(f'#page={pages[0]}' if pages else ''),
                        'automated_subcheck_count':len(executed),'failed_subcheck_count':len(failed),
                        'tested_methods':sorted({f['method'] for f in executed}),
                        'clause_conformity_verified':False})
    entries.sort(key=lambda e:(e['standard'],[(0,int(p)) if p.isdigit() else (1,p) for p in e['clause'].split('.')]))
    return {'entries':entries,'summary':dict(Counter(e['verification_method'] for e in entries)),
            'status_summary':dict(Counter(e['status'] for e in entries)),
            'entry_count':len(entries),'automation_gap_count':sum(e['automation_gap'] for e in entries),
            'manual_review_count':sum(e['manual_review_required'] for e in entries),
            'external_evidence_count':sum(e['external_evidence_required'] for e in entries),
            'reference_count':sum(e['status']=='REFERENCE_INFORMATION' for e in entries),
            'all_catalogued_website_clauses_have_procedure':True,
            'scope':'Every retained Rule/RuleBlock in the imported DBIM 3.0 and GIGW 3.0 catalogue has a source-linked verification procedure. This is catalogue checklist coverage, not a claim that every clause passed or that PDF extraction has been independently certified.',
            'complete_compliance_verified':False}
