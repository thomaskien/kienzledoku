# Exercise just the two final error handlers. No registration, UAC, WSL or service calls.
$ErrorActionPreference='Stop'
$server=Split-Path $PSScriptRoot -Parent
$windows=Join-Path (Split-Path $server -Parent) 'windows'
Import-Module (Join-Path $server 'windows/Core.psm1') -Force -DisableNameChecking
. (Join-Path $server 'windows/Migration.ps1')
. (Join-Path $server 'windows/WizardError.ps1')
function Handler([string]$File){
    $tokens=$null;$errors=$null
    $tree=[Management.Automation.Language.Parser]::ParseFile($File,[ref]$tokens,[ref]$errors)
    if($errors.Count){throw $errors[0]}
    $block=$tree.EndBlock.Statements[-1].CatchClauses[-1].Body.Extent.Text
    if(!$block.Contains('exit 1')){throw 'Expected installer error handler'}
    return $block.Replace('exit 1','return')
}
$a=Handler (Join-Path $windows 'Admin.ps1')
$b=Handler (Join-Path $windows 'WizardBridge.ps1')
$reply=Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
$id=Split-Path $reply -Leaf
$null=[IO.Directory]::CreateDirectory($reply)
try{
    $script:stage='windows';$script:completed=@();$script:KdFirewallChecks=@{}
    $script:kdInventory=@{service=$true;config=$true;disk=$false;managed=$true}
    $script:installStep='Windows und WSL'
    $ResultPath=Join-Path $reply 'wizard.json'
    Write-Json (Join-Path $reply 'step.json') @{stage='windows';completed=@()}
    # Native paths let the same test run on macOS and Windows.
    $a=$a.Replace('$reply\result.json','$reply/result.json')
    $b=$b.Replace('$reply\step.json','$reply/step.json')
    & ([scriptblock]::Create('try{Get-KdMigrationPlan ([pscustomobject]@{Ready=1}) "" $true $false $true $false $false}catch'+$a))
    $result=Read-Json (Join-Path $reply 'result.json')
    & ([scriptblock]::Create('try{throw "Systemeinrichtung, Zeile $($result.line) • $($result.error)"}catch'+$b))
    $report=Read-Json $ResultPath
    if($report.done -or $report.attempt -ne $id -or $report.stage -ne 'windows' -or
       $report.diagnostic.file -ne 'Migration.ps1' -or !$report.diagnostic.line -or
       $report.diagnostic.line -ne $result.line -or !$report.diagnostic.time -or
       $report.diagnostic.version -ne (Get-InstallerVersion) -or
       $report.diagnostic.inventory.disk -ne $false -or !$report.diagnostic.inventory.config -or
       !$report.error.Contains('WSL\ext4.vhdx') -or $report.error.Contains('service.json')){
        throw 'Missing or incorrect migration evidence in desktop response'
    }
    Write-Output 'PASS actual UAC and desktop error handlers retain missing WSL component, source and attempt'
}finally{
    Remove-Item -LiteralPath $reply -Recurse -Force
}
