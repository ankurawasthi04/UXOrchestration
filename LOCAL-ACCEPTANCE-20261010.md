# Local acceptance — 10–12 October 2026

This report supersedes the earlier 255-test report. Deployment is excluded at the user's request. Generated deliverables remain frontend-only, with mock JSON/state rather than business backend code.

## Implemented changes

- Source-derived specifications and capability task graphs serve both Standard and DBIM HTML/React generation. Source quotations retain original wording, invalid mixed test plans can fall back to individually reviewed source tasks, and unsupported/external requirements remain explicit obligations.
- Cross-page journeys can create their own prerequisite records in fresh storage, then navigate to the source-required outcome. Shared source workflows retain all participating routes. Independent review locks source-derived assertions before execution.
- Dynamic DOM bindings are checked in actual route-specific JavaScript, rather than treating private label metadata as rendered evidence. This is presence evidence; browser checks remain separate.
- Saved controls hydrate on page mount. Fixture planning uses shared source entities across list/detail/create/edit screens, preserves supplied records and permits explicitly requested fictional operational examples without inventing approved public facts. Source-interpreted forms use their own source-defined validations. Standard layouts define the shared colour tokens and visible field styles; unresolved CSS variables are rejected. DBIM retains constrained shared typography and colour rules.
- Shared Redis admission limits provider concurrency and honours provider cooldowns. Request/token/time limits, cancellation, leases and fenced publication remain enforced. Checkpoint files use atomic replacement.
- Browser checking covers desktop, tablet, mobile, 320px reflow and landscape; text spacing, doubled text, stylesheet-disabled and A4 print geometry probes identify review candidates. Large page sets and journey sets are batched. Invalid fields alone cannot pass an error-display test. Dynamic visible references can be compared with actual mock-state values through a bounded property path.
- Compatibility results provide affected pages, observed issues, correction guidance, source links and manual evidence queues. Every catalogued website clause has a review procedure. Older checker results become stale even when the generated source has not changed.
- Feedback updates the same run, retains original assertions and updates preview/ZIP after regression checks. Failed changes preserve the prior output. A standalone preview link supports persistence review while retaining the embedded preview sandbox.

## Measured evidence

- Backend suite: 288 passing tests. Frontend/API/worker/browser-validator images built.
- Live generation: Standard HTML, Standard React, DBIM HTML and DBIM React reached review; archive checksums match recorded files and private reports are absent from public previews. See `standards-review/production-pilot/controls-matrix-final-20261010.json`.
- DBIM typography and muted-text contrast fixes passed a separate two-page, five-viewport browser check (`dbim-theme-smoke-results.json`). Earlier pilot reports retain their genuine pre-fix findings; original artifacts were not silently rewritten.
- Latest browser rechecks: see `final-browser-recheck-results.json`; passing cases are functional subchecks, not a website compliance certificate. The React compact-form feedback includes a manual visual review case.
- Additional source interpretation: five independent domain sources passed mapping gates. Additional appointment and inventory generation outcomes are recorded in `final-domain-results.json`. Both latest runs failed journey-plan validation: appointment cancellation did not establish its prerequisite record; inventory reload assertions did not establish their field state. These broader flows are unresolved acceptance failures, not successful generation evidence.
- Extraction: long TXT/Markdown retained their tail across 15 chunks; DOCX preserved body, nested table and header content. The supplied public-government SRS PDF extracted selectable text from 26 pages without truncation. Semantic completeness still needs source review.
- Provider contention: 24 synthetic requests across 12 client threads stayed within the configured concurrency of two; cooldown, expired-lease reclamation and final lease cleanup passed. This measures Redis admission, not provider throughput or a production soak test.
- Recovery: five isolated hard-exit boundaries preserved the run ID, usage and cached output through lease recovery. This is an execution-wrapper harness, not a real generation worker killed at every pipeline phase.
- Same-version feedback applied; deliberately removed persistence was rejected, leaving the ZIP byte-identical and original journeys unchanged. Desktop/mobile screenshots retain visual evidence of the compact form.
- Existing user data: 8 projects and 73 runs preserved, including the two user runs added after the original 71-run baseline. Only explicitly identified synthetic acceptance projects are cleaned after evidence collection.

## Remaining acceptance limits

There is no guarantee that arbitrary SRS text is interpreted correctly. The current corpus is bounded; larger and ambiguous sources require review. Compatibility procedure coverage does not mean every clause can be automatically tested: qualitative accessibility, approved identity and imagery, policy correctness, actual content dates, translations and operational obligations require evidence or human review. Automated probe candidates require review before being called non-compliant.

Full production load/soak, all-browser and assistive-technology testing, real worker crashes at every generation phase and external identity provisioning are not established by these local tests. Deployment and authenticated preview hosting are excluded. The embedded preview's fallback storage is temporary; standalone generation is used for reload persistence tests.

The local engineering improvements can be used for the next SRS generation. Production readiness and DBIM/GIGW certification remain separate release decisions.

## Backups

Original backups are retained under `../backups/production-controls-20261010/` and `../backups/docker-recovery-20261010/`. Evidence is retained under `standards-review/production-pilot/`.

