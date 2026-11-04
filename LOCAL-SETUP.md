# Local setup — verified 7 October 2026

Code copied from `C:\Users\Ankur Awasthi\Downloads\UXOrchestration\UXOrchestration`.

## Running application

Portal: http://localhost:8080

API documentation: http://localhost:8000/docs

Docker Desktop and WSL are installed. PostgreSQL with pgvector, Redis, API, worker, and frontend are running. PostgreSQL and Redis health checks pass. API health passes directly and through the frontend proxy; portal renders in the browser.

## Verification

- Frontend production build passed.
- Docker Compose configuration validated.
- Backend tests including artifact-download regression: 14 passed (one upstream deprecation warning).
- Fixed migration 0005 to skip adding the asset category column when initial model metadata has already created it. Fresh database migrations completed successfully.
- Created the `Setup verification` sample project. Its queued run was processed by the worker and reached `WAITING_FOR_APPROVAL`.
- Fixed artifact endpoints to use the same run directory as the worker. Artifact content HTTP 200 and ZIP contents verified.
- Downloaded and inspected `setup-sample-output.zip`, containing `index.html` and `manifest.json`.

No model credentials were configured; the smoke test used the deterministic local adapter. Configure a provider and model credentials in the portal for model-driven generation. The previously collected DBIM/GIGW graph and toolkit assets have not been imported into this application.

## Restart and stop

Start Docker Desktop and wait for its engine, then run:

```powershell
cd 'C:\Users\Ankur Awasthi\Documents\ChatGPT\ux-orchestrator\UXOrchestration'
powershell -ExecutionPolicy Bypass -File .\Start-Application.ps1
```

Stop with `Stop-Application.ps1`; it preserves persistent volumes. Local authentication is enabled by the supplied development configuration.


UI technology and multi-page preview are now installed. See IMPLEMENTATION-NOTES.md for features, verification and limits. There are six running services, including preview on localhost:8081. Latest backend test count: 23 passed.
