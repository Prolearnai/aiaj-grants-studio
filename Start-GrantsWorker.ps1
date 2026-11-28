# Run from a local clone of this repository, with Docker Desktop running.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Run-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed (exit $LASTEXITCODE)." }
}
Run-Docker info --format '{{.ServerVersion}}'
$private = Join-Path $env:LOCALAPPDATA 'AIAJ\GrantsWorker\private'
New-Item -ItemType Directory -Force -Path $private | Out-Null
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls $private /inheritance:r /grant:r "${identity}:(OI)(CI)F" 'SYSTEM:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not protect the private configuration folder.' }
Run-Docker build -t aiaj-grants-worker:local .
Run-Docker run --rm --init --ipc=host aiaj-grants-worker:local python -m unittest -v
Run-Docker run --rm --init --ipc=host aiaj-grants-worker:local python worker.py smoke
$mount = "type=bind,source=$private,target=/private"
if (-not (Test-Path (Join-Path $private 'database.json'))) {
    Run-Docker run --rm -it --init --ipc=host --mount $mount aiaj-grants-worker:local python local_worker.py configure
}
$readOnlyMount = "$mount,readonly"
Run-Docker run --rm --init --ipc=host --mount $readOnlyMount aiaj-grants-worker:local python local_worker.py db-check
$existing = & docker ps -a --filter 'name=^/aiaj-grants-worker$' --format '{{.Names}}'
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect Docker containers.' }
if ($existing -eq 'aiaj-grants-worker') {
    throw 'Existing grants worker found. Inspect its logs before replacing it; no container was removed.'
}
Run-Docker run -d --name aiaj-grants-worker --restart unless-stopped --init --ipc=host --mount $readOnlyMount aiaj-grants-worker:local python local_worker.py monitor
Run-Docker logs --tail 20 aiaj-grants-worker
Write-Host 'Worker launched. Run docker logs --tail 20 aiaj-grants-worker to verify DB_READ_VERIFIED and BROWSER_SMOKE_PASSED. No live applications are sent.'
