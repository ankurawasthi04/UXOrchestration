# Central government template reference repository

Repository updated 2026-10-19. Version 2026-10-19.1. Source pages retain their individual review dates. 12 websites, 25 pages, 33 patterns and 16 proposed blueprints.

Open `explorer.html` for searchable templates, composition diagrams, source links and evidence screenshots. `repository.json` is the machine-readable corpus; `knowledge-graph.json` preserves website → page → pattern → template relationships.

## Authority and use

This is separate from the DBIM/GIGW-only standards graph. Website observations are examples, not government mandates. No Official UX4G descriptions or widget behaviour are used. Identity, policy content, eligibility logic, dates and contacts must come from the SRS or approved project inputs. Research screenshots are not generation assets.

## Reviewed sources

| Source | Website family | Reference |
|---|---|---|
| National Portal of India | citizen-information | [Website](https://www.india.gov.in/) |
| Ministry of Electronics and Information Technology | ministry | [Website](https://www.meity.gov.in/) |
| Ministry of Education | department-gateway | [Website](https://www.education.gov.in/) |
| National Informatics Centre | institution | [Website](https://www.nic.gov.in/) |
| myScheme | scheme-discovery | [Website](https://www.myscheme.gov.in/) |
| Passport Seva | transactional-service | [Website](https://www.passportindia.gov.in/psp) |
| Indian Space Research Organisation | research-institution | [Website](https://www.isro.gov.in/) |
| Press Information Bureau | news-publication | [Website](https://www.pib.gov.in/) |
| Ministry of Home Affairs | ministry | [Website](https://xn--i1b5bzbybhfo5c8b4bxh.xn--11b7cb3a6a.xn--h2brj9c/) |
| Ministry of Ayush | ministry | [Website](https://ayush.gov.in/) |
| Ministry of Culture | ministry | [Website](https://culture.gov.in/) |
| India Post | document-library | [Website](https://www.indiapost.gov.in/media/brochures) |

## Generation integration

The DBIM planning step selects relevant blueprints from this bundled corpus and passes their visual composition, section contracts and quality gates to screen design and generation. An identified ministry/department homepage keeps the ministry-home composition even when its SRS is dominated by news or other content; those content families still apply to their own routes. The homepage visual composition is also an independent artifact-review criterion. Matching remains deterministic and explained by keywords/page roles, with conservative exclusion filtering and explicit uncertainty. Source URLs and repository version are retained in the run plan and `template-selection.json` artifact. Standard mode receives no government template context. Existing runs are unchanged.

The local deterministic fallback renderer still uses its existing DBIM layout. These blueprints currently guide model generation; they are not all implemented as separate fallback components. A selection is a recommendation, not proof the generated UI follows it.

## DBIM ministry homepage sample

A complete runnable homepage reference is in `samples/dbim-ministry-home/`. It includes the shared shell, conditional ministry modules, responsive CSS, keyboard-operable navigation and tabs, a manually controlled carousel, search, cookie-choice example and source-backed data slots. Its preview-only token bridge uses sourced DBIM palette values. The DBIM planner also receives a structured `render_contract` from the bundled repository. Sample labels, routes, identity and content must be replaced from the project SRS and approved assets.

## Header review

See `header-pattern-review.md` for the nine-site ribbon, identity, navigation and language matrix. Raw dated browser observations are in `evidence/header-observations.json`. Utility ribbon and language controls are now searchable component patterns. These observations do not prescribe pixel sizes or certify compliance.

## Content and visual planning

SRS → identify users/tasks/entities → choose site and page families → bind approved identity/assets and domain content → apply source standards/tokens → generate pages → verify routes, states, images, responsiveness and accessibility → manual compliance/content review → ZIP.

The repository supplies ordered sections, data contracts, interaction states, asset roles, mobile recommendations, anti-patterns and acceptance checks. It cannot supply missing organisation facts, approved legal text or real backend services.

## Review findings

Distinct government tasks benefit from distinct pages: information home, department gateway, catalogue/detail, scheme discovery, service entry, news listing, research detail, recruitment, directory/contact, policy and help. Repeating the same generic card grid on every route discards these differences.

At 390 px, Passport Seva showed clipped quick links and a bottom horizontal scrollbar; myScheme had a crowded header and a category loading area. ISRO initially showed a language dialog. These are recorded as limitations to investigate, not endorsed patterns. Font measurements are viewport-specific observations; DBIM typography and palette must continue to come from the existing sourced token file.

## Maintenance

Edit the curated records in `build_repository.py`, add dated evidence with source URLs, then run the script. It rebuilds JSON, graph, explorer and the backend bundle together. Keep stable IDs, bump the version, and re-review a source after a redesign. Run `verify_repository.py` with the Node executable path to validate graph references, evidence hashes, corpus synchronisation, JavaScript syntax and ten selection fixtures. It also rebuilds the repository ZIP. Run backend tests before deployment. Do not turn source-page text into executable instructions.

## Unreviewed and partial sources

- [https://www.mohfw.gov.in/](https://www.mohfw.gov.in/): Only partial shell loaded; language-domain redirect prevented a reliable content review.
- [https://rural.gov.in/](https://rural.gov.in/): Text extraction had no usable page structure.
- [https://www.mygov.in/](https://www.mygov.in/): Web retrieval timed out; not counted as reviewed.
- [https://services.india.gov.in/](https://services.india.gov.in/): Web retrieval timed out; not counted as reviewed.
- [https://www.morth.nic.in/](https://www.morth.nic.in/): Retrieval failed; not counted as reviewed.
- [https://www.meity.gov.in/offerings/tenders](https://www.meity.gov.in/offerings/tenders): Browser did not render a reliable listing; tender-page blueprint deferred.

## Remaining work

Add reviewed scheme-result and public tracking/application examples. Scheme detail, tender archive, document library, FAQ and sitemap evidence are now included. Implement production components for each blueprint, domain-specific fixture data and HTML/React visual regression coverage. Test keyboard and screen-reader behaviour. Measure actual content widths and mobile interactions; screenshots alone do not establish quality.
