# Run the transaction logic of Admin.ps1 on synthetic files under macOS/Linux.
# No Windows account creation, SCM, registry, WSL or actual firewall operations.
param([string]$Package='')
$ErrorActionPreference='Stop'
if($env:OS -eq 'Windows_NT'){Write-Output 'SKIP Unix-only service simulation';return}
$source=Split-Path -Parent $PSScriptRoot
$admin=Join-Path (Split-Path -Parent $source) 'windows/Admin.ps1'
if($Package){
    $admin=Join-Path $Package 'Admin.ps1'
    $source=Join-Path $Package 'server'
}
. (Join-Path $PSScriptRoot 'test_module_firewall212.ps1') -ModulePath (Join-Path $source 'windows/ModuleFirewall.ps1') -LoadMocksOnly
Import-Module (Join-Path $source 'windows/Core.psm1') -DisableNameChecking -Force
. (Join-Path $source 'windows/SetupProgress.ps1')
. (Join-Path $source 'windows/CommanderNetwork.ps1')
Set-StrictMode -Off
$nodes=[Management.Automation.Language.Parser]::ParseFile($admin,[ref]$null,[ref]$null)
foreach($fn in $nodes.FindAll({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and
    $n.Name -in @('Set-KdStage','Save-KdLocalRetry','Complete-KdService','Install-Service')},$true)){
    $body=$fn.Extent.Text
    if($fn.Name -eq 'Install-Service'){
        # Simulate the account and drive validation preceding the real transaction.
        $body='function Install-Service {'+$body.Substring($body.IndexOf('$cfg=Read-Json "$state\pending-install.json"'))
        $body=$body.Replace('if($isNew){','if($isNew){throw "Unexpected real provisioning";')
    }
    . ([scriptblock]::Create($body.Replace('\','/')))
}
function Check-Path {}
function Safe-Dir($path){$null=[IO.Directory]::CreateDirectory($path)}
function Protect {}
. (Join-Path $source 'windows/Migration.ps1')
function Network($action){Check ($action -eq 'Features') 'Unexpected network activation'}
function Start-Sleep {param($Seconds,$Milliseconds)}
function Set-ItemProperty($path,$name,$value){$installed.$name=$value}
function Set-Service($name,$StartupType){$current.StartType=$StartupType}
function Get-Service { $current }
function sc.exe {}
function Get-NetFirewallProfile {
    [CmdletBinding()]param($PolicyStore)
    foreach($name in 'Domain','Private','Public'){[pscustomobject]@{Name=$name;Enabled='True';DefaultInboundAction=$script:policy}}
}
function Assert-KdCommander($addr,$secret){
    if($addr -ne '127.0.0.1' -or $secret -ne 'test-local'){throw 'Loopback not healthy'}
}
function Finish-KdNetwork {
    Check ($installed.Ready -and $current.StartType -eq 'Automatic') 'Premature network activation'
    $script:lan++
}
function Get-NetTCPConnection {param($State)
    if($case -eq 'occupied'){[pscustomobject]@{LocalAddress=$ip;LocalPort=8185}}
}
function Invoke-KdNetsh($Arguments,[switch]$Capture){
    Check ($current.Status -eq 'Stopped') 'Proxy changed while running'
    Check ($Arguments[3] -eq 'v4tov4') 'Unexpected protocol'
    if($Arguments[2] -eq 'show'){return $script:mapping}
    Check ($Arguments[4] -eq "listenaddress=$ip" -and $Arguments[5] -eq 'listenport=8185') 'Wrong listener'
    if($Arguments[2] -eq 'delete'){
        Check ($script:mapping -eq "$ip 8185 127.0.0.1 8185") 'Foreign proxy deleted'
        $script:mapping=''
    }elseif($Arguments[2] -eq 'add'){
        Check (!$script:mapping -and $Arguments[6] -eq 'connectaddress=127.0.0.1' -and $Arguments[7] -eq 'connectport=8185') 'Wrong rollback'
        $script:mapping="$ip 8185 127.0.0.1 8185"
    }else{throw 'Unexpected netsh'}
}
function Stop-Service { $current.Status='Stopped';$script:stops++ }
function Start-Service {
    $script:starts++
    $current.Status='Running'
    $saved=Read-Json "$base/Config/service.json"
    if($saved.DirectCommanderAddress){
        Check (!$script:mapping -and !$script:win.ContainsKey('kienzledoku-server-8185')) 'Proxy still bound during WSL startup'
        Check ($script:win.ContainsKey('KienzleDoku-WSL-8185') -and $script:hvRules.ContainsKey('KienzleDoku-WSL-HV-8185')) 'Missing direct rules before startup'
        if($case -eq 'rollback'){throw 'Simulated WSL failure'}
    }
    [IO.File]::WriteAllText("$base/Config/client.token",'test-local')
    Write-Json "$base/Logs/service.json" @{Ready=$true;Request=$Id}
    foreach($r in $script:win.Values){$r.EnforcementStatus=@('ProfileInactive','Enforced')}
}
$testRoot=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
$server="$testRoot/fixture"
$OwnerSid='test-owner'; $svc='fake'; $reg='mock'
try {
    Safe-Dir "$server/windows"
    foreach($f in 'VERSION','linux-payload.tar','suite.tar.gz','KienzleDokuService.exe','models.json','audio-files.json','audio-turbo-files.json'){
        [IO.File]::WriteAllText("$server/$f","test $f")
    }
    foreach($f in 'Service.ps1','Migration.ps1','MigrationDisk.cs','Engine.ps1','CommanderNetwork.ps1','SetupProgress.ps1','ModuleFirewall.ps1','Core.psm1','suite_wsl.py'){
        Copy-Item "$source/windows/$f" "$server/windows/$f"
    }
    foreach($case in 'fresh222','healthy','retry','unsafe','unavailable','changed','upgrade','rollback','foreign','unowned','wrong-rule','direct-only','partial','occupied'){
        Reset-Case
        $base="$testRoot/$case";$state="$base/user";$reply="$base/output"
        foreach($dir in $state,$reply,"$base/Config","$base/Logs","$base/Temp"){Safe-Dir $dir}
        $ui=[pscustomobject]@{resume_attempt=$false;services=@('ocr');modules=@{};module_secrets=@{};role_actions=[pscustomobject]@{services=[pscustomobject]@{}}}
        $current=[pscustomobject]@{Status='Stopped';StartType='Manual'}
        $installed=[pscustomobject]@{Ready=0;OwnerSid='';ServiceAccepted221=''}
        Safe-Dir "$base/WSL"
        [IO.File]::WriteAllText("$base/WSL/ext4.vhdx",'simulated')
        Write-Json "$base/Config/service.json" @{Base=$base;Version='2.1.5';Commander=$true}
        $config=@{Version='2.1.4';StateDirectory='';InstallDirectory='';CacheDirectory='';Sources=@();Base=$base;AdminRetryId='';Commander=$true;ServerRole='full';TokenFile='';RemoteLlmTokenFile='';RemoteDiarTokenFile='';CommanderTokenFile='';ModuleAddress=$ip;ModulePorts=@(8443);NetworkMode='lan';NetworkAddress=$ip;Services=@{ocr=@{}}}
        Write-Json "$state/pending-install.json" $config
        $script:starts=0;$script:stops=0;$script:lan=0;$script:completed=@()
        $script:policy=if($case -eq 'unsafe'){'Allow'}else{'Block'}
        $Id=[guid]::NewGuid().ToString('N')
        $marker="$base/Config/setup-firewall-pending.json"
        if($case -eq 'fresh222'){
            $current.StartType='Disabled'
            $key=[guid]::NewGuid().ToString('N')
            $installed|Add-Member -NotePropertyName Generation222 -NotePropertyValue $key
            Remove-Item -LiteralPath "$base/Config/service.json"
            Expect-Failure {Install-Service} 'aktive WSL-Einrichtung'
            $config.Generation222=$key
            Write-Json "$state/pending-install.json" $config
            Install-Service
            $created=Read-Json "$base/Config/service.json"
            Check ($created.DiskPlan221 -eq 'new' -and $created.Generation222 -eq $key) 'Old WSL data adopted'
            Check ($current.StartType -eq 'Automatic' -and $script:starts -eq 1 -and $script:stops -eq 0) 'Fresh service failed'
            Check ((Get-Content "$base/WSL/ext4.vhdx") -eq 'simulated') 'Original disk was overwritten'
            [IO.File]::WriteAllText("$base/WSL/Neu-$key/ext4.vhdx",'new')
            $Id=[guid]::NewGuid().ToString('N')
            Install-Service
            Check ((Read-Json "$base/Config/service.json").DiskPlan221 -eq 'managed') 'Update lost new generation'
            continue
        }
        if($case -eq 'unavailable'){$script:fail='New-NetFirewallHyperVRule'}
        if($case -in @('upgrade','rollback','foreign','unowned','wrong-rule','direct-only','partial','occupied')){
            $oldRule='kienzledoku-server-8185'
            $legacyFile="$base/Config/network-owned.json"
            $newRule='KienzleDoku-WSL-8185';$newHv='KienzleDoku-WSL-HV-8185'
            $script:mapping=''
            if($case -ne 'direct-only'){
                $installed.Ready=1;$installed.OwnerSid=$OwnerSid;$current.Status='Running'
                Copy-Item $server "$base/Server" -Recurse
                $config.Version='2.1.5'
                Write-Json "$base/Config/service.json" $config
                $script:mapping="$ip 8185 127.0.0.1 8185"
                if($case -notin @('unowned','occupied')){
                    Write-Json $legacyFile @{Address=$ip;Port=8185}
                    New-NetFirewallRule -Name $oldRule -DisplayName 'kienzledoku Server (8185)' -Direction Inbound -Action Allow -Enabled True -Protocol TCP -LocalPort 8185 -LocalAddress $ip -RemoteAddress LocalSubnet -Profile Any -PolicyStore PersistentStore
                }
                if($case -eq 'foreign'){$script:mapping="$ip 8185 192.0.2.50 9999"}
                if($case -eq 'wrong-rule'){$script:win[$oldRule].LocalPort=@('80')}
                if($case -in @('partial','occupied')){$script:mapping=''}
                $config.ModulePorts=@(8443,8445)
            }else{$config.ModulePorts=@()}
            $config.DirectCommanderAddress=$ip
            $config.Version='2.2.2'
            Write-Json "$state/pending-install.json" $config
            if($case -in @('rollback','foreign','unowned','wrong-rule','occupied')){
                $expected=$script:mapping
                Expect-Failure {Install-Service} 'Simulated WSL failure|Abweichende|Fremde Windows|anderer Windows-Dienst'
                Check ($script:mapping -eq $expected -and !$script:win.ContainsKey($newRule)) 'Forwarding restore failed'
                Check ($script:win.ContainsKey($oldRule) -eq ($case -notin @('unowned','occupied'))) 'Legacy rule lost or invented'
                Check ($current.Status -eq 'Running' -and (Read-Json "$base/Config/service.json").Version -eq '2.1.5') 'Service not restored'
                continue
            }
            Install-Service
            Check (!(Test-Path $legacyFile) -and !$script:mapping -and !$script:win.ContainsKey($oldRule)) 'Legacy migration incomplete'
            Check ($script:win[$newRule].LocalAddress[0] -eq $ip -and $script:win[$newRule].RemoteAddress[0] -eq 'LocalSubnet') 'Wrong LAN scope'
            Check ($script:hvRules[$newHv].LocalAddresses[0] -eq $ip -and $script:hvRules[$newHv].RemoteAddresses[0] -eq '10.0.80.0/21') 'Wrong Hyper-V scope'
            $ui.resume_attempt=$true
            $Id=[guid]::NewGuid().ToString('N')
            Install-Service
            Check ($script:starts -eq 1 -and $script:lan -eq 2) 'Resume lost the direct service'
            $config.NetworkMode='local';$config.DirectCommanderAddress='';$config.NetworkAddress=''
            $Id=[guid]::NewGuid().ToString('N')
            Write-Json "$state/pending-install.json" $config
            Install-Service
            Check ($script:starts -eq 2 -and !$script:win.ContainsKey($newRule) -and !$script:hvRules.ContainsKey($newHv)) 'Local-only did not retire direct LAN rules'
            Check ($script:win.Count -eq $config.ModulePorts.Count) 'Unrelated module rules lost'
            continue
        }
        if($case -eq 'healthy'){
            Install-Service
            Check ($script:starts -eq 1 -and $script:lan -eq 1 -and $current.Status -eq 'Running') 'Valid case failed'
            Check ($script:KdFirewallChecks['Windows-8443'].states[1] -eq 'Enforced') 'Audit field missing'
            continue
        }
        if($case -eq 'unavailable'){
            Expect-Failure {Install-Service} 'Zugriff verweigert'
            Check ($script:lan -eq 0 -and $script:starts -eq 0 -and !$script:win.Count) 'Partial permissions failure'
            continue
        }
        $script:inactive='PartiallyEnforced'
        Expect-Failure {Install-Service} 'PartiallyEnforced'
        Check (!$installed.Ready -and !$script:lan -and !$script:win.Count) 'Promoted on failed rule'
        Check ($script:KdFirewallChecks['Hyper-V-8443'].states[0] -eq 'PartiallyEnforced') 'Lost firewall failure'
        if($case -eq 'unsafe'){
            Check ($current.Status -eq 'Stopped' -and !(Test-Path $marker)) 'Unsafe fallback'
            continue
        }
        Check ($current.Status -eq 'Running' -and $current.StartType -eq 'Manual' -and (Test-Path $marker)) 'Missing local service or retry evidence'
        $ui.resume_attempt=$true
        if($case -eq 'changed'){$config.ModuleAddress='10.0.83.23';Write-Json "$state/pending-install.json" $config}
        $Id=[guid]::NewGuid().ToString('N')
        $script:completed=@();$script:inactive=''
        Install-Service
        $expected=if($case -eq 'changed'){2}else{1}
        Check ($script:starts -eq $expected -and $script:stops -eq $expected) 'Service restarted on retry or stale data accepted'
        Check ($script:lan -eq 1 -and $installed.Ready -and !(Test-Path $marker) -and (Test-Path "$base/Config/setup-completed.json")) 'Retry failed'
    }
    Write-Output 'PASS Windows service simulation: actual reported pair, rollback, pending local service, retry, unsafe policy, denied write, changed config, direct WSL upgrade, foreign entries, rollback, retry and local mode'
}finally{if(Test-Path $testRoot){Remove-Item -LiteralPath $testRoot -Recurse -Force}}
