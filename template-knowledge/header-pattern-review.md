# Government website header patterns

Reviewed 7 October 2026, nine public sites, desktop viewport 1280 px. This review is observational and separate from the DBIM/GIGW standards graph. Control functionality and translated-content quality were not tested. No Official UX4G descriptions or widget implementation material were used.

| Website | Top ribbon / utility controls | Identity and navigation | Language observed |
|---|---|---|---|
| [PIB](https://www.pib.gov.in/allRel.aspx?reg=3&lang=1) | Separate ribbon: skip, screen reader, accessibility statement, text size, theme, search, region, sitemap, RSS/subscription | Identity band followed by horizontal primary navigation | Native selector: Hindi, English, Urdu |
| [ISRO](https://www.isro.gov.in/) | Separate ribbon: utility links, social links, skip, text sizing | Organisation identity band, then primary navigation and search | English / Hindi links |
| [India Post](https://www.indiapost.gov.in/media/brochures) | Separate government/utility strip: skip, translator, accessibility, login | Department/ministry identity and approved marks, search, then primary navigation | Language Translator trigger; bilingual government identity text |
| [NIC](https://www.nic.gov.in/) | Separate strip: skip/accessibility and parent ministry link | Identity, search and co-brand links; navigation underneath | Language control not verified in inspected header |
| [MeitY](https://www.meity.gov.in/) | Skip, translator and accessibility integrated into identity row | Ministry identity/search, then horizontal primary navigation | Language Translator trigger; session rendered Hindi domain |
| [Education](https://www.education.gov.in/) | Skip, translator and accessibility integrated into identity row | Ministry identity/search; two department destinations instead of a full horizontal primary nav in inspected homepage header | Language Translator trigger |
| [myScheme](https://www.myscheme.gov.in/) | Compact combined header, rather than a separate ribbon | Brand/co-brand, search, sign-in and theme control; category/state/ministry filters are in page body | Current English label with change-language icon |
| [Passport Seva](https://www.passportindia.gov.in/psp) | Utility ribbon: date/time, skip, screen-reader/sitemap labels, text sizing, language and call centre | Identity, primary navigation, search, login/register combined in next band | Hindi control |
| [National Portal](https://www.india.gov.in/) | Compact top controls: skip, calendar, accessibility, translator and menu button | Search-led identity area and menu trigger; no conventional horizontal nav in sampled header | Language Translator trigger |

## Recommended shared shell for our generator

For a typical ministry/department information site, use this composition:

1. Utility ribbon: skip-to-content, applicable accessibility controls and supported languages. Add approved support or specialist controls only when the service needs them.
2. Identity band: approved emblem/logo, government affiliation, ministry/department/site name and search. Co-brand marks require approved assets and applicability.
3. Primary navigation: SRS-derived sections, current page state and accessible submenus where the information hierarchy requires them.
4. Page context: breadcrumb on deeper pages, followed by the page heading. This is separate from global navigation.

Use a compact variant for discovery portals and transactional services when it better fits their tasks. Do not copy all controls from every source. Region selection belongs to a region-aware service; login belongs to an authenticated journey; date/time and social links are not universal necessities.

## Behaviour contracts

- **Skip:** keyboard-visible link; move focus to the main landmark.
- **Navigation:** real destinations, active-page indication, keyboard-operable disclosure buttons, visible focus, and a phone menu with an accessible name and expanded state. Keep filters separate from global navigation.
- **Language:** approved supported locales, native-language names, translated navigation/content, correct document language and equivalent-page routing. Preserve the current page where available and explain missing translations. A translation-service trigger is not evidence of editorially reviewed multilingual content.
- **Accessibility controls:** only expose working actions. Text resizing must preserve layout and content; any theme/contrast setting must retain readable contrast and focus visibility. Screen-reader access should point to useful information rather than claim a widget makes the site accessible.
- **Search:** defined searchable scope, real results, empty/no-result states and an accessible label. Do not copy another organisation's search provider or contacts.
- **Mobile:** prevent overflow, retain language and essential access controls, wrap long identity names, and use a labelled navigation menu. Test keyboard and touch operation.

## Current application gaps

The DBIM generation plan now supplies a curated shared-shell contract to model generation for HTML and React. The deterministic renderer separates search from the ribbon, provides an accessible phone menu with Escape dismissal/focus restoration, keeps the current-language label visible and focuses main content from the skip link. English remains a current-language label rather than a working language selector; approved translated content/routes are required before enabling switching. Text sizing still uses body zoom, and search scans page labels rather than a complete content index. These limitations need further implementation and behavioural review. Existing generated runs are unchanged; regenerate to use the new shell.

## Standards boundary

These website observations establish useful patterns, not mandatory DBIM/GIGW rules. Check the applicable source clauses and the existing sourced design tokens for element requirements, palette, typography and dimensions. Do not promote observed header heights, colours or font sizes to a standard. Layout presence alone does not establish DBIM/GIGW compliance.

Evidence: `evidence/header-observations.json`, existing site screenshots and reviewed page records. DOM vertical positions are sampled observations, not prescribed pixels. An unobserved control is not proof of absence from an entire site.
