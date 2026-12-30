# Run from the project root. This creates a new export and switches the caller to it.
$ErrorActionPreference = "Stop"
$root = $PWD.Path
if (!(Test-Path -LiteralPath .git) -or !(Test-Path -LiteralPath remediation/paired.json)) {
    throw "Run from the UniQnA root"
}
$a = Join-Path $env:TEMP ("uq-review-" + [guid]::NewGuid().ToString("N"))
$s = Join-Path $a "src"
New-Item -ItemType Directory -Path $s | Out-Null
git archive --format=tar -o "$a/b.tar" HEAD
if ($LASTEXITCODE) { throw "Failed to archive HEAD" }
tar.exe -xf "$a/b.tar" -C $s
if ($LASTEXITCODE) { throw "Failed to extract" }
$list = git ls-files -co --exclude-standard -- src api app scripts tests web .github .dockerignore Dockerfile docker-compose.yml docker-entrypoint.sh README.md CONTRIBUTING.md DECISIONS.md docs/DESIGN.md docs/EVALUATION.md .env.example requirements.txt pyproject.toml .gitattributes remediation policy_review
if ($LASTEXITCODE) { throw "Failed to list current changes" }
foreach ($n in $list) {
    if (Test-Path -LiteralPath $n -PathType Leaf) {
        $dest = Join-Path $s $n
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest))
        [IO.File]::Copy((Join-Path $root $n), $dest, $true)
    }
}
Set-Location -LiteralPath $s -ErrorAction Stop
if ($PWD.Path -ne $s -or (Test-Path .git) -or (Test-Path .env) -or (Test-Path web/.env) -or (Test-Path data/index)) {
    throw "Expected a fresh disposable export"
}
[IO.File]::WriteAllText((Join-Path $s ".review-export"),$s)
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
$env:INDEX_ROOT = "./data/index"
$env:DOCS_PATH = "./data/documents"
Write-Output $s
