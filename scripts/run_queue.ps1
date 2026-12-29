# Runs atcs commands one after another in a folder, detached from any terminal session.
#   scripts/run_queue.ps1 -Dir <worktree> -Log <file> -Commands "train a.yaml", "train b.yaml"
# Add -Detach to start it in the background and return its process id.
# A failed command is retried (training resumes from its checkpoint). The log ends with
# "QUEUE DONE" or "QUEUE FAILED"; the same words are written to <Log>.end.
param(
    [Parameter(Mandatory)][string]$Dir,
    [Parameter(Mandatory)][string]$Log,
    [Parameter(Mandatory)][string[]]$Commands,
    [int]$Retries = 3,
    [switch]$Detach
)
$Dir = (Resolve-Path $Dir).Path
$Log = [IO.Path]::GetFullPath([IO.Path]::Combine($Dir, $Log))
New-Item -ItemType Directory -Force (Split-Path $Log) | Out-Null
if ($Detach) {
    Remove-Item "$Log.end" -ErrorAction SilentlyContinue
    $list = ($Commands | ForEach-Object { "'" + $_ + "'" }) -join ','
    $inner = "& '$PSCommandPath' -Dir '$Dir' -Log '$Log' -Retries $Retries -Commands $list"
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($inner))
    $line = "`"$((Get-Process -Id $PID).Path)`" -NoProfile -ExecutionPolicy Bypass -EncodedCommand $enc"
    # started by WMI, so it is not a child of this session and outlives it
    $si = New-CimInstance -CimClass (Get-CimClass Win32_ProcessStartup) -Property @{ ShowWindow = [uint16]0 } -ClientOnly
    $r = Invoke-CimMethod Win32_Process -MethodName Create -Arguments @{ CommandLine = $line; CurrentDirectory = $Dir; ProcessStartupInformation = $si }
    if ($r.ReturnValue -ne 0) { throw "could not start (code $($r.ReturnValue))" }
    return $r.ProcessId
}
Set-Location $Dir
$env:PYTHONUTF8 = '1'
$speed = Start-Process (Get-Process -Id $PID).Path -WindowStyle Hidden -PassThru -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSScriptRoot\full_speed.ps1`"", '-Root', $PID, '-Until', "`"$Log.end`""
$ok = $true
foreach ($c in $Commands) {
    for ($try = 1; $try -le $Retries; $try++) {
        "=== $(Get-Date -Format s) atcs $c (try $try)" | Out-File $Log -Append -Encoding utf8
        # "py some.module args" runs a module of this project, anything else is an atcs command
        $w = @($c -split ' ')
        if ($w[0] -eq 'py') { $exe = 'python.exe'; $w = @('-m') + $w[1..($w.Count - 1)] } else { $exe = 'atcs.exe' }
        & "$Dir\.venv\Scripts\$exe" @w 2>&1 | ForEach-Object { "$_" } | Out-File $Log -Append -Encoding utf8
        $code = $LASTEXITCODE
        "=== $(Get-Date -Format s) exit $code" | Out-File $Log -Append -Encoding utf8
        if ($code -eq 0) { break }
        Start-Sleep 5
    }
    if ($code -ne 0) { $ok = $false; break }
}
$end = if ($ok) { 'QUEUE DONE' } else { 'QUEUE FAILED' }
$end | Out-File $Log -Append -Encoding utf8
$end | Out-File "$Log.end" -Encoding utf8
