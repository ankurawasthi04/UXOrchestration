# SRS contract generation changes - 9 October 2026

The previous planner scanned a small keyword list and fell back to generic DBIM source when the model omitted required structure. New generation instead uses a source-backed screen contract and screen-by-screen generation inside the supplied DBIM shell.

- Full uploaded text is recovered from the archived extraction when its analysis draft matches the saved project requirements. The association is recorded; an edited/unmatched draft is explicitly identified as requirements-text input. This does not prove OCR or semantic completeness.
- Original FR/NFR/PRV/AC IDs and source excerpts are collected before model analysis. Chunk analysis preserves the register; final full-source reconciliation maps requirements to screens, distinguishes UI/service/manual requirements, and checks source ID retention and safe unique routes.
- Section, field and control labels are checked against generated main regions. Missing source screens/labels block acceptance; presence is never reported as complete functional conformity.
- Module generation uses shared mock JSON collections, namespaced browser-local state, page-specific HTML/CSS/JS and bounded response repair. Real authentication, authorisation, delivery and infrastructure guarantees remain outside the mock demonstration.
- Generic fallback has been removed from model-driven DBIM validation. Invalid source fails explicitly instead of being represented as an adequate SRS implementation.
- SRS coverage appears separately from DBIM/GIGW compatibility, with source requirements, expected interactions and unresolved input questions. Exports include screen-contract.json, mock-data.json and srs-coverage.json. Feedback rechecks the screen contract and preserves prior output on a missing screen/field.
- Planning and screen-generation progress is logged. Source-matching reconciled contracts can be reused on retry. The prior 50-route preview ceiling is raised to 500; large runs still depend on queue/provider/browser timeouts.

Validation so far: 134 backend regression tests passed; the frontend production build passes. Live NEW SRS testing exposed unsafe routes, omitted source IDs and a provider HTTP 400; these failures were not published as successful generic websites. A fixture-only provider request subsequently succeeded. Later live screen requests exposed omitted fields, shell copying, ineffective page-load handlers, invalid mock read calls, unapproved reviewed dates and unscoped CSS. These now have explicit checks or deterministic route/selector normalisation. A private three-screen browser harness ran at 12 page/viewports without JavaScript errors, but manual inspection found generic sample records and invented review dates. Source sample IDs, column-derived titles and HTML review-date checks now address those specific failures. Full live generation remains under verification; do not claim the application is perfect or every interaction is verified.

Remaining limits: no complete requirement-driven browser interaction-test engine yet; model-derived semantic mapping and relevance need human review; CSS/global interaction isolation needs additional hardening; raw-source association for edited drafts needs explicit persistent linkage; Successful screen responses and fixtures are checkpointed for matching source/configuration. Generation queue timeout is configurable (default three hours) for large contracts. HTML sandbox mock state currently lasts only for the current page; React sandbox state survives route changes, while normally served exports can persist local state. Staff mock roles do not establish security. Actual content dates, approved legal copy and identity still require supplied information.

The app now exposes planned screens/fields/controls and latest progress/failure details before a preview exists. ZIP download is hidden until artifacts exist. No new full portal has yet passed live end-to-end verification with the configured gpt-4o-mini deployment. A more capable deployment has been requested from the user, without changing their model or credentials.

PDF extraction now archives a separate column-preserving layout. Original selectable text is retained for source traceability; fixture extraction uses layout when associated unambiguously. The provided PDF’s layout was backfilled only after confirming that its complete prose matched the existing archive after whitespace normalization. Explicit SRS filter dimensions require input/select controls, and source UAT cases are retained separately as untested scenarios.

Final live verification status for this implementation batch: NEW SRS engineering version 9 (1aa6a10a) remains FAILED, with the model omitting Purpose, Filters/collections and View All on Home after bounded repair. No new complete portal, ZIP or compliance approval is claimed. The original version remains unchanged. Deployment uses the existing provider/model; it has not been switched without a supplied deployment choice.


## GPT-4o improvement and live verification update

The user explicitly selected GPT-4o. The configured EYQ deployment accepted connection and structured-JSON tests; credentials and endpoint were retained. Per-screen input now includes only the assigned advisory template, an explicit required-element checklist and separate body/shared-shell responsibilities. This resolved repeated shell copying in the live Home generation.

The React Home coverage checker previously read bootstrap index.html instead of the embedded Home component. The checker now prefers the component source; a regression test covers that case. Browser acceptance now rejects absent, failed, partial or incomplete page/viewport checks, as well as JavaScript exceptions.

The review panel displays missing-page, missing-element and unverified-scenario counts, plus page navigation and scoped correction preparation. Refresh preview now reloads run status and related review data.

Reusable source form guards enforce conditional contact and consent rules for matching field specifications, validate email/mobile format and add an accessible client-side demonstration verification code. They apply to generation and same-version feedback publication; backend anti-abuse enforcement and malware scanning remain outside this mock implementation.

NEW SRS Version 9 (1aa6a10a) now has 37 generated screens, 63 recorded source requirements, zero missing planned pages/elements, and an updated preview/ZIP. The same-version form update passed browser validation at all 148 page/viewports with no JavaScript exceptions. Manual catalogue category filtering/reset and feedback contact/consent validation were observed working. Status is WAITING_FOR_APPROVAL; no approval or DBIM/GIGW certification was performed. All ten original SRS acceptance scenarios remain explicitly unverified, and twelve source questions still need decisions. The full semantic/SRS workflow audit is not complete.

Final regression validation: 144 backend tests passed; frontend production build passed. Proof: standards-review/preview-feedback/gpt4o-app-improvements.jpg.


## Navigation, forms and content composition

Visual review found a two-row flat navigation, detached filter labels, full-width filter buttons, unused toolkit artwork and low-contrast card descriptions. A reusable DBIM presentation layer now groups navigation while preserving destinations, aligns labelled fields, provides compact actions, styles form sections and card grids, places relevant selected icons and Home imagery, normalizes search icon sizing, and makes card descriptions readable. It runs after generation and during same-version feedback updates. Standard-mode output is unchanged.

NEW SRS Version 9 was updated in place; source content, routes and event handlers were retained. The final update passed all 148 browser page/viewport checks without JavaScript exceptions. Direct checks confirmed category filtering/reset, keyboard use of grouped links, mobile menu activation, and absence of horizontal overflow at 390, 768 and 1280px. A tablet overflow found during review was corrected by extending the collapsible-menu breakpoint. All 146 backend tests passed.

The selected Family illustration, service icons, document icons and contact icons were observed loaded and rendered. Unused assets are not all forced onto pages; official logos/emblems remain dependent on approved identity inputs. Layout refinements are product choices using existing tokens, not additional normative DBIM/GIGW mandates. Compliance and full SRS UAT still require review.

Proof: standards-review/preview-feedback/improved-home.jpg and improved-catalogue.jpg. Status remains WAITING_FOR_APPROVAL; preview and ZIP are updated in the same version.

## Domain-neutral SRS generation (2026-10-09)
Removed source-specific template enforcement, numbered-section/appendix expansion, navigation ID special cases, service/scheme fixture prefixes, fixed publishing roles and public-navigation label rewriting. Full-source GPT-4o reconciliation now carries source-defined fields and conditional field specifications. Shared-shell classification uses content rather than source IDs. Generic record-table preservation handles arbitrary record prefixes and wrapped titles, avoids requirement tables, and rejects missing/ambiguous source records. Composition uses semantic data-ui-role/data-asset-role markers rather than Hero Search/family persona assumptions.
Validation: 148 backend tests passed. Live configured GPT-4o planning smoke checks preserved clinic booking and inventory fields without government-portal pages. These are planning checks, not full generated UI/UAT checks. Existing previews preserved. New generation checkpoints are invalidated by generator changes. Arbitrary PDF table structures and source semantics still require review; this does not certify all SRS documents or all interactions.

## Omitted-source-ID reconciliation repair (2026-10-09)
Failed run b71e26d4-aa0d-482c-a0a6-6b33678b30a1: full-plan response omitted UI and non-UI source IDs. Added bounded targeted mapping repairs with exact ID-set and existing-route validation, explicit missing-screen handling, compact screen context, validated per-batch checkpoints, and reuse of preliminary audit output under the existing source/planner cache key. Provider 429 responses now receive bounded Retry-After retries. Unknown routes remain errors and receive precise repair diagnostics; missing UI is never automatically downgraded by code to manual.
Verification: 153 backend tests passed. Live GPT-4o planning check against the actual uploaded source (40,636 characters) completed with 119 requirement entries, 14 planned screens and zero unmapped UI entries. NAV-01/FR-01 remained UI, SEC-01/MIG-02 manual, AN-01 service. This check did not regenerate screens, mark the failed run successful, or verify functional UI coverage. User can rerun with the same uploaded SRS; no re-upload needed.
