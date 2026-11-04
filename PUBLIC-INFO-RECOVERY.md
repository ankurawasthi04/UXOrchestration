# Public Info Website recovery

Original run cf5b9759 failed because model-generated asset references used visible filenames rather than the supplied export paths. A subsequent model output imported React Router, which was absent from the trusted compiler. Another compiled output only rendered headings and omitted the DBIM structure/assets.

Fixes: reconcile unambiguous asset aliases (including encoded filenames and nested CSS/import paths); select the React module entry rather than the first script; require the root mount; add pinned React Router 7.5.3 to the trusted compiler and adapt BrowserRouter/anchor routes to hash routing; provide the model a complete DBIM route manifest; allow bounded repair attempts; persist/show actual validation errors and accurate failed-stage progress; detect missing DBIM structure/identity assets and explicitly fall back to the local DBIM template.

Recovered run: ab431b4b-6239-4b5c-8f3b-dd298867eb97, WAITING_FOR_APPROVAL. Previous failed/stub runs remain unchanged. Recovery reused existing model output and did not incur another model request. The review UI and validation report explicitly flag dbim-template fallback and the need to review SRS-specific content/functionality. No claim of full DBIM/GIGW compliance or fully implemented business workflows.

Validation: frontend production build passed; 40 backend tests passed. All 11 recovered routes were browser checked with header/footer present and zero broken images. ZIP verified with every selected asset included. A department-specific logo remains a manual identity review item because no matching toolkit logo was found for the supplied department name.
