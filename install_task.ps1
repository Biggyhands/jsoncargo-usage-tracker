$ErrorActionPreference = 'Stop'

$taskName = 'JSON Cargo Usage Tracker'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$script = Join-Path $PSScriptRoot 'track_usage.py'
$envFile = Join-Path $PSScriptRoot '.env'

foreach ($path in @($python, $script, $envFile)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Missing required file: $path. Follow the setup instructions in README.md."
    }
}

if (Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue) {
    throw "The task '$taskName' already exists. Manage it in Windows Task Scheduler."
}

$currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$credential = Get-Credential -UserName $currentUser -Message 'Enter the Windows account and password for the scheduled task.'
if (-not $credential) {
    throw 'Task registration was canceled.'
}
$password = $credential.GetNetworkCredential().Password
if (-not $password) {
    throw 'The account needs a password to run the task before sign-in.'
}

$action = New-ScheduledTaskAction -Execute $python -Argument ('"{0}"' -f $script) -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit (New-TimeSpan -Minutes 2) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

try {
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
        -Settings $settings -User $credential.UserName -Password $password -RunLevel Limited `
        -Description 'Records JSON Cargo API usage at Windows startup.' | Out-Null
} finally {
    Remove-Variable password, credential
}

Write-Host "Scheduled task installed: $taskName"
