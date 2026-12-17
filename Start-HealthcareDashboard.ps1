$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $projectRoot 'backend'
$frontendDir = Join-Path $projectRoot 'frontend'
$expectedVersion = '2.1.2'

function Show-LaunchError([string] $message) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($message, 'Healthcare Dashboard', 'OK', 'Error') | Out-Null
}

function Test-LocalPortInUse([int] $Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $connect = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $connect.AsyncWaitHandle.WaitOne(250)) { return $false }
        $client.EndConnect($connect)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

# Reuse only this project's current version. If an older server is still running,
# start the updated app on the next free local port rather than silently showing stale code.
$ready = $false
$selectedPort = $null
for ($port = 8000; $port -le 8009; $port++) {
    $candidateUrl = "http://127.0.0.1:$port"
    try {
        $health = Invoke-RestMethod -Uri "$candidateUrl/api" -TimeoutSec 1
        if ($health.workspace_version -eq $expectedVersion) {
            $selectedPort = $port
            $ready = $true
            break
        }
        continue
    } catch {
        if (Test-LocalPortInUse -Port $port) { continue }
        $selectedPort = $port
        break
    }
}

if ($null -eq $selectedPort) {
    Show-LaunchError 'Ports 8000 through 8009 are already in use. Close an old local server and click the dashboard shortcut again.'
    exit 1
}
$serverUrl = "http://127.0.0.1:$selectedPort"

if (-not $ready) {
    $python = Get-Command python -ErrorAction SilentlyContinue
    $pythonArgs = @()
    if (-not $python) {
        $python = Get-Command py -ErrorAction SilentlyContinue
        if ($python) { $pythonArgs += '-3' }
    }
    if (-not $python) {
        Show-LaunchError 'Python was not found. Install Python 3 and the project backend requirements, then click this icon again.'
        exit 1
    }

    & $python.Source @pythonArgs -c 'import fastapi, uvicorn, argon2, cryptography' 2>$null
    if ($LASTEXITCODE -ne 0) {
        $requirements = Join-Path $backendDir 'requirements.txt'
        Show-LaunchError "The backend packages are missing. Install the requirements once with:`n`npython -m pip install -r `"$requirements`""
        exit 1
    }

    $frontendIndex = Join-Path $frontendDir 'dist\index.html'
    $frontendNeedsBuild = -not (Test-Path -LiteralPath $frontendIndex)
    if (-not $frontendNeedsBuild) {
        $builtAt = (Get-Item -LiteralPath $frontendIndex).LastWriteTimeUtc
        $newestSource = Get-ChildItem -LiteralPath (Join-Path $frontendDir 'src') -Recurse -File |
            Sort-Object LastWriteTimeUtc -Descending |
            Select-Object -First 1
        $frontendNeedsBuild = $newestSource -and $newestSource.LastWriteTimeUtc -gt $builtAt
    }

    if ($frontendNeedsBuild) {
        $npm = Get-Command npm -ErrorAction SilentlyContinue
        if (-not $npm) {
            Show-LaunchError 'The frontend build is missing and Node.js/npm was not found. Install Node.js, then run npm install and npm run build once in the frontend folder.'
            exit 1
        }
        Push-Location $frontendDir
        try { & $npm.Source run build } finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) {
            Show-LaunchError 'The frontend could not be built. Check the frontend dependencies and try again.'
            exit 1
        }
    }

    $runScript = Join-Path $backendDir 'run.py'
    $pythonArgs += ('"{0}"' -f $runScript)
    $env:PORT = "$selectedPort"
    try {
        Start-Process -FilePath $python.Source -ArgumentList $pythonArgs -WorkingDirectory $backendDir -WindowStyle Hidden
    } catch {
        Show-LaunchError "Could not start the local backend:`n$($_.Exception.Message)"
        exit 1
    }

    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        Start-Sleep -Milliseconds 500
        try {
            $health = Invoke-RestMethod -Uri "$serverUrl/api" -TimeoutSec 2
            if ($health.workspace_version -eq $expectedVersion) { $ready = $true; break }
        } catch {
            $ready = $false
        }
    }
}

if (-not $ready) {
    Show-LaunchError "The updated local server did not become ready at $serverUrl. Check the backend requirements and try again."
    exit 1
}

try {
    Start-Process -FilePath $serverUrl -ErrorAction Stop
} catch {
    Show-LaunchError "The dashboard server is running. Your Windows environment blocked opening the browser automatically; open $serverUrl in your browser."
}
