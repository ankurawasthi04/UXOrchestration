# DBIM visual generation improvements

The DBIM local generator now uses a dedicated responsive layout with a hero, service cards, persona sections, focused forms, support content, primary navigation containing product sections, and a grouped footer. Source typography and palette tokens remain in use. Internal requirements/prompt notes remain excluded from screens.

The local toolkit bundle includes 1,372 icons, 171 persona illustrations and four Noto Sans font files. The selector uses semantic icon roles and requirement-domain keywords to choose relevant personas. Uploaded personas/illustrations and fonts take precedence over generic library defaults. No unrelated official logos/emblems or PM imagery are selected automatically. Uploaded logo, emblem and banner roles are rendered with preserved aspect ratios; co-branding is limited to two additional header logos. Official identity suitability still requires organisation review.

The source catalog retains original filenames, source URLs and SHA-256 hashes. Generated ZIPs include selected binary assets plus asset-usage.json. The management preview shows selected and referenced counts, source links and uploads with no matching placement. Reference is a source check, not a full visual suitability/compliance audit.

Validation: frontend production Docker build passed; 32 backend tests passed. Both DBIM HTML and React runs expose 13 routes. All 26 routes were browser checked: no broken images or known instruction leakage. Desktop (1280) and mobile (390) rendering had no horizontal overflow; source heading sizes were 36px/24px; Noto Sans regular/semibold/bold loaded. Mobile application form uses one column. Search returns deduplicated results. HTML ZIP contains 14 selected assets and React ZIP 15; every toolkit asset hash was verified against the catalog.

Remaining boundaries: policy routes need approved content; real ownership/update dates, translated language content and organisation-specific DBIM header/homepage applicability remain manual-review findings. Generated interactions are disconnected until connected to real services. Live model-provider generation has not been exercised; its guidance and asset plan were updated, while browser proof covers the deterministic generator. Historical runs remain unchanged; regeneration applies the new generator.

Current verification run IDs are recorded in visual-verification.json.
