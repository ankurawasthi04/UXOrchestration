# Production generation implementation

## Verified backup

Pre-change source archive: `../backups/ux-orchestrator-20261010-112305/code-backup.zip`.
All 2,027 included files were verified against SHA-256 hashes in the adjacent manifest.
Installed dependencies, Git metadata, caches, build output and .exe installers were excluded.
This is a code/knowledge/configuration backup; Docker database and workspace volumes are not included.
Restore into a separate directory first and verify the manifest before replacing a checkout.

## Implemented execution path

Both Standard and DBIM run source planning, independent specification review, source-backed specification construction and dynamic frontend task creation. The existing SRS planner remains the extraction/reconciliation foundation; this change does not certify arbitrary documents.

1. Original source text, source IDs, offsets/chunks and extraction evidence remain attached to the specification.
2. Independent GPT-4o review reports source-quoted blocking omissions and nonblocking owner-review obligations. Roles, entities and workflows require source evidence. Blocking findings stop generation with an actionable message.
3. Each run gets task instances for shared mock data, screen-specific UX and implementation, integration, verification and packaging. DBIM also gets standards review. Capability permissions are fixed, frontend-only and not granted by document text.
4. Each screen's separate UX agent produces a validated blueprint. Its implementation agent receives that blueprint, source requirements, supplied assets, shared routes and fixture contracts.
5. Reviewed outputs and blueprints are checkpointed by inputs, model/provider and schema version. Invalid cached outputs are revalidated and repaired; requests have bounded repair attempts. Implementation retains the existing source/code/runtime checks.
6. Task progress and failures are recorded in run state. Source/build/runtime checks remain distinct from untested functional journeys and external obligations.
7. Preview review includes the specification gate, questions, source findings, task responsibilities/status and obligation evidence. Exports include specification.json, agent-tasks.json and verification-evidence.json.
8. Same-version feedback keeps atomic publication/rollback and adds a source-tracked change. Affected functional evidence is invalidated; previous input objects are not mutated.

## Validation

181 backend tests pass, including all four HTML/React and Standard/DBIM combinations with deterministic provider responses. These test task creation, contract boundaries, blueprint-to-code context, source-backed review repair/cache, explicit untested journeys and scoped feedback.
TypeScript and frontend production build pass. Live GPT-4o pilots passed generation, source-presence, build and runtime checks for Standard HTML (4 page/viewports) and DBIM React (44 page/viewports, including supporting destinations). Results: standards-review/production-pilot/pilot-results.json. Functional journeys remain NOT_TESTED; these are limited pilots, not a production-readiness certification.

## Remaining release gates

The next increment is tracked in PRODUCTION-ACTION-PLAN.md. It adds restricted source-derived browser journeys, explicit manual cases, approval blocking on failures, one bounded route repair pass and staged feedback journey checks. The synthetic corpus and measured evidence are under standards-review/benchmarks and standards-review/production-pilot. Current regression suite: 208 passing tests; frontend production build passes. The original pilot results below remain historical and must not be read as functional certification of the new runner.

- Large, independent benchmark corpus with reviewed expected screens, states and journeys for informational, booking, inventory, approval and reporting products.
- Semantic source-table classification replacing all legacy table-header heuristics and recovery-prefix exceptions. The current source parser remains a fallback and is not universal.
- Mixed obligations per source requirement, complete cross-screen workflow contracts and dependency impact analysis beyond scoped page changes.
- Broader source-derived user-journey coverage and repair evidence. The restricted runner executes declared journeys; unsupported/unplanned scenarios remain manual or NOT_TESTED. Browser initial-state checks do not prove them.
- Human disposition/evidence controls for findings and ambiguities; selective continuation of independent work while dependent tasks remain blocked.
- Concurrent isolated implementations, shared contract change control and task-level cancellation/requeue. Current execution is intentionally sequential.
- Measured cost budgets, rate controls and recovery/load tests. Bounded per-agent attempts are implemented; global commercial budgets are not yet a production control.
- Tenant isolation, authenticated production deployment, document retention/deletion, security audit and recovery drills. Local development mode is not approved for public deployment.
- Visual QA on complete generated outputs and real-user pilot acceptance.

Do not describe this release as "any SRS guaranteed" or production-ready until the remaining gates have evidence. Backend business-service code is outside generated output scope.

## Source interpretation before planning — 2026-10-10

The generation workflow now creates a semantic source inventory before route planning. Every non-whitespace source block has character offsets and a recorded disposition; extracted requirements retain exact quotations and original IDs, with stable generated IDs for unnumbered requirements. Semantic inventory is authoritative for contract version 7. Legacy prefix/table parsing remains available for older direct callers, but is bypassed by the application generation workflow.

The specification includes a traceability report mapping requirements to obligation parts and routes. Omitted inventory requirements, missing semantic dispositions, unclassified obligations and invalid UI mappings block generation. The private review UI shows coverage issues, source excerpts and block dispositions. These are source-mapping checks, not proof that the model has correctly understood every requirement.

Live GPT-4o pilot covers dotted IDs, unnumbered behaviour, sample records and an external operations obligation. Full document/scanned-table extraction, independent semantic acceptance, owner clarification controls and the 20-combination generation benchmark remain release gates.

Validation evidence: 208 backend regression tests passed; the 34 affected tests were rerun after the final contract change and passed. Frontend TypeScript/Vite build passed. Live GPT-4o source inventory + planning + traceability gates passed for all five pre-authored synthetic cases (information, booking, inventory, approval, reporting). Results: standards-review/production-pilot/semantic-benchmark-results.json. This does not complete the functional/visual 20-combination benchmark.

## Owner clarification and same-run resume — 2026-10-10

Private preview review now supports answers and explicitly approved content, approved project asset attachments/uploads, actor/time history, stale-review rejection and same-run resume for specification-blocked runs with no generated artifacts. The original SRS is retained separately; owner answers are additional source data. Resuming rechecks source interpretation, planning, traceability and independent review. Answers never waive compliance or automatically clear a finding. Full specification reconciliation remains conservative; this is not a durable per-task scheduler or guaranteed minimal re-execution.

Published previews and ZIPs cannot use this resume path; existing staged feedback remains their edit path. Failures before a specification exists still require corrected source/retry. Owner-approved public content can pass the copied-source heuristic, but internal review markers remain forbidden. Original source table layout is retained when clarification text is appended.

Evidence: 222 backend tests passed and frontend TypeScript/Vite build passed. Live GPT-4o pilot verified supplied channels reached one source-required form and independent review returned READY. HTTP smoke verified persistence, authenticated actor attribution, stale revision rejection, foreign asset rejection and unanswered blockers preventing enqueue. Temporary smoke records were removed. Evidence files: standards-review/production-pilot/owner-review-results.json and owner-review-api-results.json. Full end-to-end resume-to-publication and benchmark matrix remain release gates.
