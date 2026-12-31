# Unix fixture. No Windows account, WSL instance, registry, port or real service.
param([string]$Package='')
$ErrorActionPreference='Stop'
if($env:OS -eq 'Windows_NT'){throw 'Only run the isolated fixture on Unix.'}
$src=Split-Path $PSScriptRoot -Parent
if($Package){$src=Join-Path $Package 'server'}
. (Join-Path $PSScriptRoot 'test_module_firewall212.ps1') -ModulePath (Join-Path $src 'windows/ModuleFirewall.ps1') -LoadMocksOnly
Set-StrictMode -Off
Import-Module (Join-Path $src 'windows/Core.psm1') -Force -DisableNameChecking
. (Join-Path $src 'windows/Migration.ps1')
. (Join-Path $src 'windows/SetupProgress.ps1')
. (Join-Path $src 'windows/CommanderNetwork.ps1')
. (Join-Path $src 'windows/ServerReset.ps1')
$realState=(Get-Command Get-KdResetState).ScriptBlock
$realMove=(Get-Command Move-KdResetFolders).ScriptBlock
$test=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
$OwnerSid='user';$svc='KienzleDoku';$reg='fixture'
function Get-ItemProperty($LiteralPath){return $script:registry}
function Set-ItemProperty($path,$name,$value){$script:registry|Add-Member -NotePropertyName $name -NotePropertyValue $value -Force}
function Remove-ItemProperty($LiteralPath,$Name){$script:registry.PSObject.Properties.Remove($Name)}
function Safe-Dir($path){$null=[IO.Directory]::CreateDirectory($path)}
function Protect {}
function Set-Service($name,$StartupType){$script:current.StartType=$StartupType}
function Stop-Service($name){$script:current.Status='Stopped'}
function Get-Service {return $script:current}
function Confirm-KdReset($Snapshot,$Archive,$Target){
    if($script:scenario -eq 'changed'){$script:current.Status='Stopped'}
    return ($script:scenario -ne 'cancel')
}
function Get-KdResetState {
    [pscustomobject]@{Root=$script:folder;Sid='service';Active=$true;Running=($script:current.Status -eq 'Running');Pending=$script:registry.Reset222}
}
function Move-KdResetFolders($Base,$Archive){
    if($script:interrupt){
        [IO.Directory]::Move("$Base/Server","$Archive/Server")
        $script:interrupt=$false
        throw 'Power loss'
    }
    & $realMove $Base $Archive
}
try{
    foreach($scenario in 'cancel','changed','foreign','missing','complete','resume','corrupt','empty'){
        Reset-Case
        $script:folder=Join-Path $test $scenario
        $script:current=[pscustomobject]@{Status='Running';StartType='Automatic'}
        $script:registry=[pscustomobject]@{Ready=1;ServiceAccepted221='old';Migration221='prior';Root=$folder;Sid='service'}
        $script:interrupt=($scenario -eq 'resume')
        foreach($part in 'Config','Logs','Temp','Server','Modelle','WSL'){Safe-Dir "$folder/$part"}
        [IO.File]::WriteAllText("$folder/Modelle/file",'original model')
        [IO.File]::WriteAllText("$folder/Logs/service.log",'diagnostic')
        if($scenario -ne 'missing'){[IO.File]::WriteAllText("$folder/WSL/ext4.vhdx",'old server')}
        if($scenario -ne 'empty'){Write-Json "$folder/Config/service.json" @{Base=$folder;ModulePorts=@(8445)}}
        if($scenario -eq 'corrupt'){[IO.File]::WriteAllText("$folder/Config/service.json",'{')}
        Initialize-KdServicePorts $null $null
        $plan=New-KdFirewallPlan -Ports @(8445) -PreviousPorts @() -Address $ip
        Set-KdModuleFirewall $plan
        if($scenario -eq 'changed'){
            Expect-Failure {Invoke-KdReset} 'Vorschau'
            Check (!$registry.Reset222 -and $registry.Ready) 'Changed preview applied'
            continue
        }
        if($scenario -eq 'cancel'){
            $r=Invoke-KdReset
            Check ($r.cancelled -and $registry.Ready -and $current.Status -eq 'Running' -and !$registry.Reset222) 'Cancel mutated service'
            continue
        }
        if($scenario -eq 'foreign'){
            $script:win[$wn].LocalPort=@('80')
            Expect-Failure {Invoke-KdReset} 'abweichende Regel'
            Check ($current.Status -eq 'Running' -and !$registry.Reset222 -and $registry.Ready -and $win[$wn].LocalPort[0] -eq '80' -and (Test-Path "$folder/Config/service.json")) 'Foreign entry modified'
            continue
        }
        if($scenario -eq 'resume'){
            Expect-Failure {Invoke-KdReset} 'Power loss'
            $prior=$registry.Reset222
            Check ($prior -and $registry.Ready -and !(Test-Path "$folder/Server")) 'Journal lost'
        }
        $result=Invoke-KdReset
        if($scenario -eq 'resume'){Check ($result.generation -eq $prior) 'Second generation created'}
        Check ($result.ok -and $result.generation -eq $registry.Generation222) 'Wrong registration'
        Check (!$registry.Ready -and !$registry.ServiceAccepted221 -and !$registry.Migration221 -and !$registry.Reset222) 'Stale flags'
        Check ($current.StartType -eq 'Disabled' -and $current.Status -eq 'Stopped') 'Old service still active'
        Check ((Get-Content "$folder/Modelle/file") -eq 'original model') 'Model archive touched'
        Check (!(Test-Path "$folder/Config") -and (Test-Path "$($result.archive)/Logs/service.log")) 'Archive incomplete'
        if($scenario -ne 'missing'){Check ((Get-Content "$folder/WSL/ext4.vhdx") -eq 'old server') 'Old disk touched'}
        Check (!$win[$wn] -and !$hvRules[$hn] -and $hvRules['WslCore-Allow-Inbound-ICMPv4']) 'Wrong firewall retirement'
        Check ((Get-KdDistroName $registry) -ceq "kienzledoku-server-$($result.generation)") 'Wrong distribution'
        Check ((Get-KdWslDirectory $folder $registry) -eq $result.target) 'Wrong folder'
        Check ((Get-KdMigrationPlan $registry '' $null $false $current $false $false) -eq 'new') 'Old server detected after clean'
        $again=Invoke-KdReset
        Check ($again.generation -ne $result.generation -and (Test-Path $result.archive)) 'Old backup overwritten'
    }
    Expect-Failure {Get-KdGeneration ([pscustomobject]@{Generation222='../unsafe'})} 'Ungültige'
    Safe-Dir "$test/safe"
    $null=New-Item -ItemType SymbolicLink -Path "$test/link" -Target "$test/safe"
    $link=Join-Path $test 'link'
    Expect-Failure {Test-KdResetFolder $link} 'Verknüpfter'
    Check ((Get-KdDistroName $null) -eq 'kienzledoku-server') 'Old migration broken'
    Write-Output 'PASS Windows server reset, missing data, archive, cancel, changed inventory, foreign rules, interrupt/resume, repeat'
}finally{
    if(Test-Path -LiteralPath $test){Remove-Item -LiteralPath $test -Recurse -Force}
}
