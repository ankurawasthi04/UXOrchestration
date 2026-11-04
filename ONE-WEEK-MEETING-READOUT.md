# UX Orchestration — One-Week Meeting Readout

**Current application capability inventory · 23 October 2026**

This document is a meeting script and a feature reference for the current application. It follows the user journey from creating a project through reviewing and downloading a generated website. It describes the working tree as it exists today; it does not claim that every SRS will generate perfectly or that the application is production-certified.

## Additions and major improvements in the last week

The project checkout has no Git commit history, so the timeline below uses the source and test-file modification dates as an approximate record. The main implementation cluster is 19–23 October 2026. It describes features added or materially strengthened during that period; some underlying project, generation, and download capabilities existed earlier.

### The five core improvements

1. **SRS chunking and recovery:** Long SRS documents are split into source-complete analysis chunks, with progress and saved-section resume so one provider failure does not discard already completed analysis.
2. **Multiple models for different work:** Novita models can be routed by role, such as planning, UX design, screen coding, visual review, and independent verification. Per-run token and request usage is recorded for visibility.
3. **Shared and screen-specific prompts:** The Prompt Builder creates a product-wide visual/technical brief and a separate route brief for each screen, carrying that screen’s requirements, fields, controls, states, assets, and task context.
4. **Specialized screen agents:** The workflow can create UX-design, implementation, and review tasks for each planned screen, alongside shared tasks such as mock data, shared layout, integration, and packaging. The number of screen tasks comes from the SRS plan rather than a fixed screen count.
5. **Visual review loop:** The generated pages are rendered for desktop and mobile review. Findings name visible issues and suggested fixes; a bounded correction pass can improve the screens before the user reviews the output.

### Other improvements added around those five

- **Better source-to-screen traceability:** Preserve source requirement IDs and excerpts where available, classify obligations, map UI requirements to routes, and expose what remains external or manual.
- **Agent workflow visibility:** Show fixed role agents and applicable dynamic tasks in execution order, with dependency links, statuses, evidence, and history; hide agents that do not apply to the selected mode/run.
- **Frontend journey checks:** Derive browser checks from planned SRS interactions, report pass/fail/manual states, and allow focused correction when a generated journey fails.
- **Incremental screen versions:** Group connected screens into releases and carry prior routes, mock data, design context, and per-version README handoffs forward. Short SRSs may need fewer than five versions; larger plans are bounded to five through seven.
- **Live HTML progress preview:** Let the user inspect HTML screens as they complete; React preview is shown after build.
- **More useful visual assets:** Standard flow can discover relevant, licensed images and use approved HTTPS CDN resources; DBIM stays on approved/local assets and versioned guidance.
- **Safer feedback updates:** Apply changes to selected routes or all pages within the same run/version, check shared dependencies, and preserve the old preview and ZIP if publication fails.
- **Clearer quality evidence:** Keep build/runtime checks, source-presence evidence, functional journeys, visual review, and DBIM/GIGW manual obligations distinct so a presence check is not presented as a compliance certificate.
- **Screen-response recovery:** If the model response omits required screen fields, regenerate the complete response instead of trying to patch a field that does not exist. This fixes the raw `KeyError('html')` failure seen in a recent run.

### 19 October — SRS interpretation, DBIM references, and assets

- Added a reusable DBIM ministry-home sample with shared identity, navigation, design tokens, homepage composition, and supporting local data/styles. This gives DBIM generation a concrete structural reference rather than relying only on prose.
- Strengthened source interpretation and requirement-to-route bindings so source obligations can be classified and linked to UI work, external work, or review evidence.
- Added DBIM/GIGW compatibility evidence and template-reference selection, and improved asset-reference checks and visual-asset planning.

### 21 October — More structured planning and agent tasks

- Expanded SRS planning contracts and route/navigation planning, including source-linked page tasks and cross-page journeys.
- Added richer task contracts so fixed agents own capabilities while screen-specific and shared-work tasks can be instantiated from each SRS.
- Improved SRS analysis progress/resume handling and run execution controls/checkpoints.
- Added configuration and workflow UI work for the agent/model setup.

### 22 October — Novita model routing, inspiration, and workflow evidence

- Added role-based Novita model routing for planning, design, coding, visual review, and verification, alongside model catalogue/configuration support.
- Added optional Standard-flow research of public websites in the same product domain. The results are used as structural inspiration; the generated interface is expected to retain its own identity.
- Expanded the live agent workflow map to show applicable fixed agents, dynamically created tasks, dependencies, status, evidence, and the execution timeline.
- Added source-derived frontend journey planning/execution and clearer POC acceptance/recovery reporting.

### 23 October — Incremental releases, live preview, and quality feedback

- Added SRS-sized incremental screen versions. Connected routes are grouped into releases; the user can generate the next slice after reviewing the current one. Each release carries forward routes, design/mock-data context, and a detailed README handoff.
- Added partial HTML preview as completed screens become available; React preview remains available after its build completes.
- Improved rendered desktop/mobile review and actionable visual correction, including stronger Standard-flow asset discovery and more route-specific design prompts.
- Strengthened scoped preview feedback: current page, selected pages, or all pages; color updates; dependency-aware rechecks; same-version publication; and preservation of the prior preview/ZIP if an update fails.
- Fixed a generation recovery defect where a correction patch could fail with the opaque `KeyError('html')` when the model returned an incomplete screen schema. The workflow now requests a complete screen response for missing schema fields and reports a clear error instead of that raw key error.

### Foundation that predates this week

The project workspace, basic SRS/project setup, Standard and DBIM choices, HTML/React output, initial LLM configuration, run monitor, preview/source inspection, and ZIP download are the earlier foundation. This week’s work mainly made that flow more traceable, incremental, model-aware, visually reviewable, and recoverable.

## Read-aloud introduction

“UX Orchestration turns an uploaded or pasted Software Requirements Specification into a reviewable frontend website project. A user creates a project, chooses HTML or React and either Standard UI or DBIM-guided UI, then follows the run as requirements are mapped to pages and page-specific work is generated. The application can preview pages, run build and browser checks, show visual and compatibility findings, accept feedback, and package the generated project as a ZIP.

“The application generates frontend interfaces only. It uses mock data to demonstrate interactions; it does not create production backend services, perform real payments, or certify DBIM or GIGW compliance. The result is a traceable, editable prototype package that a person can review and continue developing.”

## Demonstration path: project creation to ZIP download

### 1. Create a project

From the workspace dashboard, select **New project**. The setup wizard collects the project name and description, SRS, optional design assets, output technology, and UI approach. A saved project can be edited and rerun; each run records the selected settings so its mode and technology remain fixed for that run.

### 2. Add and inspect the SRS

The user can paste requirements or upload a PDF, DOCX, TXT, or Markdown file. The extraction step preserves the document text and reports how it was read. PDFs with scanned pages can use OCR, including English and Hindi; DOCX extraction includes paragraph and table content and document headers and footers. The user can inspect or download the extracted text and extraction report.

Long documents are analyzed in source chunks. Progress shows completed and total chunks, and saved analysis can be resumed after a provider failure. The extracted source remains distinct from the editable requirements draft. This reduces silent truncation and makes extraction issues visible; it does not guarantee that every ambiguous sentence, diagram, or scanned table has been interpreted correctly.

The planning workflow builds a source-linked inventory of requirements and obligations, preserves supplied requirement IDs and source excerpts where available, and maps frontend work to planned screens and routes. It separates interface work from obligations that need backend implementation, authoritative content, or human review. Those external obligations can be recorded for review, but this application does not implement the backend service.

### 3. Add visual assets

Users can upload logos, banners, fonts, color palettes, icons, illustrations, personas, emblems, references, and other files. The application suggests a category from model analysis or file metadata; the user can correct the category. Uploaded assets are associated with the project and can be selected for generated pages.

For **Standard UI**, the application can search public image sources for a small set of relevant, openly licensed images, download supported image formats, retain source and attribution details, and make the assets available to the generated project. Standard screens may also use purposeful HTTPS CDN resources when the generated design calls for them. Network availability, image relevance, and licensing suitability still need review.

For **DBIM**, generation is constrained to approved or uploaded local assets. It does not use remote CDN assets in generated screens. Official identity marks are not invented; users should provide the approved logo or emblem and verify the resulting identity treatment.

### 4. Choose output and design approach

The user selects **HTML** or **React**. HTML produces separate page files with shared styling and behavior. React produces a React application with route-based page views and a buildable project structure.

The user then selects:

- **Standard UI Plan** for a modern, product-specific interface. This path can inspect a small set of public websites in the same domain for structural inspiration, then adapts useful patterns to the SRS rather than copying their branding.
- **DBIM compatible** for a government-oriented UI planned against an enabled, versioned DBIM rule set and related knowledge. Users can supply ministry/department identity, select a rule-set version, and optionally select a knowledge base.

The DBIM choice changes the design constraints, asset policy, planning context, and compatibility review. It is a guided generation mode, not a certificate of compliance.

### 5. Configure model use

The configuration area supports an OpenAI-compatible provider setup and Novita model catalogue selection. For Novita, different model choices can be assigned to planning, UX design, coding, visual review, and independent verification. A stage uses its assigned model when configured and otherwise uses the provider’s default model.

The application records model request and token-usage details for the run so the user can see reported input/output use and model activity. API keys are write-only in the settings API and stored encrypted in the local application database. Model availability, rate limits, timeouts, output length, network access, and account balance remain external dependencies; model configuration cannot guarantee successful output on every attempt.

### 6. Watch the run and agent workflow

After **Generate website**, the application queues the run for background processing. The run monitor displays the main stages: requirements, planning, mode review, generation, validation, review, and packaging. Run events explain what is happening and record failures or retries.

The **Agent workflow map** combines fixed capability owners with dynamic tasks created for the SRS and run. Depending on the selected mode, the map can show requirements analysis, route planning, prompt building, domain research, Standard or DBIM design work, shared mock data, per-screen UX and implementation, review, compliance, correction, integration, verification, and packaging. Only applicable agents are shown. Groups are ordered by first activity; dependency arrows, required-task badges, statuses, evidence, and a timeline help explain task ownership and order.

The map represents the recorded execution plan and task history. Dynamic tasks are created from the planned work; they are not a promise that each screen runs in parallel. Run token and request figures are usage information, not a guarantee of provider capacity.

### 7. Generate screens and see progress

The prompt-building stage creates a shared design and implementation brief plus route-specific instructions. Screen work receives the relevant source requirements, fields, controls, interactions, states, assets, mock-data schema, navigation context, and UX blueprint. The intent is to keep each screen tied to its source task while giving the design enough detail to produce a coherent interface.

An HTML run can publish a partial live preview as individual pages finish. React preview becomes available after the application has been assembled and compiled. Generated pages use local mock data for frontend interactions; no real backend service is generated.

For substantial SRS inventories, the planner groups connected screens into an incremental version plan, typically between five and seven releases when there are enough screens. Smaller inventories use fewer releases. Version 1 generates its assigned routes; the user can select **Generate next version** from the preview when more routes remain. Later versions carry forward the previous routes, assets, mock data, design decisions, and a continuity README so the generated site can grow without restarting from an empty shell.

### 8. Validate and review

Before packaging, the application checks generated files and local references, compiles React output, inspects rendered pages, and records applicable source coverage and browser-runtime findings. When available, the browser validator exercises source-derived frontend journeys. A visual review examines desktop and mobile screenshots and can return actionable findings for a bounded correction pass.

The preview area lets a reviewer select a project and version, inspect generated pages, switch viewport width, view source files, and inspect run-specific evidence. Depending on the run, review artifacts can include:

- SRS screen and requirement coverage;
- planned routes and version scope;
- browser journey plan and results;
- desktop/mobile visual-review scores and findings;
- selected asset usage and attribution;
- DBIM/GIGW compatibility checklist and suggested fixes;
- agent task graph and execution timeline.

Compatibility checks distinguish observable structure from claims that require human judgment. Text, identity, language translations, dates, legal content, accessibility, and context-specific standards requirements can require source evidence or manual review. A visible element or a structural check does not by itself prove a guideline clause is satisfied. The reviewer can approve a ready artifact after reviewing the findings; approval records the user’s review decision, not government certification.

### 9. Apply feedback and recheck

The preview feedback panel accepts a written change request for the current page, selected pages, or all pages. The user can also adjust colors; DBIM color choices are restricted to configured guideline palette choices, while Standard uses color pickers.

The feedback workflow edits the existing run/version rather than creating a new screen version. It identifies affected pages and shared dependencies, rebuilds the output, reruns relevant checks, and publishes atomically. If an update fails, the previous preview and ZIP remain available. A successful update refreshes the preview and ZIP and requires review again.

### 10. Approve and download

When the run is ready for review, the user checks the preview, reports, agent record, and any warnings, then approves the artifact in the application. From **Source & preview**, select the project and version, choose **Source files** to inspect the generated code, or select **Download ZIP**.

The ZIP contains the generated frontend source, assets used by the project, runtime/build files for the selected technology, and supporting handoff and validation artifacts. Versioned output includes a README describing that release’s routes, traceability, design continuity, remaining screens, and review evidence. The package is intended to be opened, reviewed, and extended by a development team.

## What the application integrates

| Area | Current capability |
|---|---|
| Project workspace | Create, edit, list, and rerun projects; preserve project-level SRS, assets, technology, mode, and DBIM configuration. |
| SRS intake | Paste or upload PDF, DOCX, TXT, or Markdown; extract full text, report extraction coverage, inspect source, and resume chunked analysis. |
| Requirements planning | Build source-linked screen/route plans and task contracts; carry requirements, fields, controls, interactions, and states into generation and review. |
| Assets | Upload and categorize identity/design files; Standard image discovery with source attribution; local-only approved assets for DBIM. |
| Model routing | Configure provider/model access; assign Novita models by work role; display request and token usage. |
| UI generation | Generate HTML or React frontend screens; use local mock data for interactions; keep backend service development outside scope. |
| Two design modes | Modern Standard design with optional domain inspiration; DBIM-guided planning with versioned rules and constrained assets. |
| Agent orchestration | Fixed capability owners plus SRS-specific dynamic tasks; live run status, dependencies, task evidence, and historical timeline. |
| Incremental versions | Plan connected screen releases, generate later slices, preserve prior routes and shared design, and include a per-version README. |
| Quality checks | Build and asset checks, rendered preview checks, browser journey evidence when available, visual review, and compatibility findings. |
| Review and feedback | Page preview, responsive viewport, source inspection, actionable compatibility review, scoped feedback, same-version update, rollback on failure. |
| Delivery | Approve a reviewed run and download generated source, assets, and handoff/validation artifacts in a ZIP. |

## What is deliberately outside the generated product

The generated deliverable is a frontend prototype. Backend APIs, databases for the generated application, authentication enforcement, payment processing, authoritative inventory, server-side roles, and production integrations are not generated. Mock data can demonstrate the user experience, but it must not be described as production security or a live service.

The current application is not a universal SRS guarantee or a DBIM/GIGW certification system. Source quality, model output, asset availability, and document layout affect results. Scanned diagrams and ambiguous requirements can need human interpretation. Visual and compatibility reports are evidence to guide review, not proof that every requirement or standard has been met. Production deployment and identity-provider setup are outside the current local demonstration scope.

## Suggested meeting demo

1. Open **New project** and show the project, SRS, asset, technology, and mode steps.
2. Upload an SRS and show extraction progress, preserved source text, and the editable analysis draft.
3. Select HTML or React and Standard or DBIM; show where Novita models and DBIM rule versions are configured.
4. Start a run. Show live stage events and the agent map, including one default agent, a generated screen task, dependencies, and model usage.
5. Open the version preview. Show the generated screen, mobile width, source view, SRS coverage, visual findings, and compatibility checklist.
6. Demonstrate scoped feedback and explain that it updates the same run/version and keeps the prior output if the update fails.
7. Approve the reviewed artifact, select **Download ZIP**, and open its README and validation report.

## Verification snapshot

The backend test suite currently passes **637 tests** (one upstream LangGraph deprecation warning). This verifies tested application behaviors and regressions; it is not a benchmark proving equal quality for every SRS. The local Docker application includes the frontend, API, PostgreSQL, Redis, generation workers, browser validator, and preview service. External model-provider availability and generated website content still require run-by-run review.
