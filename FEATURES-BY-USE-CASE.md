# UX Orchestration — Key Workflow Improvements

**Meeting guide · 23 October 2026**

This document covers five parts of the generation workflow and the improvements made in each: planning, prompt preparation, model selection, screen implementation, and versioning.

## Workflow overview

```mermaid
flowchart LR
    A[3. Requirements to plan] --> B[4. Build prompts]
    B --> C[5. Route to models]
    C --> D[6. Design and implement screens]
    D --> E[Review version]
    E --> F{More planned screens?}
    F -- Yes --> G[9. Generate next version]
    G --> D
    F -- No --> H[Complete planned UI]
```

```mermaid
flowchart TD
    SRS[Source SRS] --> R[Requirements and route plan]
    R --> T[Dynamic tasks based on planned work]
    T --> SH[Shared tasks: data, layout, integration]
    T --> UX[Per-screen UX/design task]
    UX --> IM[Per-screen implementation task]
    IM --> RV[Per-screen review task]
    RV -->|Findings| FIX[Correction task]
    FIX --> RV
    SH --> IM
```

## 3. Requirements, routes, and task planning

### Summary

The application turns the analyzed SRS into a plan of UI-relevant requirements, routes, screens, and implementation tasks. Planned screen tasks are created from the SRS inventory; shared work such as mock data, shared layout, integration, verification, and packaging can be planned separately.

### What improved

- Requirements are linked to source IDs and excerpts so planned screens have traceable source context.
- The plan distinguishes user-facing screens from external or backend obligations that cannot be implemented by a frontend generator.
- Work is expressed as bounded tasks instead of asking one generation request to build the whole application.
- Dynamic task count follows the routes and work identified in the SRS; it is not fixed to a preset number of screens.
- Dependencies can represent shared work and the design → implementation → review sequence for each screen.

### Benefit

Each screen can receive a focused task and relevant requirements. The workflow can show what needs to be built and how planned work maps back to the SRS.

### Limitation and next improvement

An incorrect or ambiguous SRS interpretation can still produce an incorrect plan. Improve this by measuring requirement and route coverage against human-reviewed SRS examples from multiple domains, and by detecting conflicting or unclear source statements.

## 4. Shared and screen-specific prompts

### Summary

The Prompt Builder prepares a shared product-wide brief and a separate prompt for each screen. The shared brief defines the design system, technology, accessibility, responsive behavior, asset policy, and implementation constraints. Each screen prompt adds its source-linked task, fields, controls, interactions, states, content, and navigation.

### What improved

- Shared instructions establish one coherent visual language across the generated application.
- Screen-specific instructions give each route its own purpose, composition, fields, states, and interactions.
- Prompts carry source requirements and excerpts into implementation and review tasks.
- Visual guidance is more explicit about hierarchy, typography, spacing, reusable components, imagery, icons, responsive behavior, accessibility, and meaningful mock content.
- The prompt package can be inspected, making it easier to see what instructions the model received.

### Benefit

Screens can be visually consistent without forcing every route into the same layout. The model gets implementation-level guidance instead of only a broad SRS summary.

### Limitation and next improvement

Prompts improve direction but cannot guarantee that a model follows it or produces polished UI. Compare prompt revisions using rendered results across different SRS domains, and keep regression examples for generic layouts, missing interactions, irrelevant imagery, and leaked prompt text.

## 5. Model selection by task

### Summary

With Novita configured, the application can assign different models to planning, design, coding, visual review, and verification. If a role has no specific selection, it uses the configured default model.

### What improved

- Model selection is role-based rather than requiring one model to handle every kind of work.
- The model catalogue can be loaded and a model selected through the application UI.
- Usage metrics, including provider-reported token use, can be recorded for generation work.
- Model routing works with the agent/task workflow, so the selected model can match the task type.

### Benefit

The application can use models suited to different tasks and inspect the cost/usage reported for each run.

### Limitation and next improvement

Multiple models do not remove provider timeouts, rate limits, truncation, network errors, model mistakes, or costs. Benchmark model-role combinations on the same reviewed SRS examples and compare quality, completion rate, latency, and token use before setting defaults.

## 6. Screen design, implementation, and review tasks

### Summary

For each planned screen, the workflow can create a UX/design task, an implementation task, and a review task. It can also create shared tasks for mock data, shared layout, integration, verification, and packaging.

### What improved

- Screen generation is split into focused route-sized work rather than a single oversized implementation response.
- The UX/design task can produce a screen-specific blueprint before implementation.
- The implementation task receives the screen prompt and relevant source requirements.
- A separate review task checks the screen against its assigned source and visual criteria.
- Findings can return the screen to correction and review; tasks and dependencies appear in the workflow map.
- The number of screen tasks is determined by the SRS plan, not a fixed five-screen assumption.

### Benefit

Smaller, traceable tasks make it easier to see which screen needs work and which requirements it should address. Review can find gaps before the complete application is packaged.

### Limitation and next improvement

Task completion does not prove screen quality, and provider failures can interrupt the workflow. Measure correction success and task completion by screen type; improve recovery and dependency scheduling while preserving shared-file safety.

## 9. Incremental versions

### Summary

The SRS screen plan can be grouped into sequential versions. A user reviews the current version, then starts the next version for remaining planned screens. Later versions carry forward earlier UI, shared design context, mock data, and handoff information.

### What improved

- Large screen inventories can be delivered in smaller reviewable releases.
- The first version can prioritize an important connected user journey; later versions add the remaining planned routes.
- Each version can show included and remaining screens, keeping scope visible.
- Continuity information helps later work retain the established design and existing UI behavior.
- Version planning is based on the SRS workload; larger plans may use five to seven versions, while smaller projects can use fewer.

### Benefit

Users can evaluate and improve a smaller set of screens before expanding the application, and later generation has earlier work to build on.

### Limitation and next improvement

Versioning alone does not guarantee better UI, complete requirements, or consistent navigation. Validate version grouping across different SRS domains and add cross-version checks for route coverage, journeys, shared components, design consistency, and regressions.

## How these improvements fit together

```mermaid
flowchart LR
    PLAN[Plan from source] --> PROMPT[Give each task clear instructions]
    PROMPT --> MODEL[Choose model by task]
    MODEL --> BUILD[Design and build planned screens]
    BUILD --> REVIEW[Review and correct]
    REVIEW --> VERSION[Deliver a reviewable version]
    VERSION --> NEXT[Continue with remaining screens]
    NEXT --> BUILD
```

The five improvements form one workflow: source analysis determines the work, prompts describe the work, model routing performs it, screen tasks implement and review it, and versions deliver it in manageable stages.

## Verification note

The backend suite most recently passed **637 tests**, with one upstream LangGraph deprecation warning. This documents tested behavior, not universal SRS coverage, visual quality, or production readiness. This file is documentation-only; tests were not rerun for this edit.
