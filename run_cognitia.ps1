$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$port = 8501

Write-Host "Project root: $projectRoot"
Write-Host "Stopping existing Cognitia Streamlit instances..."

$existing = Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -and
    $_.CommandLine -like "*-m streamlit run*" -and
    (
        $_.CommandLine -like "*cognitia.py*" -or
        $_.CommandLine -like "*frontend/app.py*" -or
        $_.CommandLine -like "*frontend\\app.py*"
    )
}

foreach ($proc in $existing) {
    try {
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
        Write-Host "Stopped PID $($proc.ProcessId)"
    } catch {
        Write-Warning "Could not stop PID $($proc.ProcessId): $($_.Exception.Message)"
    }
}

$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$pythonExe = if (Test-Path $venvPython) { $venvPython } else { "python" }

Write-Host "Starting Cognitia on port $port..."
$streamlitArgs = @("-m", "streamlit", "run", "cognitia.py", "--server.headless", "true", "--server.port", "$port")
$started = Start-Process -FilePath $pythonExe -ArgumentList $streamlitArgs -WorkingDirectory $projectRoot -PassThru

Write-Host "Started PID $($started.Id). Waiting for server..."
$deadline = (Get-Date).AddSeconds(25)
$isReady = $false

while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 500
    $probe = Test-NetConnection -ComputerName "127.0.0.1" -Port $port -WarningAction SilentlyContinue
    if ($probe.TcpTestSucceeded) {
        $isReady = $true
        break
    }
}

if (-not $isReady) {
    throw "Cognitia did not become ready on http://localhost:$port within timeout."
}

$url = "http://localhost:$port"
Write-Host "Cognitia is ready at $url"
Start-Process $url
