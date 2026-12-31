# Run the bridge section after cancelling UAC preview, and after a successful
# machine reset whose user-side cleanup was interrupted. Only synthetic files.
param([string]$Package='')
if($env:OS -eq 'Windows_NT'){throw 'Only run the isolated fixture on Unix.'}
$ErrorActionPreference='Stop'
$src=Split-Path $PSScriptRoot -Parent
$root=Join-Path (Split-Path $src -Parent) 'windows'
if($Package){$root=$Package;$src=Join-Path $Package 'server'}
Import-Module (Join-Path $src 'windows/Core.psm1') -DisableNameChecking -Force
. (Join-Path $src 'windows/Migration.ps1')
. (Join-Path $root 'SetupUninstall.ps1')
$scratch=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
function Check($ok,$msg){if(!$ok){throw $msg}}
function Report {}
function Get-KdRegistration {return $null}
function Get-ItemProperty($LiteralPath,$Name){if(!$Name){return $script:machine}}
function Start-Process {
    $script:starts++
    Write-Json (Join-Path $reply 'result.json') @{ok=$true;cancelled=$script:cancelled;generation=$generation;archive='archive';target='target'}
    return [pscustomobject]@{ExitCode=0}
}
try{
    $env:LOCALAPPDATA=$scratch
    $env:windir=$scratch
    $state=Join-Path $scratch 'kienzledoku-server'
    $support=Join-Path $scratch 'kienzledoku-installer'
    $reply=Join-Path $scratch 'public'
    $InputPath="$scratch/input.json";$ResultPath="$scratch/out.json"
    $autoPath='unused';$autoName='server';$sid='owner'
    $id=[guid]::NewGuid().ToString('N')
    $generation=[guid]::NewGuid().ToString('N')
    $script:machine=[pscustomobject]@{Generation222=$generation;Root='C:\kienzledoku';OwnerSid=$sid}
    $null=[IO.Directory]::CreateDirectory($state)
    $null=[IO.Directory]::CreateDirectory("$support/Fehler")
    $null=New-PSDrive -Name C -PSProvider FileSystem -Root $scratch
    $source=[IO.File]::ReadAllText((Join-Path $root 'WizardBridge.ps1'))
    $a=$source.IndexOf('if($Action -eq ''Fresh''){')
    $b=$source.IndexOf('$autoValue=', $a)
    $code=$source.Substring($a,$b-$a).Replace('exit 0','return').Replace('$reply\result.json','$reply/result.json')
    $run=[scriptblock]::Create($code)
    $Action='Fresh'
    $userBackup="$state/Sicherung-$generation"
    $script:starts=0
    foreach($part in 'service.json','pending-install.json','client.token','workstation.json'){
        [IO.File]::WriteAllText("$state/$part",'personal')
    }
    foreach($part in 'auswahl-2.1.json','fortschritt-2.1.json','Fehler/example.json'){
        [IO.File]::WriteAllText("$support/$part",'personal')
    }
    $desktopPending=$false;$script:cancelled=$true
    & $run
    Check ((Read-Json $ResultPath).cancelled -and (Test-Path "$state/service.json") -and !(Test-Path $userBackup)) 'Cancel changed personal files'
    $desktopPending=$true;$script:cancelled=$false
    $null=[IO.Directory]::CreateDirectory($userBackup)
    [IO.File]::Move("$state/service.json","$userBackup/service.json")
    & $run
    Check ($script:starts -eq 1 -and (Read-Json $ResultPath).done) 'New UAC job created on resume'
    foreach($part in 'service.json','pending-install.json','client.token','auswahl-2.1.json','fortschritt-2.1.json'){
        Check ((Get-Content "$userBackup/$part") -eq 'personal') 'Incomplete backup'
    }
    Check ((Get-Content "$userBackup/bereit.txt") -eq $generation) 'No completion marker'
    Check ((Test-Path "$state/workstation.json") -and (Test-Path "$support/Fehler/example.json")) 'Lost workstation or errors'
    Check (!(Test-Path "$state/pending-install.json") -and !(Test-Path "$support/auswahl-2.1.json")) 'Stale selections'
    Write-Output 'PASS desktop cancellation and interrupted cleanup, local settings, credentials and diagnostics preserved'
}finally{
    if(Test-Path $scratch){Remove-Item -LiteralPath $scratch -Recurse -Force}
}
