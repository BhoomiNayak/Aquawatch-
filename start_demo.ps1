# Start PostGIS and serve the dashboard and API in this terminal.
param([string]$Python = "python", [switch]$OpenDashboard)
$ErrorActionPreference = "Stop"
$openDashboardJob = $null
Push-Location $PSScriptRoot
try {
    if ($OpenDashboard) {
        try {
            $runningDemo = Invoke-RestMethod 'http://localhost:8002/api/v1/health' -TimeoutSec 3
        } catch {
            $runningDemo = $null
        }
        if ($runningDemo.app -eq 'AquaWatch' -and $runningDemo.status -eq 'healthy') {
            Start-Process 'http://localhost:8002/dashboard/report.html'
            return
        }
        docker desktop start --timeout 90
        if ($LASTEXITCODE -ne 0) { throw "Docker Desktop could not start." }
    }
    docker compose up -d --wait
    if ($LASTEXITCODE -ne 0) { throw "PostGIS could not start." }
    Set-Location backend
    $env:EXPERIMENTAL_TRIAGE = "true"
    $env:DEBUG = "false"
    $env:ALERTS_DRY_RUN = "true"
    $env:AQUAWATCH_DEMO_WARMUP = "true"
    & $Python -X utf8 seed.py
    if ($LASTEXITCODE -ne 0) { throw "Demo lake initialization failed." }
    & $Python -X utf8 seed_authorities.py
    if ($LASTEXITCODE -ne 0) { throw "Demo authority initialization failed." }
    Write-Host "Dashboard  http://localhost:8002/dashboard/"
    Write-Host "API docs   http://localhost:8002/docs"
    Write-Host "Press Ctrl+C to stop the API and dashboard."
    if ($OpenDashboard) {
        $openDashboardJob = Start-Job -ScriptBlock {
            $deadline = (Get-Date).AddMinutes(3)
            while ((Get-Date) -lt $deadline) {
                try {
                    $health = Invoke-RestMethod 'http://localhost:8002/api/v1/health' -TimeoutSec 3
                    if ($health.status -eq 'healthy') {
                        Start-Process 'http://localhost:8002/dashboard/report.html'
                        return
                    }
                } catch { }
                Start-Sleep -Seconds 2
            }
        }
    }
    & $Python -m uvicorn app.main:app --host 0.0.0.0 --port 8002
    if ($LASTEXITCODE -ne 0) { throw "API server exited with code $LASTEXITCODE." }
} finally {
    if ($openDashboardJob) { Remove-Job -Job $openDashboardJob -Force }
    Pop-Location
}
