# Actual transfer and registration, replacing Windows OS boundaries with fixtures.
param([string]$Package='')
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
if($Package){$root=Join-Path $Package 'server'}
Import-Module (Join-Path $root 'windows/Core.psm1') -DisableNameChecking -Force
. (Join-Path $root 'windows/Migration.ps1')
if(!('KdDisk221' -as [type])){Add-Type -Path (Join-Path $root 'windows/MigrationDisk.cs')}
$realCopy=(Get-Command Copy-KdBytes).ScriptBlock
$realRead=(Get-Command Open-KdReadHandle).ScriptBlock
$work=Join-Path ([IO.Path]::GetTempPath()) ('kd-221-'+[guid]::NewGuid().ToString('N'))
$script:cases=0
function Check($Ok,$Message){if(!$Ok){throw $Message}}
function Fails([scriptblock]$Run,$Pattern){
    try{& $Run}catch{if($_.Exception.Message -match $Pattern){return};throw}
    throw "Expected failure $Pattern"
}
function Scenario($Name){
    $script:cases++
    $script:base=Join-Path $work $Name
    foreach($part in 'WSL','Logs','Config','original'){$null=[IO.Directory]::CreateDirectory((Join-Path $base $part))}
    $script:src=Join-Path $base 'original/ext4.vhdx'
    $script:dst=Join-Path $base 'WSL/ext4.vhdx'
    $script:stage=Join-Path $base 'WSL/migration.vhdx'
    $script:journal=''
    $script:free=99GB
    $script:copies=0;$script:damaged=$false;$script:busy=0;$script:aclChanges=0
    $script:healthy=$false;$script:errAcl=$false
    $script:registered=$false;$script:deny=$false;$script:imports=0;$script:marker=$true
    [IO.File]::WriteAllText($src,'vhdxfile-original')
}
function Get-KdFreeSpace($Target){return $script:free}
function Set-ItemProperty($LiteralPath,$Name,$Value){
    Check ($LiteralPath -eq 'fake' -and $Name -eq 'Migration221') 'Unexpected registry access'
    $script:journal=$Value
}
function Open-KdTarget($Path){return [IO.File]::Open($Path,'Open','Read','None')}
function Get-KdFileIdentity($Handle,$Path){
    if($Path -eq $src){return 'source-id'}
    return 'target-id'
}
function Get-KdDiskAcl($Stream,$Account){
    Check ($Stream.Name -eq $dst) 'Unexpected ACL read'
    return [pscustomobject]@{Owner=$healthy;AdminOwner=!$healthy;Modify=$true;WriteDac=$healthy;System=$true;Admins=$true;Private=$healthy}
}
function Set-KdDiskAcl($Handle,$Account){
    Check ($Account -eq 'service-sid' -and $Handle.Name -eq $dst) 'ACL scope'
    $script:aclChanges++
    if(!$errAcl){$script:healthy=$true}
}
function Open-KdReadHandle($File){
    if($script:busy -gt 0){$script:busy--;throw [IO.IOException]::new('synthetic sharing violation',32)}
    & $realRead $File
}
function Copy-KdBytes($Context,$From,$To){
    $script:copies++
    & $realCopy $Context $From $To
    if($damaged){$To.Position=9;$To.WriteByte(122);$To.Flush($true)}
}
function Run-Copy([bool]$Reg=$false,[bool]$Failure=$false){
    $q=New-KdTransfer $base 'fake' 'desktop-sid' 'service-sid' ([guid]::NewGuid().ToString('N')) $src $script:journal $Failure
    $q.SourceHandle=Open-KdSource $q
    try{Invoke-KdTransfer $q $Reg}finally{Close-KdTransfer $q}
}
function Get-KdRegistration($Path){if($script:registered){return [pscustomobject]@{Disk=$dst}}}
function Confirm-KdImportFile($Path,$Journal){
    Check ($Path -eq $dst -and $healthy -and $Journal.Phase -eq 'importing') 'Premature WSL import'
}
function Progress {}
function Invoke-WslManagement([string[]]$Arguments,[switch]$Result){
    Check ($Result -and ($Arguments -join '|') -eq "--import-in-place|kienzledoku-server|$dst") 'Unexpected distro operation'
    $script:imports++
    if($deny){return [pscustomobject]@{ExitCode=-1;Output='Wsl/Service/RegisterDistro/MountDisk/HCS/E_ACCESSDENIED'}}
    $script:registered=$true
    return [pscustomobject]@{ExitCode=0;Output=''}
}
function Wsl([string[]]$Arguments,[switch]$Capture){
    Check (($Arguments -join ' ') -eq 'test -f /etc/kienzledoku-server/windows-installer-owned') 'Ownership check missing'
    if(!$marker){throw 'missing owner marker'}
}
function Register-TestDisk{Invoke-KdRegistration $dst ($script:journal|ConvertFrom-Json) $registered}
try{
    $ready=[pscustomobject]@{Ready=1}
    $partial=[pscustomobject]@{Ready=0}
    Check ((Get-KdMigrationPlan $null '' $null $false $false $false $false) -eq 'new') 'New install'
    Check ((Get-KdMigrationPlan $null 'disk' $null $false $false $false $false) -eq 'migrate') '1.x migration'
    Check ((Get-KdMigrationPlan $ready 'old' $true $false $true $true $false) -eq 'managed') 'Active 2.x must take precedence'
    Check ((Get-KdMigrationPlan $partial '' $true $true $true $true $false) -eq 'managed') 'Pending firewall'
    Fails {Get-KdMigrationPlan $ready 'disk' $true $false $true $false $false} 'unvollständig'
    Fails {Get-KdMigrationPlan $partial '' $null $false $false $true $false} 'Herkunft'
    Fails {Get-KdMigrationPlan $partial '' $null $false $false $false $true} 'fehlt'
    Fails {Get-KdMigrationPlan ([pscustomobject]@{Migration221='{}'}) '' $true $false $true $true $false} 'fehlt'
    Scenario 'delay'
    $script:busy=1
    Run-Copy
    Check ($copies -eq 1 -and $aclChanges -eq 1 -and (Get-FileHash $src).Hash -eq (Get-FileHash $dst).Hash) 'Copy and ACL'
    Register-TestDisk
    Run-Copy $true;Register-TestDisk
    Check ($copies -eq 1 -and $imports -eq 1) 'Duplicate registration on resume'
    Scenario 'timeout'
    $script:busy=2
    $q=New-KdTransfer $base fake user account attempt $src '' $false
    Fails {Open-KdSource $q 0} 'belegt'
    Check ($q.Detail.Lock -eq 'timeout' -and !(Test-Path $dst)) 'Timeout not clean'
    Scenario 'hash'
    $script:damaged=$true
    Fails {Run-Copy} 'SHA-256'
    $residue=Join-Path "$base/WSL" ($journal|ConvertFrom-Json).Temp
    Check ((Test-Path $residue) -and !(Test-Path $dst) -and !$imports) 'Unverified file promoted'
    $script:damaged=$false
    Run-Copy;Register-TestDisk
    Check ($copies -eq 2 -and $imports -eq 1 -and (Test-Path $residue)) 'Copy retry'
    Scenario 'old408'
    [IO.File]::WriteAllText($stage,'partial')
    $script:free=1GB
    Fails {Run-Copy} 'GB'
    Check ([IO.File]::ReadAllText($stage) -eq 'partial' -and !$copies) 'Remainder destroyed'
    $script:free=10GB;Run-Copy
    Check ((Test-Path $dst) -and (Test-Path $stage)) 'Retry failed'
    Scenario 'staged'
    [IO.File]::Copy($src,$stage);$script:free=1GB
    Run-Copy
    Check (!$copies -and (Test-Path $dst)) 'Verified staged data not reused'
    Scenario 'old458'
    [IO.File]::Copy($src,$dst)
    Run-Copy
    Check ($aclChanges -eq 1 -and !$copies) 'Owner repair'
    $script:deny=$true
    Fails {Register-TestDisk} 'E_ACCESSDENIED'
    $script:deny=$false
    Run-Copy;Register-TestDisk
    Check ($aclChanges -eq 1 -and !$copies -and $imports -eq 2) 'Failed attach retry'
    Scenario 'stale'
    [IO.File]::Copy($src,$dst)
    [IO.File]::AppendAllText($src,'-new')
    Fails {Run-Copy} 'weichen'
    Check ([IO.File]::ReadAllText($dst) -eq 'vhdxfile-original') 'Ambiguous disk replaced'
    Run-Copy $false $true
    Check ($copies -eq 1 -and @(Get-ChildItem "$base/WSL/recovery-*.vhdx").Count -eq 1 -and
          (Get-FileHash $src).Hash -eq (Get-FileHash $dst).Hash) 'Stale preserved disk'
    Scenario 'copy-interrupted'
    Run-Copy
    $r=$journal|ConvertFrom-Json;$r.Phase='prepared';$script:journal=$r|ConvertTo-Json
    [IO.File]::AppendAllText($src,'-old-server-ran')
    Run-Copy;Run-Copy
    Check ($copies -eq 2) 'Old Commander resumed before first import'
    Scenario 'import-interrupted'
    Run-Copy;Register-TestDisk
    [IO.File]::AppendAllText($dst,'-mounted')
    Run-Copy $true;Register-TestDisk
    $dstHash=(Get-FileHash $dst).Hash
    [IO.File]::AppendAllText($src,'-old-server-ran')
    Fails {Run-Copy $true} 'weichen'
    Check ($copies -eq 1 -and $imports -eq 1 -and (Get-FileHash $dst).Hash -eq $dstHash) 'Diverged original and mounted disk'
    Scenario 'registration'
    Fails {Run-Copy $true} 'fehlt'
    [IO.File]::WriteAllText($dst,'vhdxfile-other')
    Fails {Run-Copy $true $true} 'weichen'
    Check (!$aclChanges -and !$copies) 'Registered target changed'
    Scenario 'permissions'
    $script:errAcl=$true
    Fails {Run-Copy} 'Zugriffsrechte'
    $script:errAcl=$false
    Run-Copy
    $script:marker=$false
    Fails {Register-TestDisk} 'owner marker'
    Check ($copies -eq 1) 'ACL retry recopied good file'
    Scenario 'protect'
    Fails {New-KdTransfer $base fake user account job $dst '' $false} 'getrennt'
    [IO.File]::WriteAllText($src,'malformed')
    Fails {Run-Copy} 'VHDX-Dateikopf'
    Check (!$copies -and !$imports -and !$aclChanges) 'Invalid source copied'
    Scenario 'previous-error'
    [IO.File]::Copy($src,$dst)
    $prev=[pscustomobject]@{Version='2.1.6';Commander=$true;Base=$base}
    $svc=[pscustomobject]@{Status='Stopped';StartType='Manual'}
    Write-Json (Join-Path $base 'Config/service.json') $prev
    Write-Json (Join-Path $base 'Logs/progress.json') @{Phase='migration'}
    Write-Json (Join-Path $base 'Logs/service.json') @{Ready=$false;Message="--import-in-place kienzledoku-server $dst Wsl/Service/RegisterDistro/MountDisk/HCS/E_ACCESSDENIED"}
    Check (Get-KdOldFailure $base $prev $partial $svc) 'Old failed attach not recognized'
    Write-Json (Join-Path $base 'Logs/progress.json') @{Phase='ready'}
    Check (!(Get-KdOldFailure $base $prev $partial $svc)) 'Success evidence ignored'
    Fails {Assert-KdRegistrationPath $dst $src} 'anderen Datenträger'
    Fails {New-KdTransfer $base fake wrong account job $src '{"Schema":1,"User":"other"}' $false} 'Zuordnung'
    Scenario 'ready-before-commit'
    $job=[guid]::NewGuid().ToString('N');$start=[guid]::NewGuid().ToString('N')
    $record=@{Schema=1;Phase='importing';Account='service-sid';Job=$job;Boot=$start}
    $machine=[pscustomobject]@{Migration221=($record|ConvertTo-Json);Sid='service-sid'}
    $ack=[pscustomobject]@{Ready=$true;Request=$job;Boot=$start}
    $previous=[pscustomobject]@{Base=$base;DiskPlan221='migrate';AdminRetryId=$job}
    Check (Test-KdCompletedBoot $machine $base $previous $ack) 'Successful service boot not recognized'
    $ack.Boot='previous'
    Check (!(Test-KdCompletedBoot $machine $base $previous $ack)) 'Stale service proof accepted'
    Scenario 'handshake'
    $boot=[guid]::NewGuid().ToString('N')
    $task=[guid]::NewGuid().ToString('N')
    $cfg=[pscustomobject]@{AdminRetryId=$task;Base=$base;DiskPlan221='migrate'}
    $q=New-KdTransfer $base 'fake' 'desktop-sid' 'service-sid' $task $src '' $false
    $q.SourceHandle=Open-KdSource $q
    $script:machineFixture=[pscustomobject]@{Sid='service-sid';Root=$base;Migration221=''}
    $script:ensured=0
    function Get-KdAccountSid{return 'service-sid'}
    function Get-ItemProperty($LiteralPath){
        if((Test-Path (Join-Path $base 'Logs/migration-probe.json')) -and !$script:machineFixture.Migration221){
            Wait-KdDiskProbe $q
            $script:machineFixture.Migration221=$script:journal
        }
        return $script:machineFixture
    }
    function Ensure-Wsl {$script:ensured++}
    function Get-WslVersion($Probe){return '2.7.3.0'}
    function Invoke-WslManagement([string[]]$Arguments,[switch]$Result){
        if($Arguments[0] -eq '--version'){return [pscustomobject]@{ExitCode=0;Output='WSL: 2.7.3.0'}}
        Check (($Arguments -join '|') -eq "--import-in-place|kienzledoku-server|$dst") 'Wrong import'
        $script:registered=$true;$script:imports++
        return [pscustomobject]@{ExitCode=0;Output=''}
    }
    $request=Join-Path $base 'Config/setup.request'
    $stop=Join-Path $base 'stop'
    [IO.File]::WriteAllText($request,'wrong')
    Fails {Initialize-KdServiceDisk $base $cfg $true $stop} 'Dienstauftrag'
    [IO.File]::WriteAllText($request,$task)
    $script:machineFixture.Sid='wrong'
    Fails {Initialize-KdServiceDisk $base $cfg $true $stop} 'Dienstkonto'
    $script:machineFixture.Sid='service-sid'
    try{
        Set-StrictMode -Version 2
        Initialize-KdServiceDisk $base $cfg $true $stop
        Check ($ensured -eq 1 -and $imports -eq 1 -and $q.Record.Boot -eq $boot -and $q.Detail.Version -eq '2.7.3.0') 'Hand-off failed'
        Fails {Initialize-KdServiceDisk $base $cfg $false $stop} 'Übernahme'
        $script:machineFixture|Add-Member -NotePropertyName Ready -NotePropertyValue 1
        Initialize-KdServiceDisk $base $cfg $false $stop
        Check ($imports -eq 1 -and $copies -eq 1) 'Regular service boot repeated migration'
        $registered=$false;$cfg.DiskPlan221='managed'
        Fails {Initialize-KdServiceDisk $base $cfg $true $stop} 'Keine passende Registrierung'
        Check ($ensured -eq 1) 'Missing registration caused a fresh installation'
    }finally{Close-KdTransfer $q;Set-StrictMode -Off}
    Write-Output "PASS $cases isolated migration scenarios plus planning and resume checks"
}finally{if(Test-Path $work){Remove-Item -LiteralPath $work -Recurse -Force}}
