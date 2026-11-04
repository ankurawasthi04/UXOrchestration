# Preview feedback updates

Open Source & preview, choose a built run, and use Refine this UI below the preview.

Feedback updates the selected run in place. It does not create a new run or version. The run ID, preview URL, artifact IDs, and ZIP link remain stable. After success the preview refreshes automatically and the source files and ZIP contain the updated output.

- Feedback targets the current dropdown page, selected pages, or all pages.
- Selected-page changes replace only the main region. HTML output and the local React template are supported; other React layouts require All pages for shared-component edits.
- All-page feedback refines the existing source through the configured model provider. Routes, assets and source are retained except requested edits. There is no silent full regeneration or template fallback.
- Color changes require All pages. Standard allows native color pickers. DBIM offers one source-transcribed primary palette group (2.1 / Figure 1), darkest primary for footer use (5.6), and a secondary accent shade from the same group. The accent role is an application convention. Full rendered contrast and compliance still require review.
- Color-only updates work locally. Text feedback requires a configured provider.
- Updates build in temporary folders before replacing existing source and preview. Temporary backups support rollback and are removed after successful publication; they are not exposed as versions. Failed provider/build/publication updates preserve existing output and restore its previous run/approval status.
- Success resets approval to Ready for review on the same run. Old approval events remain audit history; the modified output needs approval again.
- Feedback instructions remain private run metadata and are not public page copy. Progress and failure messages appear in the feedback panel.
- Simultaneous submissions on one run are rejected while its update is running. Existing runs created by the previous version feature remain available; new feedback creates no additional runs.

## Verification

81 backend tests passed, including submission without a new Run record, duplicate submission rejection, stable artifact IDs, and filesystem rollback after failed database commit. The production frontend build passed. Live DBIM feedback was applied to a demo under the same run ID; run count and artifact IDs remained unchanged, updated ZIP and automatic preview refresh were verified. The Public Info Website output was not changed by these tests.

All-page feedback now uses exact source substring edits, with one bounded correction for invalid matches. Feedback provider read timeout is 180 seconds (connect/write/pool remain bounded). Provider read timeouts are not automatically retried. Private reports and manifests are omitted from editable model context. Verified the saved search-alignment feedback and Purple palette on run f17b6eec without creating a new version.


Homepage carousel requests now include manual slide controls, keyboard support, responsive layout and selected existing assets. Simple add requests work locally. Missing assets referenced inside React source are rejected before publication. Verified same-run f17b6eec preview and ZIP, other pages and route manifest preserved. 85 backend tests passed. DBIM A.4.1.2 / 7.4 requires the approved first CCPS banner; the current carousel retains a manual review finding until that banner is supplied.

Selected-page feedback now gives the provider one bounded correction attempt for invalid JSON, mismatched route keys or forbidden structure. The correction names the offending routes/tags and requires inner main HTML and inline local styles. Repeated violations still preserve the prior output. Verified with a regression test; 86 backend tests pass.

Accepted response envelope selected_main_regions retains exact-route and forbidden-tag checks. Live homepage compact form feedback applied through the app provider flow on the same f17b6eec run: 400px desktop, fits 390px mobile, 13 other pages and stylesheet unchanged, updated ZIP verified. 87 tests passed.
