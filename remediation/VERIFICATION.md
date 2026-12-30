# Verification record · 2026-12-28

Local working tree on main at 8d5f5b0001b70ed0c537480f89f7d58592153b22 plus the remediation changes. No checkout reset, hosted CI, push, publication or deployment. The [tracker](STATUS.md) maps failures to changes and remaining uncertainty. [Before and after](BEFORE_AFTER.md) records all 16 journey verdicts and the AI measurements.

| Final local check | Passed | Failed | Blocked or outside scope |
|---|---:|---:|---|
| Python excluding e2e | 144 | 0 | 13 deselected by marker |
| Python e2e | 13 | 0 | 144 deselected by marker |
| Web tests across seven files | 37 | 0 | None |
| Live harness modes | 5 | 0 | Includes controlled model output and fault injection |
| Critical journeys | 16 | 0 | Scope varies by journey. Historical result was 6 passes, 8 failures and 2 blocked |
| Stale evaluation rejection | 5 | 0 | Expected nonzero exits |
| Page mutation detection | 1 | 0 | Expected one assertion failure |
| Linux stack with host model | 1 | 0 | Stock cold model-volume path blocked by disk capacity |

No totals across overlapping checks. The local suites passed with one Starlette TestClient/AnyIO deprecation warning in each pytest run. CI on hosted Linux, independent policy evaluation and a full cold stock Compose run remain unverified.

## Identity and isolation

- Windows, PowerShell, Python 3.13.7, pytest 9.0.2, Ruff 0.15.5, mypy 2.3.0. Clean installation used torch 2.6.0+cpu. Host retrieval diagnostics used torch 2.6.0+cu124 on an NVIDIA GeForce RTX 4060 Laptop GPU.
- chromadb 1.5.9, bm25s 0.3.10, FastAPI 0.124.4, openai client 2.38.0 with local model service, sentence-transformers 5.5.1, transformers 5.9.0, pypdf 6.7.3 and numpy 2.4.0.
- Cached sentence-transformers/all-MiniLM-L6-v2 and tokenizer at 1110a243fdf4706b3f48f1d95db1a4f5529b4d41, cross-encoder/ms-marco-MiniLM-L-6-v2 at 233902d25c440f23af6f7d6e94d2946bac0bee0a. Existing local Ollama llama3.2:3b. Generation and approximate search can vary.
- Node 24.9.0, npm 11.6.0, Next 16.2.12, React 19.2.4, Prisma 7.9.1, Playwright 1.62.1 and Chromium. Docker Desktop with Compose v5.1.3, Linux Python 3.12 and Node 22 bookworm images. CI targets Python 3.12 and Node 22.
- Snapshot **3121e93b42488f5459b12afd917d22d9488bc8c8d387b744362b2471f5522eab** across both Windows exports and Linux. 216 files, 374 extracted page/text units and 2,864 chunks per store. Host generation 6dc800497b334a32b4fc8698dd180b42, clean 0b184ab7c0fe4fad822482d99b521cc9, Linux f77530df6b3c4fbd9b7627de9739d5d8. Generation IDs are installation-specific. Each repeat reused its own active generation.
- Source and label artifacts stayed in place. Sibling reconciliation used `python -B remediation/historical.py` from the original root. See [all 19 mixed cases](ABSTENTION.md). No saved answer was sent to a hosted service.

## Recreate the isolated environment

Use a new terminal with no inherited application settings, credentials or external service URLs. The following PowerShell recipe gives the original root the name `$root` and copies this working tree's changes onto a fresh Git archive. Use a separate new directory for each baseline, installation and integration run. Omit the overlay for the original baseline. No private environment files, indexes, test databases or installed modules are needed from the working tree.

```powershell
$root = $PWD.Path
$a = Join-Path $env:TEMP ("uq-test-" + [guid]::NewGuid().ToString("N"))
$s = Join-Path $a "src"
New-Item -ItemType Directory -Path $s
git archive --format=tar -o "$a/b.tar" HEAD
tar.exe -xf "$a/b.tar" -C $s
$list = git ls-files -co --exclude-standard -- src api app scripts tests web .github .dockerignore Dockerfile docker-compose.yml docker-entrypoint.sh README.md CONTRIBUTING.md DECISIONS.md docs/DESIGN.md docs/EVALUATION.md .env.example requirements.txt pyproject.toml .gitattributes remediation
foreach ($n in $list) {
    if (Test-Path -LiteralPath $n -PathType Leaf) {
        $dest = Join-Path $s $n
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest))
        [IO.File]::Copy((Join-Path $root $n), $dest, $true)
    }
}
Set-Location -LiteralPath $s -ErrorAction Stop
if ($PWD.Path -ne $s -or (Test-Path .git) -or (Test-Path .env) -or (Test-Path web/.env)) {
    throw "Expected a fresh disposable export"
}
$env:PYTHONPATH = $s
$env:TMP = $a
$env:TEMP = $a
$env:PYTHONUTF8 = "1"
$env:HF_HUB_OFFLINE = "1"
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:NEXT_TELEMETRY_DISABLED = "1"
$env:ANONYMIZED_TELEMETRY = "False"
$env:TOKENIZERS_PARALLELISM = "false"
$env:OMP_NUM_THREADS = "4"
$env:MKL_NUM_THREADS = "4"
$env:DO_NOT_TRACK = "1"
$env:OLLAMA_HOST = "http://127.0.0.1:19754"
```

Offline mode assumes the stated revisions are already cached. See the [quickstart](../README.md) for first use. Reserve ports 19753–19760 and 19763–19764 locally. Keep 19754 unused to simulate the missing model. These commands use npm.cmd on Windows where PowerShell blocks npm.ps1. The bash command refers to Git Bash, which may require its full path. Use a new export even for a repeat.

## Failure evidence

The [original audit](../audit/FINDINGS.md) supplies the individual baseline checks. Reproductions used an unmodified disposable export with the original requirements and test settings. The following are selected red checks, not a claim that every historical environment was reconstructed.

```powershell
$env:TESTING = "1"
python -m scripts.ingest
python "$root/audit/fixtures.py"
python "$root/audit/labels.py"
python "$root/audit/populations.py"
python "$root/audit/mutations.py" metadata
python -m ruff check src api scripts tests app
```

- The fixture diverged at the update and removal, ending at 1/3. The labels check found 0/508 current hits and 508/508 with the previous Windows convention. Original ablation accepted incompatible IDs with zero scores. With labels mapped to the original corpus, adaptive mode opened on 40/40 negatives, while the default rejected 28/40. The generated document count varied by one from saved results.
- The original page-999 change survived all 27 tests. Ruff reported two E501 errors. Running the new outcome checks against pre-repair behavior initially yielded 11 failures. The original built browser reproduced the session 500, incorrect badge, stalled completion and 780 px content width on mobile.
- During implementation the Linux web build lacked prerequisites for better-sqlite3. The image now provides a native toolchain during build. The browser also exposed a stale guest view after successful sign-in. Session and owner state now remount at identity changes. Two early harness failures involved a framework alert and an incorrect refusal expectation. Checks now scope feedback to the application and require the exact canonical refusal.

## Clean installation, regressions and mutation

Run in the updated export. Lint and mypy were checked on the host. The clean export also exercised installation, ingestion, Python tests and the web steps below.

```powershell
python -m scripts.setup_local
python -m venv .venv
$env:Path = "$s\.venv\Scripts;" + $env:Path
python -m pip install --disable-pip-version-check --retries 1 -r requirements.txt ruff==0.15.5 mypy==2.3.0
python -m pip check
python -m scripts.ingest
python -m scripts.ingest
python -m scripts.build_handwritten_eval
python -m ruff check src api scripts tests app
python -m mypy src api
$env:TESTING = "1"
python -m pytest tests -q --strict-markers --timeout=300 -m "not e2e"
python -m pytest tests -q --strict-markers --timeout=900 -m e2e
python "$root/audit/mutations.py" metadata
```

No broken dependencies. Both ingestions reported the same active generation. Ruff passed, mypy passed on 37 files. The final clean runs took 16.83 s and 14.59 s. The in-memory mutation command must exit 1. It produced exactly one failure in test_displayed_source_matches_page_and_id and 27 passes. Snapshot tests check counts **and** content across no-op, update, deletion, rename, failure, pinned readers and rollback. Policy regressions use stored documents.

```powershell
Push-Location web
npm.cmd ci --no-audit --fund=false --fetch-retries=1
npm.cmd run db:init
node scripts/database.mjs
$env:RETENTION_DAYS = "30"
npm.cmd run retention:preview
.\node_modules\.bin\tsc.cmd --noEmit
.\node_modules\.bin\eslint.cmd .
npm.cmd test
npm.cmd run build
node itest/smoke.mjs
Copy-Item -LiteralPath "$root/remediation/browser.mjs" -Destination verify.mjs
Pop-Location
python -B "$root/remediation/live.py" live restart fixtures missing-model missing-index
```

Prisma generation and both migrations succeeded. Second startup had no pending migrations. The retention preview found zero eligible rows in the fresh database. No purge ran. TypeScript, lint, stock tests, production build and smoke passed. Chromium was already installed. On a fresh workstation run `npx playwright install chromium` from web before the smoke.

The built smoke uses a controlled upstream and a private SQLite file. It exercises duplicate termination, early EOF, reset, Stop before and after tokens, rollback on a failed write, history races and session expiry. Both upstream HTTP streams closed. Compute termination inside Ollama is unverified.

The five-mode harness starts production Next and FastAPI with TESTING removed, new secrets and a random SQLite database. Live and restart use the local model. Credentials, a saved turn, reload, induced failed deletion and confirmed retry passed. Live guest and signed-in dog turns took about 5.0 and 1.9 s. Restarted API readiness took 10.91 s. Fixture mode uses [eight shared cases](../tests/outcomes.json) with controlled generation through real API, web and storage plus empty retrieval. Missing-model search returned 200 and chat returned 200 with a terminal error after headers. Missing-index health, search and chat returned 503. See [journeys](BEFORE_AFTER.md) for the boundaries of each pass.

## Evaluation commands and expected exits

In the disposable updated export with the snapshot ready, run the shell script with Git Bash. Use the same interpreter and cached weights throughout a comparison. These commands used the host environment for timing and local model checks.

```powershell
bash scripts/build_combined_eval.sh
python -m scripts.build_handwritten_eval
foreach ($entry in "ablation","error_analysis","calibrate_gate","decide_components","latency_benchmark") {
    python -m "scripts.$entry" --eval data/eval/qa_handwritten.json --out-dir runs/rejected
    if ($LASTEXITCODE -ne 1) { throw "Unexpected rejection result for $entry" }
}
python -m scripts.ablation
python -m scripts.error_analysis
python -m scripts.latency_benchmark
python -m scripts.decide_components
python -m scripts.calibrate_gate
python -m scripts.calibrate_gate
python -m scripts.calibrate_gate --eval runs/v2/combined.json --out-dir runs/v2/combined
python -m scripts.plot_benchmarks
python -m scripts.eval_set_stats
python -B "$root/remediation/measure.py"
$env:DIAGNOSTIC_DIR = "replay"
python -B "$root/remediation/diagnostic.py"
$env:DIAGNOSTIC_DIR = "final"
python -B "$root/remediation/diagnostic.py" --manual
python -B "$root/remediation/evidence.py"
```

- All five historical inputs failed on incompatible gold labels for hw01 before issuing scores. The compatible commands exited 0. Calibration reused all 76 rows on repeat and wrote a distinct six-fold mixed report for 244 rows, including 204 positives. Four disputed generated rows are in the [review queue](review.csv). Same-k changes to labels invalidate reuse. Missing timings leave the cost decision undecided.
- [Paired results](paired.json) retain the fingerprint at measurement time. [Ranks](ranking.csv) use identical questions and stores within each depth. Timing and ranking were collected before the last reporting edits. A new generation, package or code change should miss the old cache. Do not transfer timings between configurations.
- The diagnostic harness uses FastAPI TestClient with test authentication, real retrieval and a new loopback Ollama child. It checks one completed event per request. The separate built-browser tests cover actual HTTP, credentials and storage. The final manual run processed 76 rows and the diagnostic run processed 18 controls. Every returned span was checked against extracted source text. Exact source matching alone gives no policy-quality score.
- Only summaries from `runs/v2/evidence` are retained here. The early development status columns in [manual.csv](manual.csv) come from two earlier code states. Fresh runs omit these columns unless the original isolated audit-run and replay manual JSONL files are also present. Running today's code twice will not reproduce historical iterations. See [measurement limits](BEFORE_AFTER.md) before comparing results.

## Linux verification and blocked checks

Use a fresh export with `python -m scripts.setup_local` and an unused project name. The run used uqfix8d5t19760. The generated suffix below prevents reuse. Confirm loopback ports are free and use only the dedicated test project.

```powershell
$env:COMPOSE_PROJECT_NAME = "uqfix" + [guid]::NewGuid().ToString("N")
$project = $env:COMPOSE_PROJECT_NAME
$env:AUTH_URL = "http://127.0.0.1:19760"
$env:WEB_PORT = "19760"
docker compose -p $project build api web
docker compose -p $project run --no-deps -T --rm --entrypoint sh web -c 'set -e; node scripts/database.mjs; node scripts/database.mjs; RETENTION_DAYS=30 node scripts/retention.mjs'
python -B "$root/remediation/containers.py"
docker compose -p $project config -q
docker compose -p $project down --volumes
```

The Linux migration run applied two migrations once, then none. The preview changed no data. [The override](host-model.yml) replaces the model service dependency and cold download with a dedicated host process reached via Docker Desktop. The initializer verified that model and populated the new shared volume. Guest session and refusal passed before and after a second initialization and API/web restart. Both used the same active manifest.

The system drive fell to about 265 MB free during image work. A separate stock Ollama volume download was infeasible at that point. The project was stopped and disposable images, volumes and identified build records were removed. No global prune was used. The final change to build the shared engine tag only from the API service passed `docker compose -p uqverify8d5 config -q`. The resulting stock stack and final application edits were not rebuilt as fresh Linux images. Final application tests ran on Windows. Repeat the unmodified [Compose quickstart](../README.md) on a machine with sufficient disk before approving this path.

## Overall result

Tests exercise the implementation and the local failure modes. They leave external release decisions to the [release assessment](RELEASE_READINESS.md). No live policy review, human holdout, real retention purge, identity-provider rollout or deployment verification was attempted.

## Additional repeatability check

After the primary test pass, the replay tools gained explicit checks that remain active with Python optimization, bounded subprocess cleanup, executable and mode validation, loopback HTTP clients without inherited proxy settings or redirects, and duplicate case validation. The original CI command and the extended `python -m ruff check src api scripts tests app remediation` both passed. `python -m ruff format --check remediation` passed on eight scripts. Local helper checks rejected a non-local URL, an unknown executable and a refusal with stale evidence. Compose config including the test override rendered successfully. The revised Linux launcher was checked with controlled responses. The earlier Linux run remains the container integration evidence.

One attempt to prepare the additional repeat omitted the directory switch. Setup refused to overwrite the existing environment. I interrupted ingestion before it produced output. No new data/index directory appeared in the working tree, the existing environment and legacy index timestamps were unchanged, and Git reported no changes under data. The repeat used an explicit working-directory guard, also included in the recipe above.

The second export produced generation 3e475a395e864be6b4d1dfc62825b76d. The host repeated the historical script, both candidate depths, all 76 manual items and the 18 diagnostic cases. The repeat's evidence validator passed. See [the comparison](BEFORE_AFTER.md) and [repeat results](repeat/manual.csv). All 76 manual statuses agreed, with different selected file sets in three cases.

After a pause, a browser retry against that temporary export failed before launch at Prisma migration. The temporary tree was missing 90 repository files, including the tracked web/prisma.config.ts, and the source corpus directory. A new archive with the same overlay restored the missing inputs. Setup, ingestion, locked npm installation, database initialization and production build succeeded again. Generation d479cdf97da945da80abf09ccca01ef3 retained the same snapshot hash and counts. The tokenizer issued a long-input warning while finding offsets in a full source. Embedding uses the resulting bounded windows. The regression suite checks the final budget including special tokens.

The hardened browser replay on the restored export exited 0 in all five modes. The guest and authenticated dog turns took 8.648 s and 1.396 s. History survived the induced delete failure and cleared on retry. Restart readiness took 26.89 s. All eight controlled outcomes reloaded, including the one answer with its passage. Empty retrieval refused. Missing model left search at 200 and produced a terminal chat error. Missing index returned 503 for health, search and chat. The production browser exited the pending state in both cases.
