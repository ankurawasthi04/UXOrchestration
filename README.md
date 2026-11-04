# UX Orchestration

UX Orchestration turns an uploaded or pasted SRS into a traceable, reviewable frontend website project. Users choose HTML or React and either Standard UI or DBIM-guided UI, follow generation and review in the application, refine the preview, and download the result as a ZIP.

The generated website is frontend-only and uses mock data for interactions. Backend services for the generated product and DBIM/GIGW certification are outside the deliverable. Review each run’s source coverage, test evidence, visual findings, compatibility checklist, and manual obligations before using its output.

## Meeting readout

For the end-to-end feature inventory and a presenter-ready walkthrough, see [ONE-WEEK-MEETING-READOUT.md](ONE-WEEK-MEETING-READOUT.md).

## Run locally

Requirements: Docker Desktop with Compose.

```powershell
docker compose up --build
```

Open the application at http://localhost:8080 and the API documentation at http://localhost:8000/docs. The local stack includes the frontend, API, PostgreSQL, Redis, generation workers, browser validator, and preview service. Persistent volumes keep local database and workspace data across container restarts.

## Configure models

Open **Configuration** in the application to configure an OpenAI-compatible provider or Novita. Novita model choices can be assigned to planning, design, coding, visual review, and verification roles. API keys are write-only through the API and encrypted in PostgreSQL. For production, set `APP_ENCRYPTION_KEY` from a managed secret and configure the same key for the API and worker services.

Provider access, model availability, network access, latency, rate limits, and output limits affect each run. Configure and test the provider before starting model-driven generation.

## Screen worker execution

Independent route workers can build UX plans and first-pass screen candidates concurrently. `PROVIDER_MAX_CONCURRENCY` bounds those workers and the existing shared provider-admission gate; it defaults to `3` and can be raised or lowered in `.env`. The generator keeps each candidate in a route-specific checkpoint tied to its exact prompt. The coordinator then validates and independently reviews each screen in SRS route order, merges CSS, JavaScript and CDN dependencies deterministically, saves accepted checkpoints, and publishes live HTML previews in that same order. A matching candidate can be resumed after interruption; a changed prompt or incomplete candidate must be generated again. SIMPLE_POC source-coverage gaps remain labeled Partial POC.

Provider requests and reported token use remain observable in the run record. The concurrency setting controls simultaneous work; it does not impose a total token or request allowance.

## Verify backend tests

From the repository root, with Docker running:

```powershell
docker compose exec worker sh -lc "cd /app && PYTHONPATH=/app pytest -q tests"
```

The ten-case synthetic SRS corpus is mounted read-only into the API and worker test containers. The normal suite validates it instead of skipping the corpus check.

The meeting readout records the most recent test count and explains what that evidence does and does not establish.

## Important scope

Standard runs can use relevant public-domain or Creative Commons assets discovered by the application and may use HTTPS CDN resources. DBIM runs use versioned DBIM guidance and approved/local assets. Compatibility findings are review evidence, not a certification. Human review remains necessary for official identity, authoritative content, translations, accessibility, and standards clauses that cannot be established automatically.

The local application is a development/proof-of-concept environment. Production identity, deployment hardening, tenant isolation, retention policy, operational monitoring, and recovery procedures need their own implementation and review.
