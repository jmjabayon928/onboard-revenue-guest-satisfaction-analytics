# Native Desktop verification and page acceptance

**Synthetic data — fictional company — portfolio demonstration.** Jeff personally builds all eight primary report pages. Record Desktop build, model commit/tree, refresh timestamps, accepted warehouse/analytical identity, exact DAX results and observed security behavior. No Service security claim, no release claim.

## RLS: four identities

Use dynamic `Ship Manager` role with View as role / Other user. Derive both actual ship keys by inspecting `marts.dim_ship` (do not guess). Director `director@aurelia.example` sees both and fleet-only rows; Dawn `dawn.manager@aurelia.example` sees only Dawn; Horizon `horizon.manager@aurelia.example` sees only Horizon; unmapped `unknown@aurelia.example` sees zero business rows. Test case normalization separately with upper-case mapped identity. Verify the current simulated identity and ship count using `rls_identity.dax` if that Desktop build applies View as to DAX Query View. Some Desktop versions may not run DAX Query View under simulated RLS; verify using `USERPRINCIPALNAME()` and a known restricted ship row before treating query output as security evidence. If query view bypasses simulation, use temporary owner-local raw table visuals and exports under View as, one for each relevant table; do not commit these test pages. Hiding fields is not security.

Execute `rls_table_counts.dax` under each supported simulated identity or reproduce every table/ship count in role-simulated visuals. It enumerates 84 business/security/model tables (including 43 analytical imports) and groups all 61 ship-bearing tables by actual ship key. No unauthorised key under any manager. Compare visible counts for each ship against unfiltered director's same-ship counts and read-only SQL group counts; no restricted ship loss. Verify every fact (transaction, sailing day, PCD, guest sailing, survey, venue rating, budget, campaign), supporting marts (day context, operations, posting, budget reconciliation, quality), direct dimensions (ship, sailing, venue, product, access map) and all analytical exports individually. Map product ship keys via verified `mart_product_labels`, suppress unproven global rows. For global conformed public dimensions (date, hour, campaign definitions etc.), document why data is static/public; unknown sees no business facts or result rows. Validate hidden `security_ship_access` directly: only normalized current identity rows and correct ship keys; director 2, each manager 1, unknown 0. No exposure of other identities. Fleet-only quality/result rows visible only to director; managers see permitted ship results and not fleet-null rows; unknown sees none. For tables without ship column, enforce fleet-only unless static/public definition. Cross-check exact eligible ship set, not arbitrary count. Positive checks use real data, not just absence of denied data.

Test direct raw rows including technical keys, not just measure cards; cross-tab ship by each fact and every analytical table. Use direct table exports or drillthrough to inspect sample keys and verify complete aggregate row counts. Under director select both ships, single ship, and filter none; compare fleet estimates to certified fleet rows, not sums of ship estimates. Under managers attempt selecting other ship, clearing filters, selecting fleet, using all-pages filters, cross-highlights, tooltips, drillthrough, totals and raw table access. Fleet E9 DiD and fleet-only quality cannot leak even if requested via direct table query. Under unknown all business measures suppressed (not an apparent valid zero); static labels may remain only where demonstrably public. Test ship forecast rows, compatible month point sums, ship/month-only bands; no fleet CI. Document explicit actual versus expected per identity/table and screenshots for UI-only checks. DAX Query View evidence run without effective RLS is not RLS evidence. Desktop local View as cannot certify Service identities, workspace roles, dataset permissions, or sharing.

## Page-specific analytical verification (owner-built)

| Page | Required checks and visible qualifications |
|---|---|
| 1 Executive Revenue Overview & Outlook | Net revenue tax-exclusive, recognized costs, contribution, PCD/APCD/occupancy, service-period budget valid version, weighted yield and comparable YoY. Monthly trend and approved-vs-revised version selector; missing/zero budget blank. Forecast is historical Q1 2026 scenario; disclose recorded-availability vintage and empirical error bands not calibrated 95% prediction intervals; ship-month only bands, no sum. |
| 2 Revenue Drivers & Venue Performance | Service local day/hour and product mix; supported PCD denominator unchanged by venue/center, no hourly/product PCD or segment APCD; whole-sailing penetration not arbitrary day rate; record-level wait and weighted reservation/capacity ratios; venue and center role guards. E1 matched sea/port comparison qualified by observed support. |
| 3 Marketing & Campaign Intelligence | Eligible guest-instance-sailing population; distinct exposure, engaged/redeemed among exposed, converted among eligible assigned, treatment and control separately. M01/M02 supplementary estimator pending acceptance and integration; show eligible matched population, supported/unsupported coverage, signed fractional opportunity count and interval. No fabricated estimate. Complete eligibility-window filters only, show denominator and coverage. |
| 4 Promotion Effectiveness & Profitability | E4 supported 160 treatment/181 control design, eligible-size balance, clustered intervals, volume and revenue placebo; visible `placebo_failure_requires_review`, no definitive causal claim or placebo subtraction. E5 structural exclusion, eligible-preperiod coverage, capacity/missing/mismatch flags and contribution CI crossing zero; no conclusive positive profitability. Retail 28 unsupported treatment instances; show coverage and suppress unsupported estimates. Full-scope revenue and margin after cost once; adjacent/affected signed cannibalisation; ROI blank when cost not positive. |
| 5 Guest Experience & Satisfaction | Overall canonical eligible response NPS, CSAT, top-two, count and coverage; venue-specific CSAT separately. E9 operational/budget observational evidence; post-onset -29.35% shortfall distinct from deterioration in attainment; fulfillment conversion not unsupported paid purchase conversion. E10/E11 are associations, not causal; individual recommendation score is not NPS. |
| 6 Guest Segments | Four embarkation segment keys (loyalty, cabin, party, booking channel), distinguish transaction tier/channel. Weighted segment PCD and zero-spend populations. Precomputed declared complementary pair only; first-only opportunity not expected lift. No invented APCD allocation or dynamic cross-sell denominator. |
| 7 Sailing Drillthrough | Exact selected sailing, cross-month service and operational days, financial and venue context; feedback whole-sailing cohort vs daily visual. Check blank for noncomparable single-sailing YoY and unsupported date roles. Drillthrough and tooltip RLS restricted keys. |
| 8 Data Quality & Definitions | Exact accepted build/cutoff, artifact lineage and 43 export inventories; measured reconciliation evidence and metric definitions, Q1–Q14 outcomes only where evidenced. `n01_quality` unavailable stays unavailable; null counts not proof of pass. Show outstanding statistical release register and actual native verification status. |

All pages: explicit synthetic footer, accessible contrast and non-color cues, alt text, tab order, useful titles/labels reflecting filters, correct precision/unit, no hardcoded findings. Test report/page/visual slicers, multi-selection, totals, direct/indirect filters and unsupported hidden-column contexts; no meaningless zeros from unsupported filters. Preserve native result CSVs separately from screenshots. Owner visually verifies drillthrough and tooltip behavior in all four identities.

## Statistical release register — outstanding, not waived

Independent-seed verification; controlled-recovery of required E1–E11 generator effects and mandatory analytical rediscovery; null-effect and unprofitable-promotion scenarios through same analysis path; independent Claude private-holdout audit; fresh reproducibility and final release gates. Phase 4 qualified acceptance is not permanent waiver. E4 placebo, E5 uncertainty and structural availability, retail coverage, E9 observational and E10/E11 association and forecast vintage/interval limitations remain visible. Do not relabel them as established causal outcomes.

## What Jeff should be able to explain

- Why independent source SQL and native DAX are different evidence and why an unexecuted query is not a pass.
- Service recognition vs purchase/posting roles; exact money signs, distinct receipt/purchaser identities, PCD including nonspenders and APCD lower berths; weighted ratios, budget coverage and comparable calendar periods.
- Canonical survey response coverage, marketing denominators, accepted estimate scope and uncertainty; why NULL/BLANK differs from valid zero.
- Why ship-specific and fleet-only estimates are different rows, default-deny RLS and direct table verification, and why Desktop simulation does not certify Service.
- Why each visible Phase 4 qualification and outstanding statistical test remains a release constraint.

## Supplementary verification

Use the continuation commands and dependency table in `docs/reconciliation.md`. `rls_table_counts.dax` includes explicit `<ALL_ROWS>` totals for all 84 tables, including `_ImportMetadata` and `_Measures`; authorized identities each see one technical row per table, unknown zero. A missing total/group is not evidence of zero. `phase5_readout_cases.py` generates role-specific measure expectations from certified source rows for all 445 readouts; preserve separate native result exports per role. RLS comparator counts alone are not proof of effective identity; record `USERPRINCIPALNAME`, role-effective visual and raw-row verification. After M01/M02 approval add the new supplementary table to the complete RLS inventory and reverify raw ship/fleet and stratum scope; 84 refers to the original Agent 5.1 candidate only. Show that forecast bands remain ship/month-only even when a disconnected export filter selects one row. On promotion pages cannibalisation structurally inapplicable is BLANK, not measured zero. Statistical release register unchanged.

## U05 — Owner-local bounded native query batches

The supplied `scripts/phase5_native_batches.py` is a **batch preparation and CSV verification utility**, not a Desktop automation client. It uses Python standard-library modules and existing project modules only. Desktop Query View native execution, export compatibility and role-effective simulation are not demonstrated in the agent environment. The script preserves every existing generated case and its original ROW expression, repacks into at most 30 per UNION, checks exact case inventories and query hashes, and attaches effective identity, visible ship keys and independent sailing-day fact ship keys plus accepted import identity columns to every native result row. Missing, extra, duplicate, wrong-role, wrong-fact-scope, altered-query or wrong-import evidence fails. The unknown role must return empty ship/fact scope and no import metadata. A query executed unrestricted cannot qualify as simulated RLS merely by its filename.

### Owner procedure after approved integrated model refresh

1. In the clean integrated checkout, record approved HEAD/tree, actual PBIP path, Desktop build, refresh time, accepted warehouse guard and import hashes. Close any other Desktop models. Open that exact `powerbi/OnboardRevenue.pbip`, not a different PBIX. The CLI checks the clean Git identity and exact file path; the owner must explicitly attest the model actually opened and refreshed. Import metadata checks bind the result to accepted data, **not** a cryptographic attestation of the in-memory TMDL revision. Record screenshots or a transcript of the opened model/path and refresh, and retain them with evidence. Do not save test-only changes to source.
2. Generate readouts with `phase5_readout_cases.py` as in reconciliation.md. Create one new batch directory per role using PowerShell below. Use actual approved integrated commit and tree, not values discovered from an arbitrary checkout. Generated query folders and all evidence remain outside Git.

```powershell
$ErrorActionPreference = 'Stop'
# $approvedCommit, $approvedTree, $import and $evidence are the approved inputs.
foreach ($role in @('director','dawn','horizon','unknown')) {
    uv run python scripts/phase5_native_batches.py prepare `
        "$evidence\readouts\$role" $import "$evidence\batches\$role" `
        --role $role --commit $approvedCommit --tree $approvedTree
    if ($LASTEXITCODE -ne 0) { throw "Batch preparation failed: $role" }
    New-Item -ItemType Directory -Path "$evidence\batch-actual\$role" -ErrorAction Stop | Out-Null
}
```

3. For each role use **Modeling > View as > Ship Manager + Other user** and the corresponding exact synthetic identity. Verify `rls_identity.dax` and direct `dim_ship`/`fct_sailing_day` ship-key readouts under that identity before executing any batch. Check a manager cannot see the other ship and unknown sees zero business rows. Do not merely set a report slicer or inject an identity string into a query. If the Desktop build's Query View does not honor simulation, STOP counting these as RLS results. Query View execution as the unrestricted owner is separate functional evidence only.
4. Under verified role-effective Query View, paste/open each `batch_####.dax` and execute once. Export its full unedited native result as `batch_####.csv` in the matching `batch-actual/<role>` directory. Preserve the exact column headers, blank flags, invariant values, row counts and identity columns. No manually populated results. The accepted archive generates 3,163 cases per role: 106 batches per role, 424 total (rather than 12,652 individual queries). This is an observed **source-generation** count, not native execution. If a batch exceeds Desktop limits, rerun a fresh smaller complete batch plan only after reviewed script change; never drop rows.
5. Verify each role's exports in the same clean checkout:

```powershell
foreach ($role in @('director','dawn','horizon','unknown')) {
    uv run python scripts/phase5_native_batches.py verify `
        "$evidence\batches\$role" "$evidence\batch-actual\$role" `
        "$evidence\readouts-$role-results.json"
    if ($LASTEXITCODE -ne 0) { throw "Native comparison failed: $role" }
}
```

6. Retain all four role identity preflights and 84-table count exports (`rls_table_counts.dax`) plus direct raw checks, `phase5_rls_compare.py` results, and UI-only totals/drillthrough/tooltips. The 424 batches cover the 445 readout-family inventory only; separately execute all original warehouse, registry analytical, negative guard, raw-export and post-approval conversion cases. The same batching utility supports generated folders containing ROW/UNION queries with an exact `expected.csv` (for warehouse/analytical/guard folders use only the director expectations; do not relabel them manager expectations). Post-integration M01/M02 role folders `ship_1`/`ship_2` must be mapped using actual ship keys, not assumed Dawn/Horizon ordering, before use. Keep all other mandatory gates.

### If Query View bypasses View as

There is no demonstrated role-effective automated Desktop engine connection in this environment. Do not install DAX Studio, ADOMD libraries, third-party automation, use XMLA Service, or infer roles from command labels. Use actual role-simulated Desktop report visuals for identity, raw table access, counts and positive/negative UI checks. The original inventory entails 84 table totals per identity (336 across four identities), plus ship/fleet groups, raw access and drillthrough checks. Exact readout verification would additionally require 3,163 measure/filter contexts per identity (12,652 total), each including arbitrary TREATAS/hidden-key/ambiguous selections that cannot all be represented faithfully by ordinary report slicers. A disposable owner-local verification model with explicit test-only expressions or a supported role-effective local engine connection would require separate Guiding Agent approval and validation; no such model or dependency is supplied. Do not substitute visually similar results or reduce case coverage. If no faithful role-effective route is available, certify unrestricted functional results only and leave native RLS and role-specific measure certification BLOCKED. No Service certification.

## Final integrated owner-native sequence (authoritative)

The final model contains 85 tables and 587 measures. Preserve all earlier security and page checks; the old 84-table count and pre-integration conversion-blocked statements above describe earlier candidates, not the final model. Director must see 1,133 supplementary rows, Dawn 569, Horizon 561, unknown 0. The three fleet-null aggregate rows are director-only; all 1,124 stratum rows must remain ship-scoped. The two registry point metrics and 30 supporting readouts are now verified against the exact accepted artifact, not recomputed statistics. Preserve the original 12,652 readout cases, original raw exports, 44 selector guards, 39-column supplementary raw parity, five supplementary metadata fields, and all independent SQL cases.

Owner only, from the clean, owner-approved integrated checkout (Agent 5.1 model candidate and Agent 5.2 final verification candidate integrated locally by Jeff). Before refresh, run the existing owning-warehouse guard and retain its evidence. Do not rebuild or recompute supplementary conversion. Use the actual accepted external folders, not new example data. In PowerShell:

```powershell
$ErrorActionPreference = 'Stop'
$commit = (git rev-parse HEAD).Trim()
$tree = (git rev-parse 'HEAD^{tree}').Trim()
if (@(git status --porcelain --untracked-files=all).Count -ne 0) { throw 'Checkout must be clean' }
git diff --quiet 43350b0d1ab905ae5bcbcf9a52361175e868aa30 HEAD -- powerbi/OnboardRevenue.SemanticModel powerbi/OnboardRevenue.pbip
if ($LASTEXITCODE -ne 0) { throw 'Unexpected semantic model revision' }
uv sync --locked
if ($LASTEXITCODE -ne 0) { throw 'Dependency sync failed' }
uv run python --version # require 3.12.11
uv run pytest tests/reconciliation tests/analysis/conversion_extension -q
if ($LASTEXITCODE -ne 0) { throw 'Regression failed' }
uv run ruff check analysis/conversion_extension tests/analysis/conversion_extension scripts/phase5_*.py tests/reconciliation
if ($LASTEXITCODE -ne 0) { throw 'Lint failed' }
$original = 'C:\projects\aurelia-phase5-imports\342711e1-8287-45eb-862e-7dad9bd15be9'
$supplementary = '<actual accepted three-file supplementary directory>'
$evidence = 'C:\projects\aurelia-phase5-final-evidence'
New-Item -ItemType Directory -Path $evidence -ErrorAction Stop | Out-Null
uv run python scripts/phase5_validate_conversion.py $supplementary --commit 0317fb800bf191cc55988940c3dc1b1e665c461e --tree 900435f52f310e28437e5039513946eb7f284d24 --manifest-sha256 c7e9c4c6e1f9c51bb068ce1139611fb316af709f018b69a695b92d69b1f66de7
if ($LASTEXITCODE -ne 0) { throw 'Supplementary acceptance check failed' }
# Existing BI role authentication through secure libpq passfile/environment; do not print credentials.
uv run python scripts/phase5_oracle.py "$evidence\oracle"
if ($LASTEXITCODE -ne 0) { throw 'Independent read-only SQL oracle failed' }
uv run python scripts/phase5_prepare_desktop.py $original $supplementary "$evidence\oracle" "$evidence\prepared" --commit $commit --tree $tree
if ($LASTEXITCODE -ne 0) { throw 'Verification preparation failed' }
```

Open the approved integrated `powerbi/OnboardRevenue.pbip` in Desktop, set warehouse and both external import roots to the accepted inputs, refresh, verify completion, save the owner evidence (Desktop version, PBIP path, data source/parameter values excluding secrets, refresh timestamp). Do not modify source or save test visuals into tracked files. Record the exact local Analysis Services instance `localhost:<port>` and model catalog of that opened PBIP using an existing local client or Desktop external tool integration. Close competing report instances if necessary; never guess a port/catalog. Microsoft documents Desktop external tools connecting to its running in-memory model and that Desktop installs AS client libraries. See [external tools](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-external-tools), [client libraries](https://learn.microsoft.com/en-us/analysis-services/client-libraries), [connection properties](https://learn.microsoft.com/en-us/analysis-services/instances/connection-string-properties-analysis-services). Desktop's installed ADOMD assembly may be incompatible with a particular PowerShell runtime. Discover only existing binaries; for example:

```powershell
$roots = @("$env:ProgramFiles\Microsoft Power BI Desktop\bin", "${env:ProgramFiles(x86)}\Microsoft.NET\ADOMD.NET") | Where-Object { Test-Path $_ }
$roots | ForEach-Object { Get-ChildItem -LiteralPath $_ -Recurse -Filter Microsoft.AnalysisServices.AdomdClient.dll -File -ErrorAction SilentlyContinue } | Select-Object FullName
```

Choose an actual compatible existing assembly path (no install or copying arbitrary DLLs). Use Windows PowerShell or PowerShell 7 only if the assembly loads in that runtime. If no compatible library exists, request Guiding Agent approval for the matching official `Microsoft.AnalysisServices.AdomdClient` ADOMD.NET client library; no dependency installation is authorized here. Already-installed DAX Studio's `dscmd csv -c <connection string> -f <query file>` is another documented local execution mechanism ([CSV](https://daxstudio.org/docs/features/command-line/commands/csv-command/), [connection](https://daxstudio.org/docs/features/command-line/connecting/)), but it opens separate sessions and is not a substitute for role-effective raw evidence unless independently demonstrated. No client installation, no hosted service.

Run the optional read-only ADOMD batch executor. It checks approved git identity, verifies the actual opened model's 85 table names, 587 DAX expressions/declared formats and 71 relationships via read-only DMVs in a separate metadata-only unrestricted session, then uses explicit `Roles=Ship Manager;EffectiveUserName=<identity>` connections. Every batch must independently return the requested effective identity, actual dimension and sailing-day fact ship keys, original provenance and five supplementary fields, and every planned case; same role session is retained for raw queries and an identity recheck afterwards. The unrestricted metadata session is never RLS evidence. `EffectiveUserName` or role application may fail with synthetic addresses on a particular Desktop build; this is deliberately fail-closed. First run the small probe in a separate external folder:

```powershell
$server = 'localhost:<actual-port>'
$catalog = '<actual catalog>'
$dll = '<existing compatible Microsoft.AnalysisServices.AdomdClient.dll>'
$pbip = (Resolve-Path 'powerbi\OnboardRevenue.pbip').Path
& .\scripts\phase5_execute_desktop.ps1 -Prepared "$evidence\prepared" -Output "$evidence\probe" -Server $server -Catalog $catalog -AdomdDll $dll -OpenedPbip $pbip -ProbeOnly
# Only if every effective role and provenance probe passes, same open model/session target:
& .\scripts\phase5_execute_desktop.ps1 -Prepared "$evidence\prepared" -Output "$evidence\native" -Server $server -Catalog $catalog -AdomdDll $dll -OpenedPbip $pbip
foreach ($role in @('director','dawn','horizon','unknown')) {
    uv run python scripts/phase5_native_batches.py verify "$evidence\prepared\plans\$role" "$evidence\native\$role\batches" "$evidence\$role-measures.json"
    if ($LASTEXITCODE -ne 0) { throw "Native measure comparison failed: $role" }
}
uv run python scripts/phase5_compare_import.py $original "$evidence\native\director\raw" "$evidence\original-parity.json"
if ($LASTEXITCODE -ne 0) { throw 'Original raw parity failed' }
```

For the supplementary comparator, the native executor organizes raw outputs under each role's `raw` subfolder; copy the two files `a_promotion_incremental_conversion.csv` and `supplementary_metadata.csv` into a new external directory with role-name subfolders (preserve originals and hashes). Then:

```powershell
$rawSupplementary = "$evidence\supplementary-raw"
foreach ($role in @('director','dawn','horizon','unknown')) {
    New-Item -ItemType Directory -Path "$rawSupplementary\$role" -Force | Out-Null
    Copy-Item "$evidence\native\$role\raw\a_promotion_incremental_conversion.csv" "$rawSupplementary\$role"
    Copy-Item "$evidence\native\$role\raw\supplementary_metadata.csv" "$rawSupplementary\$role"
}
uv run python scripts/phase5_compare_supplementary.py $original $supplementary $rawSupplementary "$evidence\supplementary-parity.json"
if ($LASTEXITCODE -ne 0) { throw 'Supplementary raw/metadata parity failed' }
uv run python scripts/phase5_rls_compare.py "$evidence\native\director\raw\rls_table_counts.csv" "$evidence\native\dawn\raw\rls_table_counts.csv" "$evidence\native\horizon\raw\rls_table_counts.csv" "$evidence\native\unknown\raw\rls_table_counts.csv" --dawn-key <verified-dawn-key> --horizon-key <verified-horizon-key> --shared-product-count <independently-verified-count>
if ($LASTEXITCODE -ne 0) { throw 'RLS counts failed' }
```

Resolve actual ship keys and shared-product count read-only from accepted warehouse: `SELECT ship_id,ship_key FROM marts.dim_ship ORDER BY ship_id;` and `SELECT count(*) FROM marts.mart_product_labels l JOIN (SELECT product_key,count(DISTINCT ship_key) n FROM marts.fct_transaction_line GROUP BY 1) u USING(product_key) WHERE l.ship_key IS NULL AND u.n=(SELECT count(*) FROM marts.dim_ship);`. Compare director raw groups against independent SQL as previously required. Preserve all CSVs, receipt, query hashes, report JSONs and UI security checks, including cross-highlights/tooltips/drillthrough. No claim of Service certification. The Python planning/comparison tools are development tested; Windows ADOMD engine execution and synthetic role application have not been demonstrated in the development environment.

**Fallback if client probe fails:** do not run unrestricted exports as any role. Use Desktop View as role / Other user; establish actual identity and denied raw keys in the SAME effective query context before exporting batches. If Query View honors the simulation, manually execute each prepared UNION batch and raw query and use the same comparisons (the generated summary gives the exact workload). If Query View bypasses role simulation, use temporary uncommitted role-simulated visuals for exact contexts and raw groups where feasible, including all 340 table totals, plus ship/fleet groups, all supplementary rows and metadata. Remaining readout contexts cannot be silently waived; escalate a compatible local role-effective execution method to Guiding Agent. The original 424 readout batches remain complete; additional cases are necessary for final alignment. A probe-only or unrestricted result is never final certification.
