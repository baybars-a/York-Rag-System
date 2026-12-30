# Contributing

Use the [local quickstart](README.md). Develop on a separate branch with a private database and index. Avoid personal questions, tokens, generated reports or real database files in changes. Keep the original policy inputs and historical evidence intact. Check web/AGENTS.md and the installed Next guides before changing web behavior.

## Local CI commands

Use Python 3.12 for parity with CI. Model tests download pinned public weights on first use. For an offline run, populate the Hugging Face cache first and set HF_HUB_OFFLINE=1. Run in the repository root with an activated virtual environment.

```sh
python -m pip install -r requirements.txt
python -m pip install ruff==0.15.5 mypy==2.3.0
python -m ruff check src api scripts tests app
python -m mypy src api
python -m pytest tests -q --strict-markers --timeout=300 -m "not e2e"
python -m pytest tests -q --strict-markers --timeout=900 -m e2e
```

CI sets TESTING=1 for test processes only. Never set it for the running app. Local test configuration supplies it to pytest.

```sh
cd web
npm ci
npx prisma generate
npx tsc --noEmit
npx eslint .
npm test
npm run build
npx playwright install chromium
node itest/smoke.mjs
```

Use `npm.cmd` and `npx.cmd` if PowerShell blocks script shims. On Linux CI installs Chromium with --with-deps. The smoke runs migrations twice, tests a real signed-in production build with a controlled upstream and simulates stream and SQLite failures. Full model and container checks are separate. Report local and remote status separately.

## Evidence for changes

Add a regression that fails before the fix, including at least one negative or counterexample. Record command, versions, scope and residual uncertainty. [Recompile labels](docs/EVALUATION.md) when corpus or indexing changes. Never overwrite historical measurements or tune against a held-out evaluation. Record the selected snapshot, model revisions, candidate depth, fold groups and timings. Keep disclosure of source limitations visible.
