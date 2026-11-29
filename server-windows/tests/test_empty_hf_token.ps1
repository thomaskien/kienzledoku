# Load the same server scripts as the installer, in a disposable per-user state directory.
$ErrorActionPreference='Stop'
Set-StrictMode -Version 2
$server=Split-Path $PSScriptRoot -Parent
$desktop=Join-Path (Split-Path $server -Parent) 'windows/WizardBridge.ps1'
Import-Module (Join-Path $server 'windows/Core.psm1') -Force -DisableNameChecking
$powerShell=(Get-Process -Id $PID).Path
$state=Join-Path ([IO.Path]::GetTempPath()) ('kd-token-'+[guid]::NewGuid().ToString('N'))
$oldOs=$env:OS
$oldWindir=$env:windir
$oldLocal=$env:LOCALAPPDATA
function Assert($Condition,[string]$Message){if(!$Condition){throw $Message}}
try {
    $env:OS='synthetic'
    $env:LOCALAPPDATA=$state
    $stateDir=Join-Path $state 'kienzledoku-server'
    [IO.Directory]::CreateDirectory($stateDir)|Out-Null
    $token=Join-Path $stateDir 'hf.token'
    $config=Join-Path $stateDir 'pending.json'
    $progress=Join-Path $stateDir 'progress.json'
    Write-Json $config @{StateDirectory=$stateDir;TokenFile=$token}
    [IO.File]::WriteAllBytes($token,[byte[]]@())
    & $powerShell -NoProfile -NonInteractive -File (Join-Path $server 'windows/Engine.ps1') -Action Install -ConfigPath $config | Out-Null
    Assert ($LASTEXITCODE -eq 1 -and (Read-Json $progress).Message -match 'Windows 11 x64 erforderlich') 'Empty hf.token must reach platform preflight and produce progress.json'
    $failure=''
    try { Test-HfAccess '' $server } catch { $failure=$_.Exception.Message }
    Assert ($failure -match 'Ohne Hugging-Face-Lesetoken.*lokale Sprechertrennung.*Modellarchiv') 'Missing gated model must explain why local speaker separation is unavailable'

    $tokens=$null;$errors=$null
    $ast=[Management.Automation.Language.Parser]::ParseFile($desktop,[ref]$tokens,[ref]$errors)
    Assert (!$errors) 'Invalid WizardBridge syntax'
    $run=$ast.Find({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Run-Engine'},$true)
    . ([scriptblock]::Create($run.Extent.Text))
    $serverRoot=Join-Path $state 'test-server'
    $engineDir=Join-Path $serverRoot 'windows'
    [IO.Directory]::CreateDirectory($engineDir)|Out-Null
    if($oldOs -ne 'Windows_NT'){
        $env:windir=Join-Path $state 'windows'
        $system=Join-Path $env:windir 'System32/WindowsPowerShell/v1.0'
        [IO.Directory]::CreateDirectory($system)|Out-Null
        New-Item -ItemType SymbolicLink -Path (Join-Path $system 'powershell.exe') -Target $powerShell | Out-Null
    }
    $fake=Join-Path $engineDir 'Engine.ps1'
    foreach($status in @('missing','invalid')){
        if($status -eq 'missing'){Remove-Item -LiteralPath $progress}else{[IO.File]::WriteAllText($progress,'{')}
        [IO.File]::WriteAllText($fake,"[Console]::Error.WriteLine('synthetic startup error'); exit 37")
        $failure=''
        try { Run-Engine Install $config } catch { $failure=$_.Exception.Message }
        Assert ($failure -match 'Exitcode 37' -and $failure -match 'synthetic startup error') 'Engine exit code and original error must survive missing or unreadable status'
    }
    [IO.File]::WriteAllText($fake,'exit 0')
    $failure=''
    try { Run-Engine Install $config } catch { $failure=$_.Exception.Message }
    Assert ($failure -match 'Exitcode 0') 'Missing final status must not be accepted as success'
    Write-Json $progress @{Phase='complete';Finished=$true;Success=$true;Message='Fertig'}
    Run-Engine Install $config
    Write-Output 'PASS Empty token file, missing protected model and original startup errors from a child process'
} finally {
    $env:windir=$oldWindir;$env:LOCALAPPDATA=$oldLocal;$env:OS=$oldOs
    if([IO.Directory]::Exists($state)){Remove-Item -LiteralPath $state -Recurse -Force}
}
