# UniQnA · York University Policy Assistant

An unofficial local research project for finding York policy passages. Search combines BM25 and dense retrieval. A local model selects passages, asks for clarification or declines. **Verify decisions with the responsible university office.** The stored policies can be outdated. An exact extract can still be irrelevant, incomplete or inapplicable.

## Local demo

Use a fresh checkout, Python 3.12 or 3.13, Node 22 or 24 with npm, and Ollama. The first installation needs public package and model downloads. Run each block from the repository root unless indicated. A GPU is optional.

```powershell
python -m venv .venv
$env:Path = "$PWD\.venv\Scripts;" + $env:Path
python -m pip install -r requirements.txt
python -m scripts.setup_local
ollama pull llama3.2:3b
python -m scripts.require_model
python -m scripts.ingest
python -m api.main
```

On POSIX shells activate with `source .venv/bin/activate`. Start Ollama first if its desktop service is off. Setup creates two private env files using matching random secrets. It refuses to replace existing files. For an existing checkout merge missing keys from both examples, keep API_SHARED_SECRET identical and set AUTH_URL to the exact browser origin. Rebuild legacy indexes with `python -m scripts.ingest`.

In a second terminal start the web app. If PowerShell blocks npm.ps1, use `npm.cmd` for each npm command.

```sh
cd web
npm ci
npm run db:init
npm run build
npm start -- -H 127.0.0.1
```

Open [the local assistant](http://localhost:3000). Ask about bringing a pet to campus and open a source. Then try an ambiguous appeal, a follow-up referring to “that”, and an unrelated question. Use synthetic questions. Guests have no saved history. Signed-in turns persist locally until deleted. See the [web guide](web/README.md) for storage, retention and origin requirements.

## Docker Desktop or Compose v2

From a fresh checkout run `python -m scripts.setup_local` once. Choose a new Compose project name for a new database and index. Build before starting so the initializer can reuse the API image.

```sh
docker compose -p uniqna-demo build api web
docker compose -p uniqna-demo up -d --no-build
docker compose -p uniqna-demo logs -f init
```

The default model service uses its own volume. It may download several GB in addition to build layers. The initializer checks or pulls the local model and builds or validates the common index. The web container deploys SQLite migrations before Next starts. Only the web port is published on loopback. Use `docker compose -p uniqna-demo down` to stop while preserving volumes. Local verification used an already populated host model on Docker Desktop. Cold model-volume download remains unverified.

## What an answer means

The default uses 20 candidates from each store, reciprocal rank fusion, a cross-encoder and a 0.3 retrieval gate. Adaptive ranking is experimental and off. An accepted query still requires a valid model selection. The app displays snapshot text, source title, file, anchor ID, character interval and PDF page when available. Official links require matching stored source metadata. There is no live currency check. A source count measures neither probability nor completeness.

A clarification asks for a standalone question with the procedure, stage and term. No earlier turns are sent to the model. A refusal has no evidence cards. Interrupted or unavailable turns show an error. In-progress model output stays private until validation, so cold starts can be slow.

## Reproducing the evidence

- [Evaluation methodology](docs/EVALUATION.md) describes how to compile compatible labels and separate gate decisions from answer quality.
- [Current design](docs/DESIGN.md) and [decisions](DECISIONS.md) cover the architecture, refresh and rollback.
- [Contribution checks](CONTRIBUTING.md) include database, production-browser and model tests.
- [Engineering comparison](remediation/BEFORE_AFTER.md) and [release assessment](remediation/RELEASE_READINESS.md) record the local verification limits.

Historical results in `data/eval/`, the original audit and older demo images predate the current index and UI. Keep them for comparison. New runs go to `runs/v2/`. No independently reviewed accuracy estimate is available.

## License

The [MIT license](LICENSE) covers project code. The university retains rights in the documents under `data/documents/`.
