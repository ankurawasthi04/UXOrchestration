# Production actions and acceptance gates

Scope: generated HTML/React frontend only. Both Standard and DBIM use the same source requirements; DBIM adds applicable standards and approved assets. No generated business backend. Documents cannot grant agent permissions.

The verified pre-change code backup remains in ../backups/ux-orchestrator-20261010-112305. This is not a database-volume backup.

## 1. Establish the benchmark contract

Deliverables: versioned source documents, expected screens/fields/states/workflows, prohibited additions, supplied fixture records, manual/external obligations and review decisions. Start with the five synthetic products in standards-review/benchmarks/corpus.json. Add real, anonymised PDFs with tables, scans, conflicting requirements and long appendices. Expectations must be reviewed before seeing generated output.

Acceptance: every source requirement has a disposition; required journeys have outcomes; no silent omitted requirements or invented screens; supplied records survive unchanged. Run all HTML/React × Standard/DBIM combinations. Record per-case coverage, functional outcomes, visual review, elapsed time and model usage. Synthetic cases alone are insufficient for universal-document claims.

Status: initial five-case corpus created and GPT-4o source-ID planning checks executed for all five. These retained every source ID but exposed unsupported generic Home screens in the previous planner. Contract version 6 was rerun across all five: the source task now occupies / except the informational case where Home is required. Full generation matrix and independent human review remain open.

## 2. Execute frontend journeys

Deliverables: a source-derived test-plan agent and restricted Playwright executor. Tests use literal selectors/actions with fresh storage per case; no arbitrary scripts, remote services or tool permissions. Record each action, assertion, failure step, source quote and reason for manual checks. Bound cases, steps and time. Keep unsupported actions explicitly manual.

Acceptance: working controls pass; deliberate wrong outcomes fail; storage does not leak; unknown routes/obligations and script actions fail validation; model plans cite source; failed journeys prevent approval. Presence/build checks do not substitute for workflow tests or standards evidence.

Status: implemented and connected to generation and staged same-version feedback. Deterministic browser controls exercised. GPT-4o source-plan pilots exposed real submission defects and native/custom assertion differences; the resumed Standard HTML and DBIM React pilots both passed their two source-derived journeys. See standards-review/production-pilot/journey-pilot-status.json. Initial actions cover click/fill/select/check and visible/text/URL/native/custom-validation assertions. Downloads, drag-and-drop, uploaded files, detailed keyboard sequences and visual assertions remain additional capabilities.

## 3. Replace ambiguous source classification

Deliverables: source-backed semantic table classification into domain records, requirements, navigation, role matrices, acceptance tests and governance evidence. Split mixed requirements into frontend behaviour, mock demonstration and external obligations while retaining original IDs and source offsets. Reject invented recovery/security screens.

Acceptance: independently labelled table corpus; every table receives a disposition and quote; uncertain classifications reach owner review; fixture extraction uses only domain records; mixed requirements preserve all parts. Existing heuristics remain only an explicit fallback until comparative evidence supports replacement.

Status: core semantic interpretation implemented. Mixed requirements retain their original IDs and split into source-backed UI/service/manual parts. Structural table candidates receive semantic classifications; only domain tables supply fixtures, with rows extracted deterministically from the original source. Uncertain tables stop for review. The live GPT-4o pilot passed mixed-obligation splitting, a non-first identity column, exact record preservation and governance exclusion. Private review shows source table evidence. The application now builds a semantic inventory before planning and bypasses legacy source-register heuristics. Contract version 7 preserves source quotations, IDs, stable unnumbered IDs and block offsets. A traceability gate blocks missing inventory requirements, semantic dispositions and invalid UI mappings; private review displays the evidence. Legacy parsing remains for older direct callers. Irregular/scanned tables and an independently labelled comparative corpus remain open.

## 4. Target repairs and feedback by dependency

Deliverables: translate failed assertions into bounded repair tasks for affected screens/shared components/state; retain test expectations; rebuild and rerun impacted and regression journeys. Include dependent routes when shared shell or state changes. Publish atomically to the same version; failed update keeps the previous preview/ZIP.

Acceptance: an injected screen defect is repaired without unrelated screen loss; source scope/approved assets stay intact; regression failure rolls back; evidence fingerprint follows published source. Do not repair a test to match incorrect implementation.

Status: feedback now plans main-content versus working source edits and records requested/affected routes. Shared styling, shell, scripts or mock state conservatively expand verification to all routes; unrelated main-content edits are rejected. Original browser cases are retained verbatim, with new cases only for added obligations. Mock edits must preserve supplied records and synchronized runtime fixtures. One bounded repair of failed feedback journeys retains the same test plan; infrastructure failures do not trigger an implementation repair. New automated standards failures block publication. All journeys and rendered pages are checked before same-version atomic publication. Precise component dependency scheduling and broader repair success evidence remain open. A failed repair remains blocked, never certified by the repair attempt itself.

Live acceptance status (2026-10-10): NOT COMPLETE. Two failed feedback updates preserved the previous ZIP byte-for-byte, preview and original assertions; the second exercised the bounded repair. The synthetic baseline itself contained invalid test preconditions, so successful feedback publication has not been established. Backend suite: 233 passing; frontend build passes. The next action is source-derived test-plan validation for valid versus invalid inputs, custom save controls and observable field values. Do not repair correct UI to satisfy a false test expectation.

## 5. Resolve owner input and external evidence

Deliverables: private review controls for each question/finding with owner answer, approved asset/content/evidence, disposition and audit history. Resume affected tasks only. Separate reversible design defaults from indispensable missing behaviour. Government identity, translations, policy text and content dates require authoritative inputs.

Acceptance: unanswered required inputs block only dependent work; no fabricated facts; all dispositions are attributable; completed manual evidence cannot be inferred from an automatic pass.

Status: owner answer/approved-content controls, project asset upload/approval selection, attributable answer history and optimistic review revisions implemented. Specification-blocked runs without artifacts can resume on the same run after blocking findings are answered. Answers remain SUBMITTED_RECHECK_REQUIRED; source interpretation, planning and independent review run again. Only validated checkpoints with unchanged inputs are reused. A live GPT-4o Standard HTML pilot completed owner-answer submission, same-run resume, generation, browser verification, ready preview and downloadable ZIP. Earlier strict source-ID and reviewer wording failures were corrected through bounded validation repairs; blocked review remains available if pre-specification analysis fails. Existing previews remain on the atomic feedback path. Generic per-task scheduling, pre-specification extraction clarification, external-evidence approval and targeted dependency resumption remain open.

Acceptance qualification: preview/ZIP availability does not mean functional success. The strict live pilot reached review with release_status BLOCKED because source-derived journeys failed; full resume-to-functional-acceptance remains open. Subsequent fixes provide exact source excerpts to the test planner, reject known missing required-input preconditions for native submission, and separate actual domain records from planning metadata in fixture inputs. Custom-control preconditions and inappropriate error-state assertions remain unresolved. All four identified synthetic pilot projects/runs were removed after recording evidence; existing user projects were retained.

## 6. Recovery and resource controls

Deliverables: persistent per-task checkpoints, cancellation checkpoints, retry/requeue, idempotent publication, per-run token/request/time limits, provider throttling and measured isolated concurrency. Task attempts and repair budgets must have unambiguous meanings. Do not introduce concurrent shared-contract writes before isolation is proven.

Acceptance: kill/restart worker during each stage; resume without duplicate artefacts or paid calls for validated cached results; cancellation stops further work; budgets stop before the next paid call; load tests show no cross-run assets/state and predictable queue behaviour.

Status: existing validated checkpoints, bounded model repairs and sequential execution remain in place. Global budgets, durable task scheduler, cancellation and load/recovery evidence remain open.

## 7. Production security and operations

Deliverables: authenticated deployment and project authorization; tenant-scoped storage; uploads/URL-fetch limits; untrusted document and generated-code isolation; retention/deletion; secret redaction; backups of database/workspace volumes; monitored restore procedures. Keep browser validator on its isolated network.

Acceptance: access-control and malicious-input tests, isolation tests, audited secret handling, measured restore drill and deployment review. Local AUTH_MODE is not a public deployment configuration.

Status: isolated browser/network boundaries exist; production identity/tenant architecture and operational audit remain open.

## 8. Release evaluation

Deliverables: completed benchmark matrix, real-user pilots, responsive visual and interaction review, applicable DBIM/GIGW checklist with automated/manual evidence, actionable issues and explicit release decision.

Acceptance: no required source omissions or failed journeys; all remaining manual/external obligations have recorded disposition; cost/recovery/security gates passed. Publish measured coverage and unsupported capabilities. Do not claim any SRS is guaranteed or that presence checks certify DBIM/GIGW.

Status: release gate remains open. Full production readiness has not been established.

## Current local verification — 10 October 2026

This dated update supersedes earlier progress counts and open implementation statements above. Deployment and external identity-provider provisioning are excluded at the user's request. Durable leases, cancellation, recovery, request/token/time limits, project active-run limits and tenant-scoped API authorization are implemented and tested locally. Standard HTML/React source journeys, same-version feedback publication and deliberate regression rollback passed. The backend suite has 255 passing tests. DBIM functional acceptance remains open: the latest HTML pilot is blocked by observed form validation and saved-state failures. See LOCAL-ACCEPTANCE-20261010.md and the recorded four-flow matrix for evidence and remaining release work. Global provider throttling, broad SRS benchmarks, load/soak and crash-at-every-stage tests remain open.



## Final local implementation cycle — 10 October 2026

This update supersedes the earlier 255-test/DBIM-blocked status above. Shared Redis provider concurrency/cooldown, atomic checkpoints, source quotation binding, route-specific dynamic DOM evidence, cross-page journey prerequisites, shared workflow route retention, fresh-storage fixture preflight, five responsive viewport checks and additional accessibility/layout probes are implemented. Compatibility actions include observed candidates and manual evidence procedures; checker revision changes invalidate old rendered results. The backend suite has 285 passing tests. Four Standard/DBIM HTML/React generation pilots reached review with matching archive checksums and private-report exclusion. Final browser rechecks and additional domain outcomes are retained in the acceptance report and evidence directory; any blocked benchmark remains an open generation-quality finding.

Twenty-four concurrent synthetic provider requests and five isolated hard-exit recovery boundaries passed their bounded tests. These results do not establish production throughput/soak or real generation-worker recovery at every phase. Deployment remains excluded, and full production readiness, arbitrary-SRS fidelity and standards certification are not claimed. See LOCAL-ACCEPTANCE-20261010.md for the measured scope and retained limits.

### Final local acceptance — 12 October 2026
288 backend tests passed. Four core Standard/DBIM HTML/React pilots passed functional checks; broader appointment/inventory journey acceptance still fails. Latest evidence and limitations are in LOCAL-ACCEPTANCE-20261010.md. Synthetic projects removed; all eight user projects and 73 runs preserved. Deployment remains excluded. Production readiness is not established.

