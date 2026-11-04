# UI technology and multi-page preview — 7 October 2026

## Delivered

Project setup: Project → Requirements → Assets → UI technology → UI approach → Review.

- Step 4 selects HTML or React. Step 5 selects Standard UI Plan or DBIM compatible (DBIM-guided output).
- Existing projects/runs default to HTML. New runs snapshot technology, approach, requirements, rule-set version, knowledge-base selection, and uploaded asset IDs.
- HTML generation supports multiple pages with shared CSS/JavaScript. React generation supports components and hash routes, with source, package configuration, page manifest, and run instructions.
- The worker compiles React with a trusted esbuild wrapper. It does not execute generated npm scripts or Vite configuration. Imports are restricted to generated source and approved React dependencies.
- Source & preview has run history, page/route selection, desktop/tablet/mobile widths, refresh, source inspection, and ZIP download.
- A separate preview service listens on localhost:8081. The iframe has an opaque origin, with scripts/forms enabled for mock interactions; CSP blocks fetch connections and form destinations.
- Source-linked DBIM/GIGW extraction imported: 902 rules, rule excerpts, checklist items, and design tokens; 297 evidence pages. No UX4G source used. DBIM fallback applies the source Blue palette and verified desktop/mobile typography. Uploaded logos, fonts and imagery are available to generation and included in exports.
- ZIP includes source, supplied assets, pages.json, README.md, and validation-report.json.

## Verification

23 backend tests pass, including four technology/mode builds, unsafe-import rejection, missing-resource failures, legacy technology defaults, and artifact endpoints. Production frontend build passes.

All four combinations generated four pages, reached WAITING_FOR_APPROVAL, and exported nonempty ZIPs. Browser checks confirmed rendering, React route changes, and mock form submission. DBIM heading size verified at 36px desktop and 24px mobile. Uploaded demo logo rendered in React and was present in its ZIP. Run choices and requirements remained unchanged after editing the project.

See implementation-verification.json and ui-verification.json for sample run IDs. The four Preview verification projects remain available in the portal.

## Practical limits

No model credentials are configured; verified samples use the deterministic prototype generator. It recognizes explicit `Pages: Home, Services, Application, Contact` lists and common screen names. Configure a provider under Configuration for model-driven generation from richer SRS analysis.

Preview is available after a successful build, not while source is partially generated. React currently targets React/ReactDOM and hash routing. Additional libraries need an approved build dependency setup.

DBIM mode is guidance, not certification. Structural checks and missing approved assets are reported; full browser accessibility, visual conformity, context-specific mandatory requirements, and manual standards evaluation remain required. The source extraction and contextual token use are not a fully audited executable compliance rules engine. Backend-dependent interactions use mock data.
