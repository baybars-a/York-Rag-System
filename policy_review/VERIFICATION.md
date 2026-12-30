# Local verification · 2026-12-29

Starting branch main, HEAD `8d5f5b0001b70ed0c537480f89f7d58592153b22`, including the existing uncommitted changes. All new implementation and redacted results are under `policy_review/`. Private development evidence stays in the Git-ignored and Docker-excluded `runs/applicability/` folder. No changes to application behavior, retrieval settings, existing tests or CI. No pushes, releases, hosted jobs, reviewer contact or external model calls.

## Run safely

For a model-free demonstration run `python -S -B -m policy_review demo`. For a full local replay start a fresh PowerShell session at the UniQnA root without inherited application overrides. The Windows export recipe is in [export.ps1](export.ps1). Use its commands in the current shell if local script execution is restricted. It archives HEAD and overlays only relevant current files. It sets offline flags and verifies an empty environment before any setup. Only the generated copy should have a review-export marker. Use the host Python environment with the repository dependencies, cached model revisions, installed local Ollama model and cached npm lockfile dependencies. Use a new export per execution. Reserve loopback ports 19753, 19754, 19757–19759, 19763 and 19764.

```powershell
. .\policy_review\export.ps1
if ($PWD.Path -ne $s -or (Test-Path .git) -or (Test-Path .env) -or (Test-Path web/.env) -or [IO.File]::ReadAllText("$s/.review-export") -ne $s) {
    throw "Expected the fresh private export"
}
python -B -m scripts.setup_local
if ($LASTEXITCODE) { throw "Setup failed" }
python -B -m scripts.ingest
if ($LASTEXITCODE) { throw "Ingestion failed" }
python -B -m scripts.build_handwritten_eval
if ($LASTEXITCODE) { throw "Label compilation failed" }
python -B -m policy_review.replay
if ($LASTEXITCODE) { throw "Incomplete replay" }
$folders = @(Get-ChildItem -Directory -LiteralPath runs/applicability)
if ($folders.Count -ne 1) { throw "Select a single, new, complete replay" }
$run = $folders[0].FullName
python -B -m policy_review.analysis $run
python -B -m policy_review.pools $run
python -S -B -m policy_review --run $run aggregate
```

The run-directory guard checks the current path, marker, project root, storage and absence of Git before the model process starts. The script verifies matching index and corpus revisions, every stored source window, both historical joins and all displayed spans. A fresh run has its own identifier. Keep the entire private run together if retaining it. Do not copy the temporary environment, database for browser tests, cache, raw logs or dependencies back into the project. The retained private run excludes the browser harness files and temporary credentials.

## Executed checks

```powershell
if ($PWD.Path -ne $s -or (Test-Path .git) -or [IO.File]::ReadAllText("$s/.review-export") -ne $s) { throw "Wrong project" }
python -S -B -m unittest policy_review.test_review
python -B -m ruff check policy_review
python -B -m ruff check src api scripts tests app
python -B -m mypy src api
$env:TESTING="1"
python -B -m pytest tests -q --strict-markers --timeout=300 -m "not e2e"
python -B -m pytest tests -q --strict-markers --timeout=900 -m e2e
Remove-Item Env:TESTING
Push-Location web
npm.cmd ci --offline --no-audit --fund=false
npm.cmd run db:init
.\node_modules\.bin\tsc.cmd --noEmit
.\node_modules\.bin\eslint.cmd .
npm.cmd test
npm.cmd run build
node itest/smoke.mjs
Copy-Item -LiteralPath ../policy_review/form_smoke.mjs -Destination review-smoke.mjs
node review-smoke.mjs
Pop-Location
python -B -m policy_review.boundaries $run
```

| Test | Local result |
|---|---|
| New standard-library tests | 20 passed. Includes duplicate joins, partial ranks, changed snapshot, role exposure, forged or stale packets, revisions, positive and negative controls, clause pointers and split overlap. |
| Fictional walkthrough | 7 cases, no model or real sign-off. |
| Chromium, local review page | All four stages passed offline at 390 px including JSON download, accents, emoji and CRLF selection. |
| Existing Python | 144 passed excluding e2e, 13 passed separately as e2e. No skips. Ruff passed for both scopes. mypy passed for 37 source files. |
| Web | 37 passed across 7 files. TypeScript, ESLint, migrations, production build and existing controlled smoke passed. |
| Replay | All 121 requests yielded one terminal result. The synchronous production function with the captured model return agreed with the real stream for all 121 baseline decisions. This controls generation variability. |
| Browser parity | 27 turns and 48 source cards checked live and after sign-in history reload. Includes all 17 manual answers, the four additional extracts, both changed pairs, hw21 and oos07. Other unchanged non-answers were covered at the sync/stream boundary. |
| Review readiness | The owner inventory matched all 216 file versions and 374 extracted text units. No human attestations, external reviewers or holdout scores. |

The standalone production build ran on loopback. For parity, the disposable API reconstructed the pinned chunks, supplied the same raw token selection and called the real validator. For changed cases the second submission applied the offline branch using the same input. The normal signed-in web route persisted the result to a new SQLite file. Expanded card text, anchor, source, page if applicable, original link when present, snapshot, range, answer and badge were checked after reload. Web validation trims outer answer whitespace in five manual answers and one probe. The passage texts remain unchanged. The candidate has no separate production endpoint. This checks transport and preservation of a fixed draw, not multiple independent generations.

### Reproduction limits and failures

- The first replay launch failed on a path conversion in the new guard before contacting the model. The corrected run completed under a new private run identity.
- The browser's network inspector lost a streamed response body on the first attempt. The successful check cloned the same in-page fetch stream without replacing its production consumer. The form smoke initially timed out resolving an exact select label. The page now gives the selectors explicit accessible names. Both reruns passed.
- The snapshot had 216 documents and 2,864 chunks per store. The existing development thresholds, query processing and retrieval defaults were used throughout. Current Python 3.13.7, Ruff 0.15.5, mypy 2.3.0, pytest 9.0.2, FastAPI 0.124.4, httpx 0.28.1, openai client 2.38.0, pypdf 6.7.3, Node 24.9.0, npm 11.6.0. The [capture manifest](results/manifest.json) includes torch, retrieval packages, pinned revisions and local llama3.2:3b digest. Its replay-code digest identifies the capture-time Python files. Subsequent tool, UI, test and reporting edits change that component on a new run. No candidate retuning.
- Chromium and local SQLite were exercised. No other browser, remote CI, cold model image, deployment, load test, production data, retention purge or direct model-compute cancellation test was run for this evaluation. No assessment of current university rules beyond stored materials.
- [Preservation hashes](results/preservation.json) matched before and after. Each digest is SHA-256 of the Python JSON serialization of sorted relative POSIX path and SHA-256 pairs, sorted by native Path. Excludes .git, .venv, node_modules, __pycache__, .mypy_cache, .pytest_cache and .ruff_cache. The sibling check covers its result files. Its working tree was also clean. Both original remediation runs, queue, audit, corpus and labels were preserved. The new run does not alter the original benchmark.
