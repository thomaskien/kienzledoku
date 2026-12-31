param(
    [ValidateSet('Service','Install','Download','Start','Stop','Status','Verify','Uninstall','Features','Network')]
    [string]$Action='Install',
    [Parameter(Mandatory=$true)][string]$ConfigPath,
    [switch]$RemoveModels,
    [switch]$RemoveSettings
)
Set-StrictMode -Version 2
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'SafeLog.ps1')
Import-Module (Join-Path $PSScriptRoot 'Core.psm1') -Force
$script:InstallerVersion=Get-InstallerVersion
$script:Cfg=Read-Json $ConfigPath
Initialize-KdLogSecrets $script:Cfg
$script:KdDistro='kienzledoku-server'
if($Action -eq 'Service'){$script:KdDistro=Get-KdDistroName $script:Cfg}
$script:Root=Split-Path -Parent $PSScriptRoot
# Keep update helpers available after Install-App returns, including final cleanup.
. (Join-Path $script:Root 'windows/Update.ps1')
$script:CodeUpdate=$null
$script:Token=''
if ($script:Cfg.TokenFile -and (Test-Path -LiteralPath $script:Cfg.TokenFile)) {
    $script:Token=([IO.File]::ReadAllText($script:Cfg.TokenFile)).Trim()
}
$script:ProgressPath=Join-Path $script:Cfg.StateDirectory 'progress.json'
$script:LogPath=Join-Path $script:Cfg.StateDirectory 'installation.log'
if($Action -eq 'Service'){
    $script:LogPath=Join-Path $script:Cfg.Base 'Logs\installation.log'
    $script:ProgressPath=Join-Path $script:Cfg.Base 'Logs\progress.json'
}
[IO.Directory]::CreateDirectory($script:Cfg.StateDirectory) | Out-Null
$script:ModelOptions=Get-ModelOptions $script:Cfg
$script:Cfg | Add-Member -NotePropertyName VerifyModelFiles -NotePropertyValue $script:ModelOptions.VerifyModelFiles -Force
$script:Cfg | Add-Member -NotePropertyName CleanupModelStaging -NotePropertyValue $script:ModelOptions.CleanupModelStaging -Force
$forceModels=$Action -in @('Install','Download','Service') -and $script:ModelOptions.VerifyModelFiles -and $script:Cfg.PSObject.Properties['ForceModelVerification'] -and $script:Cfg.ForceModelVerification
Initialize-ModelVerificationCache (Join-Path $script:Cfg.StateDirectory 'model-verifications.json') -Force:$forceModels
$script:CurrentCommand='';$script:CurrentPhase='initializing';$script:CurrentPercent=0
Set-DownloadProgressHandler {param($name,$current,$total)
    $details=('{0:N1} MiB' -f ($current/1MB));if($total -gt 0){$details+=(' / {0:N1} MiB ({1:N0} %)' -f ($total/1MB),(100*$current/$total))}
    Progress 'download' ('Lade '+$name+': '+$details) $script:CurrentPercent
}
Set-ModelVerificationMode $script:ModelOptions.VerifyModelFiles {param($message) Progress 'models' $message 12}

function Log([string]$Message) {
    $Message=ConvertTo-KdLogText $Message
    $line='[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),$Message
    Add-Content -LiteralPath $script:LogPath -Value $line -Encoding UTF8
}
function Progress([string]$Phase,[string]$Message,[int]$Percent) {
    $Message=ConvertTo-KdLogText $Message
    $script:CurrentPhase=$Phase;$script:CurrentPercent=$Percent
    Log $Message
    Write-Json $script:ProgressPath @{ Phase=$Phase; Message=$Message; Percent=$Percent; Action=$Action; Finished=$false }
}
function Invoke-Native([string]$Exe,[string[]]$Arguments,[switch]$Capture,[switch]$AllowFailure,[switch]$Result,[Text.Encoding]$OutputEncoding=[Text.Encoding]::UTF8) {
    # Stream both pipes: pip/apt write progress to stderr even on success. Avoid
    # Windows PowerShell's NativeCommandError conversion, and never invoke cmd.
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$Exe;$info.Arguments=ConvertTo-NativeArguments $Arguments;$info.UseShellExecute=$false
    $info.CreateNoWindow=$true;$info.RedirectStandardOutput=$true;$info.RedirectStandardError=$true
    $info.StandardOutputEncoding=$OutputEncoding
    $info.StandardErrorEncoding=$OutputEncoding
    $process=New-Object Diagnostics.Process;$process.StartInfo=$info
    $lines=New-Object 'Collections.Generic.List[string]'
    $recent=New-Object 'Collections.Generic.Queue[string]'
    $display=$Arguments
    if($Arguments -contains '-c' -and $Arguments -contains 'python3'){
        $display=@('python3','-c','[internes Prüfprogramm]')
    }
    $command=ConvertTo-KdLogText ($Exe+' '+(ConvertTo-NativeArguments $display))
    $script:CurrentCommand=$command
    try{
        $null=$process.Start()
        if(-not $Capture -and -not $Result){Log ('Prozess '+$process.Id+': '+$command)}
        if(Get-Variable -Name Cfg -Scope Script -ErrorAction SilentlyContinue){
            Write-Json (Join-Path $script:Cfg.StateDirectory 'native-process.json') @{Command=$command;Pid=$process.Id;Phase=$script:CurrentPhase;StartedAt=(Get-Date).ToString('o')}
        }
        $stdout=$process.StandardOutput.ReadLineAsync();$stderr=$process.StandardError.ReadLineAsync()
        while($null -ne $stdout -or $null -ne $stderr){
            foreach($name in @('stdout','stderr')){
                $task=Get-Variable -Name $name -ValueOnly
                if($null -ne $task -and $task.IsCompleted){
                    $line=$task.GetAwaiter().GetResult()
                    if($null -eq $line){Set-Variable -Name $name -Value $null}
                    else{
                        if($Capture -or $Result){
                            $lines.Add($line)
                            if($line.StartsWith('MODEL_CHECK:')){Progress 'models' $line.Substring(12) 10}
                        }else{
                            $clean=ConvertTo-KdLogText $line
                            Log $clean;$recent.Enqueue($clean);if($recent.Count -gt 15){$null=$recent.Dequeue()}
                        }
                        $reader=$process.StandardOutput;if($name -eq 'stderr'){$reader=$process.StandardError}
                        Set-Variable -Name $name -Value ($reader.ReadLineAsync())
                    }
                }
            }
            Start-Sleep -Milliseconds 30
        }
        $process.WaitForExit()
        if($Result){return [pscustomobject]@{ExitCode=$process.ExitCode;Output=($lines -join "`n").Trim()}}
        if($process.ExitCode -ne 0){
            # Captured stdout can be a token or a whole configuration, even on failure.
            if($Capture){Log 'Interner Aufruf fehlgeschlagen. Vertrauliche Rückgabe ausgelassen.'}
            if($AllowFailure){return $process.ExitCode}
            $detail=('Aufruf fehlgeschlagen: {0}`r`nExitcode {1} (0x{1:X8})' -f $command,$process.ExitCode).Replace('`r`n',"`r`n")
            if($recent.Count){$detail+="`r`nLetzte Programmausgaben:`r`n"+($recent.ToArray() -join "`r`n")}
            throw $detail
        }
        if($AllowFailure){return 0}
        if($Capture){return ($lines -join "`n").Trim([char]0).Trim()}
    }finally{$process.Dispose()}
}
function Invoke-WslManagement([string[]]$Arguments,[switch]$Capture,[switch]$AllowFailure,[switch]$Result) {
    # wsl.exe management output is UTF-16LE, unlike Linux --exec output (UTF-8).
    $exe=Get-WslExecutable
    Log ('WSL-Aufruf: '+$exe+' '+(ConvertTo-NativeArguments $Arguments))
    Invoke-Native $exe $Arguments -Capture:$Capture -AllowFailure:$AllowFailure -Result:$Result -OutputEncoding ([Text.Encoding]::Unicode)
}
function Get-WslVersion($Probe) {
    if($Probe.ExitCode -ne 0){return $null}
    $first=@($Probe.Output -split '\r?\n'|Where-Object {$_.Trim()})|Select-Object -First 1
    if($first -match '(?i)WSL.*?[:：]\s*(\d+\.\d+\.\d+(?:\.\d+)?)') {return [version]$Matches[1]}
    return $null
}
function Initialize-WslFeatures {
    $restart=$false
    foreach($name in @('VirtualMachinePlatform','Microsoft-Windows-Subsystem-Linux')){
        $feature=Get-WindowsOptionalFeature -Online -FeatureName $name
        if($feature.State -eq 'Enabled'){continue}
        if($feature.State -in @('EnablePending','DisablePending')){$restart=$true;continue}
        Log ('Windows-Komponente aktivieren: '+$name)
        $result=Enable-WindowsOptionalFeature -Online -FeatureName $name -All -NoRestart
        if($result.RestartNeeded){$restart=$true}
    }
    if($restart){return 3010}
    $probe=Invoke-WslManagement @('--version') -Result
    $version=Get-WslVersion $probe
    if($version -and $version -ge [version]'2.0.0'){Log ('WSL bereits installiert: '+$version);return 0}
    $arguments=@('--install','--no-distribution','--web-download')
    if($version){$arguments=@('--update','--web-download')}
    Log ('WSL einrichten: wsl.exe '+($arguments -join ' '))
    $install=Invoke-WslManagement $arguments -Result
    Log $install.Output
    if($install.ExitCode -in @(3010,1641)){return 3010}
    # A fresh WSL bootstrap may install the package yet return -1 because no
    # distro exists. Verify the actual installed CLI; never trust success text
    # or silently swallow an unsuccessful installation.
    $probe=Invoke-WslManagement @('--version') -Result
    $version=Get-WslVersion $probe
    if($version -and $version -ge [version]'2.0.0'){
        Log ('WSL-Versionsprüfung erfolgreich: '+$version+' (Bootstrap-Exit '+$install.ExitCode+'). Eigene Ubuntu-Umgebung folgt.')
        return 0
    }
    Log $probe.Output
    throw ('WSL ist nach Installation/Aktualisierung nicht mit mindestens Version 2.0.0 nachweisbar (Exit '+$install.ExitCode+'). installation.log prüfen.')
}
function Wsl([string[]]$Arguments,[switch]$Capture) {
    Invoke-Native (Get-WslExecutable) (@('--distribution',$script:KdDistro,'--user','root','--exec')+$Arguments) -Capture:$Capture
}
function Assert-BefundwandServices {
    if(8445 -notin @($script:Cfg.ModulePorts)){return}
    if(!$script:Cfg.PSObject.Properties['BefundwandPrivateApache'] -or !$script:Cfg.BefundwandPrivateApache){return}
    # systemctl is-active succeeds if ANY of several units is active.
    $limit=(Get-Date).AddSeconds(120)
    foreach($unit in 'kienzledoku-befundwand.service','kienzledoku-befundwand-apache.service'){
        do{
            try{
                Wsl @('systemctl','is-active','--quiet',$unit)
                break
            }catch{
                if((Get-Date) -ge $limit){throw "Befundwand ist in WSL nicht bereit. Bitte den Dienst $unit prüfen."}
                Start-Sleep -Seconds 2
            }
        }while($true)
    }
}
function Wsl-Path([string]$WindowsPath) {
    $path=Wsl @('wslpath','-u',$WindowsPath) -Capture
    if (-not $path.StartsWith('/')) { throw 'Windows-Pfad konnte nicht in WSL geöffnet werden.' }
    $path
}
function Is-Admin {
    $principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Registered-Distros {
    foreach($key in @(Get-ChildItem -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss' -ErrorAction SilentlyContinue)){
        $value=Get-ItemProperty -LiteralPath $key.PSPath
        if($value.PSObject.Properties['DistributionName']){[string]$value.DistributionName}
    }
}
function Get-OwnDistroDirectory {
    $name=Get-Variable -Name KdDistro -Scope Script -ValueOnly -ErrorAction SilentlyContinue
    if(!$name){$name='kienzledoku-server'}
    foreach($key in @(Get-ChildItem -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss' -ErrorAction SilentlyContinue)){
        $value=Get-ItemProperty -LiteralPath $key.PSPath
        if($value.PSObject.Properties['DistributionName'] -and $value.DistributionName -eq $name){
            if(-not $value.PSObject.Properties['BasePath']){throw 'WSL-Datenverzeichnis kann nicht ermittelt werden.'}
            $path=[Environment]::ExpandEnvironmentVariables([string]$value.BasePath)
            if($path.StartsWith('\\?\') -or $path.StartsWith('\??\')){$path=$path.Substring(4)}
            return $path
        }
    }
    return ''
}
function Assert-InstallationSpace {
    Progress 'space' 'Zusätzlichen Platzbedarf prüfen; vorhandene geprüfte Modelle berücksichtigen.' 1
    $files=@(Get-RequiredFiles $script:Root $script:Cfg.Models $script:Cfg)
    [long]$total=($files | Measure-Object -Property bytes -Sum).Sum
    $directory=Get-OwnDistroDirectory
    $script:StorageProbe=[pscustomobject]@{AdditionalBytes=$total;ReusedBytes=0;ReusedFiles=0;RuntimeReady=$false;RequiredPaths=@($files | ForEach-Object {$_.path});FreeBytes=$null}
    $planned=(Get-Variable -Name ModelPlan -Scope Script -ErrorAction SilentlyContinue) -and $script:ModelPlan
    if($planned){$script:StorageProbe=$script:PlannedStorageProbe}
    elseif($directory){
        $source=[IO.File]::ReadAllText((Join-Path $script:Root 'windows/storage_probe.py'))
        $probeFiles=@($files | Select-Object path,bytes,sha256,git_blob_sha1)
        $request=@{Files=$probeFiles;Force=[bool]$forceModels} | ConvertTo-Json -Depth 24 -Compress
        $encoded=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($request))
        $raw=Wsl @('python3','-c',$source,$encoded) -Capture
        $line=@($raw -split '\r?\n' | Where-Object {$_.StartsWith('KIENZLEDOKU_STORAGE=')}) | Select-Object -Last 1
        if(-not $line){throw 'WSL-Platzprüfung liefert keinen gültigen Bestand. installation.log prüfen.'}
        $script:StorageProbe=$line.Substring('KIENZLEDOKU_STORAGE='.Length) | ConvertFrom-Json
    }else{$directory=Join-Path $script:Cfg.InstallDirectory 'wsl'}
    if(-not $directory){$directory=Join-Path $script:Cfg.InstallDirectory 'wsl'}
    $requirements=@(@{Path=$script:Cfg.InstallDirectory;Bytes=64MB;Reason='Assistent und Konfiguration'},
                    @{Path=$script:Cfg.StateDirectory;Bytes=128MB;Reason='Protokolle und Zwischenstände'})
    if($planned){
        $stageFiles=@($files | Where-Object {$script:ModelPlan[$_.path].Kind -eq 'pending' -and $script:ModelPlan[$_.path].Owned})
        $archiveFiles=@($files | Where-Object {$script:ModelPlan[$_.path].Kind -eq 'pending' -and -not $script:ModelPlan[$_.path].Owned})
        $stageSpace=Get-ModelTargetSpace (Get-StageDirectory) $stageFiles -Missing
        $requirements+=@{Path=$script:Cfg.InstallDirectory;Bytes=$stageSpace.AdditionalBytes;Reason='Noch benötigte lokale Zwischenkopien'}
        if($archiveFiles.Count){
            $cacheSpace=Get-ModelTargetSpace $script:Cfg.CacheDirectory $archiveFiles -Missing
            if($Action -eq 'Service' -and !$script:Cfg.KeepDownloads){
                $cacheSpace=[pscustomobject]@{AdditionalBytes=($archiveFiles|Measure-Object -Property bytes -Maximum).Maximum}
            }
            $requirements+=@{Path=$script:Cfg.CacheDirectory;Bytes=([long]$cacheSpace.AdditionalBytes+64MB);Reason='Fehlende Modelle im lokalen Archiv'}
        }
    }else{
    if(-not(Test-NetworkPath $script:Cfg.CacheDirectory)){
        $cacheSpace=Get-ModelTargetSpace $script:Cfg.CacheDirectory $files
        $requirements+=@{Path=$script:Cfg.CacheDirectory;Bytes=([long]$cacheSpace.AdditionalBytes+64MB);Reason='Fehlende Dateien und Metadaten im Modellarchiv'}
    }else{
        $stageFiles=@($files | Where-Object {$_.path -in $script:StorageProbe.RequiredPaths})
        $stageSpace=Get-ModelTargetSpace (Join-Path $script:Cfg.InstallDirectory 'models') $stageFiles
        $requirements+=@{Path=$script:Cfg.InstallDirectory;Bytes=$stageSpace.AdditionalBytes;Reason='Noch benötigte lokale Netzlaufwerk-Zwischenkopien'}
    }
    }
    [long]$reserve=35GB;if($script:StorageProbe.RuntimeReady){$reserve=5GB}
    [long]$wslNeed=[long]$script:StorageProbe.AdditionalBytes+$reserve
    $requirements+=@{Path=$directory;Bytes=$wslNeed;Reason=('WSL: fehlende Modelle und '+($reserve/1GB)+' GiB Laufzeitreserve')}
    if(-not $script:StorageProbe.RuntimeReady){$requirements+=@{Path=$script:Cfg.StateDirectory;Bytes=1GB;Reason='Ubuntu-Download und Bootstrap'}}
    $plan=@(Get-VolumeSpacePlan $requirements)
    Write-Json (Join-Path $script:Cfg.StateDirectory 'disk-space.json') @{Volumes=$plan;Wsl=$script:StorageProbe;RuntimeReserveBytes=$reserve}
    Log ('WSL-Modellbestand: '+$script:StorageProbe.ReusedFiles+' Dateien wiederverwendbar; zusätzlich '+('{0:N2}' -f ($script:StorageProbe.AdditionalBytes/1GB))+' GiB. Laufzeitreserve '+($reserve/1GB)+' GiB.')
    foreach($volume in $plan){Log ('Platz auf {0}: zusätzlich benötigt {1:N2} GiB, frei {2:N2} GiB; {3}' -f $volume.Volume,($volume.RequiredBytes/1GB),($volume.AvailableBytes/1GB),($volume.Components -join '; '))}
    Assert-VolumeSpace $plan
    if($null -ne $script:StorageProbe.FreeBytes -and [long]$script:StorageProbe.FreeBytes -lt $wslNeed){
        throw ('Zu wenig freier Platz innerhalb der WSL-Umgebung: zusätzlich benötigt {0:N2} GiB, frei {1:N2} GiB. disk-space.json prüfen.' -f ($wslNeed/1GB),($script:StorageProbe.FreeBytes/1GB))
    }
}
function Invoke-AdminProcess([string]$FilePath,[string]$Arguments) {
    # Start-Process can replace a Win32Exception with a message-only error.
    # Call the same shell elevation API through .NET to retain NativeErrorCode.
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$FilePath;$info.Arguments=$Arguments
    $info.UseShellExecute=$true;$info.Verb='runas'
    $process=New-Object Diagnostics.Process;$process.StartInfo=$info
    try{
        if(-not $process.Start()){throw 'Der administrative Prozess konnte nicht gestartet werden.'}
        $process.WaitForExit()
        return $process.ExitCode
    }finally{$process.Dispose()}
}
function Assert-AdminRetryNotCancelled {
    $path=Get-AdminRetryCancelPath $script:Cfg
    if($path -and [IO.File]::Exists($path)){
        throw [OperationCanceledException]::new('Installation vom Benutzer abgebrochen. Bereits übernommene Modelle und Zwischenkopien bleiben erhalten.')
    }
}
function Wait-AdminRetry([string]$Description,[long]$Attempt,[int]$Percent) {
    Progress 'admin_wait' ('Administrator nicht bestätigt; neuer Versuch in 30 Sekunden. Schritt: '+$Description+'. Versuch '+$Attempt+'.') $Percent
    foreach($second in 1..30){Assert-AdminRetryNotCancelled;Start-Sleep -Seconds 1}
    Assert-AdminRetryNotCancelled
}
function Elevated([string]$Operation) {
    $arguments='-NoProfile -ExecutionPolicy Bypass -File "{0}" -Action {1} -ConfigPath "{2}"' -f $PSCommandPath,$Operation,$ConfigPath
    $description='WSL-Voraussetzungen';$phase='wsl';$percent=44
    if($Operation -eq 'Network'){$description='Netzwerkfreigabe (Firewall und Portweiterleitung)';$phase='network';$percent=96}
    [long]$attempt=0
    while($true){
        Assert-AdminRetryNotCancelled;$attempt++
        $script:CurrentCommand='Windows-Administratoranforderung: '+$Operation+'; Versuch '+$attempt
        Progress 'admin_prompt' ('Windows fragt nach Administratorrechten für '+$description+' (Versuch '+$attempt+'). Die Sicherheitsabfrage auf dem Windows-Desktop bestätigen.') $percent
        try{
            $code=Invoke-AdminProcess (Join-Path $env:windir 'System32\WindowsPowerShell\v1.0\powershell.exe') $arguments
        }catch{
            $cause=$_.Exception;$unconfirmed=$false
            while($cause){
                if($cause -is [ComponentModel.Win32Exception] -and $cause.NativeErrorCode -eq 1223){$unconfirmed=$true;break}
                $cause=$cause.InnerException
            }
            if(-not $unconfirmed){throw}
            Wait-AdminRetry $description $attempt $percent
            continue
        }
        # This code belongs to the elevated helper after consent. A real
        # feature/network failure must not be mistaken for a missed prompt.
        Assert-AdminRetryNotCancelled
        if($code -notin @(0,3010)){throw "Administrativer Schritt fehlgeschlagen: $Operation (Exit $code)."}
        Progress $phase ('Administrativer Schritt abgeschlossen: '+$description+'.') $percent
        return $code
    }
}
function Ensure-Wsl {
    Progress 'wsl' 'WSL2-Voraussetzungen prüfen und bei Bedarf ergänzen.' 44
    $code=0
    if($Action -ne 'Service'){$code=Elevated 'Features'}
    if ($code -eq 3010) { throw [InvalidOperationException]::new('NEUSTART: Windows neu starten und die installierte Verknüpfung Installation fortsetzen öffnen.') }
    $registered=@(Registered-Distros)
    $runningText=''
    try{$runningText=Invoke-WslManagement @('--list','--running','--quiet') -Capture}catch{
        if($registered.Count){throw}
    }
    $running=@($runningText.Replace([string][char]0,'') -split '\r?\n' | ForEach-Object {$_.Trim()} | Where-Object {$_ -in $registered})
    $other=@($running | Where-Object { $_ -ne $script:KdDistro })
    if ($other.Count) { throw ('Andere WSL-Instanzen laufen: '+($other -join ', ')+'. Diese zuerst schließen; danach Installation fortsetzen. Das RAM-Limit gilt für alle WSL2-Instanzen dieses Benutzers.') }
    $path=Join-Path $env:USERPROFILE '.wslconfig'
    $old='';if(Test-Path -LiteralPath $path){$old=Get-Content -LiteralPath $path -Raw -Encoding UTF8}
    if($old -match '(?im)^\s*localhostForwarding\s*=\s*false\s*(?:#.*)?$'){
        throw 'Die vorhandene .wslconfig deaktiviert localhostForwarding. Für die Windows-Anbindung muss dieser Wert auf true gesetzt werden. Bestehende Einstellungen werden nicht still überschrieben.'
    }
    if($Action -eq 'Service' -and !$script:Cfg.Commander){
        $new="[wsl2]`r`nmemory=$($script:Cfg.WslRamGiB)GB`r`n"
    }else{$new=Set-WslMemoryText $old $script:Cfg.WslRamGiB}

    $mirrored=$Action -eq 'Service' -and ($script:Cfg.ModulePorts.Count -or
        ($script:Cfg.PSObject.Properties['DirectCommanderAddress'] -and $script:Cfg.DirectCommanderAddress))
    if($mirrored -and $new -notmatch '(?im)^\s*networkingMode\s*=\s*mirrored'){
        $new=$new -replace '(?im)^\s*networkingMode\s*=.*$', ''
        $new=$new -replace '(?im)^\[wsl2\]', "[wsl2]`r`nnetworkingMode=mirrored"
    }
    if($mirrored -and $new -notmatch '(?im)^\s*hostAddressLoopback\s*=\s*true'){
        if($new -notmatch '(?im)^\[experimental\]'){$new+="`r`n[experimental]`r`n"}
        $new=($new -replace '(?im)^\s*hostAddressLoopback\s*=.*$', '') -replace '(?im)^\[experimental\]', "[experimental]`r`nhostAddressLoopback=true"
    }
    if ($old -ne $new) {
        if(Test-Path -LiteralPath $path){Copy-Item -LiteralPath $path -Destination ($path+'.kienzledoku-'+(Get-Date -Format 'yyyyMMddHHmmss')+'.bak')}
        [IO.File]::WriteAllText($path,$new,(New-Object Text.UTF8Encoding($false)))
        # No unrelated running instances exist; restart the utility VM to apply memory.
        if($Action -eq 'Service'){if($running.Count){Invoke-WslManagement @('--terminate',$script:KdDistro)}}else{Invoke-WslManagement @('--shutdown')}
    }
    $names=@(Registered-Distros)
    $distroPath=Join-Path $script:Cfg.InstallDirectory 'wsl'
    if($Action -eq 'Service'){$distroPath=Get-KdWslDirectory $script:Cfg.Base $script:Cfg}
    if ($script:KdDistro -notin $names) {
        if($Action -eq 'Service' -and (!$script:Cfg.PSObject.Properties['DiskPlan221'] -or $script:Cfg.DiskPlan221 -ne 'new' -or
           (Test-Path -LiteralPath (Join-Path $distroPath 'ext4.vhdx')))){
            throw 'Die erwartete Dienstregistrierung fehlt. Keine leere Ersatzinstallation.'
        }
        Progress 'wsl' 'Eigene Ubuntu-24.04-Umgebung herunterladen und prüfen.' 48
        $ubuntu=Read-Json (Join-Path $script:Root 'ubuntu.json')
        $url=$ubuntu.url
        $archive=Join-Path $script:Cfg.StateDirectory 'ubuntu-24.04.5.wsl'
        $sha=$ubuntu.sha256
        if (-not (Test-Path -LiteralPath $archive) -or (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ine $sha) {
            Get-Download $url $archive
            if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ine $sha) { throw 'Ubuntu-Prüfsumme stimmt nicht.' }
        }
        Invoke-WslManagement @('--import',$script:KdDistro,$distroPath,$archive,'--version','2')
        Wsl @('mkdir','-p','/etc/kienzledoku-server')
        Wsl @('touch','/etc/kienzledoku-server/windows-installer-owned')
    } else {
        $null=Wsl @('test','-f','/etc/kienzledoku-server/windows-installer-owned') -Capture
    }
    $wslConf="[boot]`nsystemd=true`n[user]`ndefault=root`n"
    $temporary=Join-Path $script:Cfg.StateDirectory 'wsl.conf'
    [IO.File]::WriteAllText($temporary,$wslConf,(New-Object Text.UTF8Encoding($false)))
    Wsl @('cp',(Wsl-Path $temporary),'/etc/wsl.conf')
    Invoke-WslManagement @('--terminate',$script:KdDistro)
    Wsl @('true')
    $kernel=Wsl @('uname','-r') -Capture
    if ($kernel -notmatch 'WSL2|microsoft-standard') { throw 'Die eigene Instanz läuft nicht unter WSL2.' }
    $pid1=Wsl @('cat','/proc/1/comm') -Capture
    if ($pid1.Trim() -ne 'systemd') { throw 'systemd startet nicht. WSL aktualisieren und fortsetzen.' }
}
function Ensure-ModelFiles {
    if($Action -eq 'Install'){Ensure-InstallModels;return}
    Progress 'models' 'Modellarchiv für den reinen Download vorbereiten.' 3
    $hfChecked=$false
    $files=@(Get-RequiredFiles $script:Root $script:Cfg.Models $script:Cfg)
    $groups=Get-ModelSourceGroups
    $sources=@((Get-StageDirectory))+$groups.Local+$groups.Remote
    $cacheSpace=Get-ModelTargetSpace $script:Cfg.CacheDirectory $files
    [long]$needed=$cacheSpace.AdditionalBytes
    $driveRoot=[IO.Path]::GetPathRoot($script:Cfg.CacheDirectory)
    if ($driveRoot -notlike '\\*') {
        $free=(New-Object IO.DriveInfo($driveRoot)).AvailableFreeSpace
        if($free -lt $needed+64MB){throw ('Zu wenig freier Speicher im Modell-Downloadverzeichnis: zusätzlich benötigt {0:N2} GiB einschließlich Metadatenreserve, frei {1:N2} GiB.' -f (($needed+64MB)/1GB),($free/1GB))}
    }
    $index=0
    foreach($file in $files){
        $index++
        Progress 'models' ("Prüfe/übernehme $($file.path) ($index/$($files.Count)).") (4+[int](36*$index/$files.Count))
        $dest=Get-ContainedPath $script:Cfg.CacheDirectory $file.path
        $hits=(Get-ModelVerificationStats).Reused
        if(Test-ModelFile $dest $file -Full){
            if((Get-ModelVerificationStats).Reused -gt $hits){Log ('Bereits geprüft, unverändert: '+$file.path)}
            continue
        }
        $source=Find-ModelFile $sources $file -Full
        [IO.Directory]::CreateDirectory((Split-Path -Parent $dest)) | Out-Null
        if($source){
            Remove-ModelVerification ($dest+'.part')
            Copy-Item -LiteralPath $source -Destination ($dest+'.part') -Force
            if(-not(Test-ModelFile ($dest+'.part') $file -Full)){throw 'Kopierte Datei stimmt nicht: '+$file.path}
            Move-VerifiedModelFile ($dest+'.part') $dest $file
        }else{
            if($file.PSObject.Properties['gated'] -and $file.gated -and -not $hfChecked){Test-HfAccess $script:Token $script:Root;$hfChecked=$true}
            Progress 'models' ('Lade '+$file.path+'. Vorhandene .part-Dateien werden fortgesetzt.') (4+[int](36*$index/$files.Count))
            Get-Download $file.url $dest $script:Token $file.bytes
            if(-not(Test-ModelFile $dest $file -Full)){
                Move-Item -LiteralPath $dest -Destination ($dest+'.ungueltig-'+(Get-Date -Format 'yyyyMMddHHmmss')) -Force
                throw 'Download-Prüfsumme stimmt nicht: '+$file.path
            }
        }
    }
    Write-Json (Join-Path $script:Cfg.CacheDirectory 'verified-manifest.json') @{ Version=$script:InstallerVersion; Models=$script:Cfg.Models; Files=$files; ChecksumsVerified=$script:ModelOptions.VerifyModelFiles; VerifiedAt=$(if($script:ModelOptions.VerifyModelFiles){(Get-Date).ToString('o')}else{$null}) }
}
function Install-App {
    $app=Join-Path $script:Cfg.InstallDirectory 'app'
    if([IO.Path]::GetFullPath($app) -ne [IO.Path]::GetFullPath($script:Root)){
        $script:CodeUpdate=Start-CodeUpdate $script:Root $app 'VERSION' @('windows','VERSION','models.json','audio-files.json','audio-turbo-files.json','ubuntu.json','linux-payload.tar','README.txt')
    } else {Assert-CodeInventory $app}
    $installedConfig=Join-Path $script:Cfg.InstallDirectory 'config.json'
    Write-Json $installedConfig $script:Cfg
    Set-PrivateFile $installedConfig
    $shell=New-Object -ComObject WScript.Shell
    $folder=Join-Path ([Environment]::GetFolderPath('Programs')) 'kienzledoku Server'
    [IO.Directory]::CreateDirectory($folder) | Out-Null
    foreach($item in @(@('Server starten','Start'),@('Server stoppen','Stop'),@('Serverstatus','Status'),@('Server prüfen','Verify'),@('Server deinstallieren','Uninstall'))){
        $link=$shell.CreateShortcut((Join-Path $folder ($item[0]+'.lnk')))
        $link.TargetPath=Join-Path $env:windir 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $link.Arguments='-NoProfile -ExecutionPolicy Bypass -File "{0}" -Action {1} -ConfigPath "{2}"' -f (Join-Path $app 'windows\Control.ps1'),$item[1],$installedConfig
        $link.WorkingDirectory=$app;$link.Save()
    }
    $link=$shell.CreateShortcut((Join-Path $folder 'Installation fortsetzen.lnk'))
    $link.TargetPath=Join-Path $env:windir 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $link.Arguments='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -STA -File "{0}" -ResumeConfig "{1}"' -f (Join-Path $app 'windows\Wizard.ps1'),$installedConfig
    $link.WorkingDirectory=$app;$link.Save()
    $reg='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\kienzledoku-server'
    $null=New-Item -Path $reg -Force
    $uninstall='"{0}" -NoProfile -ExecutionPolicy Bypass -File "{1}" -Action Uninstall -ConfigPath "{2}"' -f (Join-Path $env:windir 'System32\WindowsPowerShell\v1.0\powershell.exe'),(Join-Path $app 'windows\Control.ps1'),$installedConfig
    foreach($pair in @(@('DisplayName','kienzledoku Server Installer'),@('DisplayVersion',$script:InstallerVersion),@('Publisher','kienzledoku'),@('InstallLocation',$script:Cfg.InstallDirectory),@('UninstallString',$uninstall))){Set-ItemProperty -Path $reg -Name $pair[0] -Value $pair[1]}
    foreach($name in @('NoModify','NoRepair')){Set-ItemProperty -Path $reg -Name $name -Type DWord -Value 1}
}
. (Join-Path $PSScriptRoot 'CommanderNetwork.ps1')
function Set-ServerNetwork {
    if(-not(Is-Admin)){throw 'Administratorrechte fehlen. Netzwerkfreigabe im erhöhten Installationsschritt ausführen.'}
    $state=Join-Path $script:Cfg.StateDirectory 'network-owned.json'
    $previous=if(Test-Path -LiteralPath $state){Read-Json $state}
    $lan=$script:Cfg.NetworkMode -eq 'lan' -and !$script:Cfg.NetworkRemove
    $address=''
    $reuse=$false
    $repair=$script:Cfg.PSObject.Properties['RepairForward'] -and $script:Cfg.RepairForward -eq $true
    if($previous -and (!$previous.PSObject.Properties['Port'] -or $previous.Port -ne 8185)){
        throw 'Die bisherige Portweiterleitung lässt sich KienzleDoku nicht eindeutig zuordnen.'
    }
    if($lan){
        $ip=[Net.IPAddress]::Parse($script:Cfg.NetworkAddress)
        if($ip.AddressFamily -ne 'InterNetwork' -or [Net.IPAddress]::IsLoopback($ip) -or $ip.ToString() -eq '0.0.0.0'){throw 'Konkrete lokale IPv4-Adresse erforderlich.'}
        $address=$ip.ToString()
        if(!(Get-NetIPAddress -AddressFamily IPv4 -IPAddress $address -ErrorAction SilentlyContinue)){throw 'Ausgewählte Netzwerk-IP ist auf diesem Rechner nicht vorhanden.'}
        Start-Service iphlpsvc
        $kind=Get-KdForward $address
        $reuse=$previous -and $previous.Address -eq $address -and $kind -eq 'local'
        if(!$reuse -and ($kind -ne 'none' -or (Test-KdListener $address))){throw 'Port 8185 ist auf der ausgewählten Netzwerkadresse bereits belegt. Bestehenden Dienst prüfen.'}
    }
    $name='kienzledoku-server-8185'
    $rule=@(Get-NetFirewallRule -PolicyStore PersistentStore -ErrorAction Stop | Where-Object {$_ -and $_.Name -eq $name})
    if($rule.Count -and ($rule.Count -ne 1 -or $rule[0].DisplayName -ne 'kienzledoku Server (8185)' -or !$previous)){
        throw 'Firewall für TCP 8185 enthält eine nicht eindeutig zugeordnete Regel. Bitte prüfen.'
    }
    if($repair){
        if(!$lan -or !$reuse -or $rule.Count -ne 1){
            throw 'Die LAN-Zuordnung hat sich geändert. Nur eine eigene Weiterleitung darf repariert werden.'
        }
        Log 'Weiterleitung auf TCP 8185 ohne Antwort. Eigenen Eintrag einmal neu anlegen.'
        # Keep the ownership marker until add succeeds, including across an interrupted retry.
        Remove-KdForward $address
        $reuse=$false
    }elseif($previous -and !$reuse){
        Remove-KdForward $previous.Address
    }
    if(!$lan){
        if($rule.Count){Remove-NetFirewallRule -Name $name -PolicyStore PersistentStore -Confirm:$false -ErrorAction Stop}
        if($previous){Remove-Item -LiteralPath $state -Force}
        return
    }
    if(!$reuse){
        if((Get-KdForward $address) -ne 'none' -or (Test-KdListener $address)){
            throw 'Port 8185 wurde inzwischen belegt. Fremde Dienste und Weiterleitungen bleiben erhalten.'
        }
        Invoke-KdNetsh @('interface','portproxy','add','v4tov4',('listenaddress='+$address),'listenport=8185','connectaddress=127.0.0.1','connectport=8185')
    }
    Write-Json $state @{Address=$address;Port=8185;FirewallProfile='Any'}
    Invoke-KdWait {
        if((Get-KdForward $address) -ne 'local'){throw 'Die Weiterleitung auf 127.0.0.1:8185 fehlt.'}
    } 'netsh portproxy TCP 8185' 15
    $settings=@{Name=$name;Direction='Inbound';Action='Allow';Enabled='True';Protocol='TCP';LocalPort=8185;LocalAddress=$address;RemoteAddress='LocalSubnet';Profile='Any';ErrorAction='Stop'}
    if($rule.Count){Set-NetFirewallRule @settings -PolicyStore PersistentStore}
    else{$null=New-NetFirewallRule @settings -DisplayName 'kienzledoku Server (8185)'}
    Invoke-KdWait {
        $active=Get-NetFirewallRule -Name $name -PolicyStore ActiveStore -ErrorAction Stop
        if(!$active -or [string]$active.Enabled -ne 'True' -or [string]$active.Profile -ne 'Any' -or [string]$active.Action -ne 'Allow' -or [string]$active.Direction -ne 'Inbound'){
            throw 'Die Server-Firewallregel ist nicht mit allen Netzwerkprofilen aktiv. Windows-Firewallrichtlinien prüfen.'
        }
    } 'Firewallregel TCP 8185' 15
    Log ('Firewallregel aktiv: '+$address+':8185; TCP; lokales Subnetz; alle Netzwerkprofile. Windows-Netzwerkprofil unverändert.')
}
function Configure-Network {
    $owned=Test-Path -LiteralPath (Join-Path $script:Cfg.StateDirectory 'network-owned.json')
    $rule=Get-NetFirewallRule -Name 'kienzledoku-server-8185' -ErrorAction SilentlyContinue
    if($script:Cfg.NetworkMode -eq 'local' -and -not $owned -and -not $rule){return}
    $null=Elevated 'Network'
    if($script:Cfg.NetworkMode -eq 'lan'){
        $address=$script:Cfg.NetworkAddress
        Log ('Netzwerk-Endpunkt: http://'+$address+':8185')
    }
}
function Configure-Autostart {
    # HKCU Run needs no administrator credentials and starts in the same account
    # that owns the WSL distribution, after that user's Windows logon.
    $path='HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $null=New-Item -Path $path -Force
    if($script:Cfg.Autostart){
        $control=Join-Path $script:Cfg.InstallDirectory 'app\windows\Control.ps1'
        $config=Join-Path $script:Cfg.InstallDirectory 'config.json'
        $command='"{0}" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{1}" -Action Start -ConfigPath "{2}" -Quiet' -f (Join-Path $env:windir 'System32\WindowsPowerShell\v1.0\powershell.exe'),$control,$config
        Set-ItemProperty -Path $path -Name 'kienzledoku Server' -Value $command
    }else{
        Remove-ItemProperty -Path $path -Name 'kienzledoku Server' -ErrorAction SilentlyContinue
    }
}
function Ensure-KeepAlive {
    $marker='/opt/kienzledoku-server/installer/keep_alive.py'
    $existing=@(Get-CimInstance Win32_Process -Filter "Name = 'wsl.exe'" -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -and $_.CommandLine.Contains($marker) -and $_.CommandLine.Contains('kienzledoku-server')
    })
    if(-not $existing.Count){
        $arguments='--distribution kienzledoku-server --user root --exec python3 '+$marker
        $null=Start-Process -FilePath (Get-WslExecutable) -ArgumentList $arguments -WindowStyle Hidden -PassThru
    }
}
function Assert-WindowsEndpoint([string]$Address,[string]$Token) {
    $role=if($script:Cfg.PSObject.Properties['ServerRole']){[string]$script:Cfg.ServerRole}else{'full'}
    $dir=if($Action -eq 'Service'){Join-Path $script:Cfg.Base 'Logs'}else{''}
    Assert-KdCommander $Address $Token $role $dir
    Log ('Windows-Endpunkt lokal geprüft: '+$Address+':8185 (Aufruf vom Serverrechner).')
}

. (Join-Path $PSScriptRoot 'Models.ps1')
function Start-KdWslCommander {
    $cmd=@('python3','/opt/kienzledoku-server/installer/control.py','start')
    if($script:Cfg.PSObject.Properties['DirectCommanderAddress'] -and $script:Cfg.DirectCommanderAddress){
        $cmd+=@('--wsl-lan',[string]$script:Cfg.DirectCommanderAddress)
    }
    Wsl $cmd
}
function Resume-KdCommander {
    # Never infer a successful installation from progress text. Bind the step to
    # the exact payload, configuration, local access files and validated models.
    $path=Join-Path $script:Cfg.StateDirectory 'commander-step.json'
    $ids=@((Get-FileHash -LiteralPath (Join-Path $script:Root 'linux-payload.tar')).Hash)
    foreach($field in 'CommanderTokenFile','RemoteLlmTokenFile','RemoteDiarTokenFile'){
        $p=$script:Cfg.$field
        if($p -and (Test-Path -LiteralPath $p)){$ids+=@((Get-FileHash -LiteralPath $p).Hash)}
    }
    $signature=Get-KdSettingsHash $script:Cfg (Get-KdDigest $ids)
    $step='install'
    if($script:Cfg.ResumeSetup -and !$forceModels -and $script:StorageProbe.Validated -and
       !$script:StorageProbe.RequiredPaths.Count -and (Test-Path -LiteralPath $path)){
        try{
            $m=Read-Json $path
            if($m.Key -eq $signature -and $m.Step -in @('start','verify','local')){
                $check="import sys;sys.path.insert(0,'/opt/kienzledoku-server/installer');from managed_update import verify;from pathlib import Path;verify(Path('/opt/kienzledoku-server/installer'));verify(Path('/opt/kienzledoku-server/runtime'))"
                Wsl @('python3','-I','-B','-c',$check)
                $step=$m.Step
            }
        }catch{Log 'Serverzustand geändert. Installation erneut prüfen.'}
    }
    if($step -eq 'install'){
        Write-Json $path @{Key=$signature;Step='install'}
        Assert-InstallationSpace
        Ensure-InstallModels
        Set-LinuxModelSources
        Install-LinuxServer -InstallOnly
        Write-Json $path @{Key=$signature;Step='start'}
    }
    Progress 'start' 'Commander starten und erneut prüfen.' 87
    try{Start-KdWslCommander}
    catch{Write-Json $path @{Key=$signature;Step='install'};throw}
    if($script:Cfg.Verify -and $step -ne 'local'){
        Write-Json $path @{Key=$signature;Step='verify'}
        Progress 'verify' 'Synthetische Audiokette und ausgewählte Modelle prüfen.' 91
        Wsl @('python3','/opt/kienzledoku-server/installer/control.py','verify')
    }
    Write-Json $path @{Key=$signature;Step='local'}
    Progress 'network' 'Commander auf diesem Rechner prüfen.' 95
    $token=Wsl @('python3','/opt/kienzledoku-server/installer/control.py','token') -Capture
    Assert-WindowsEndpoint '127.0.0.1' $token
    $clientFile=Join-Path $script:Cfg.StateDirectory 'client.token'
    [IO.File]::WriteAllText($clientFile,$token,(New-Object Text.UTF8Encoding($false)))
    Set-PrivateFile $clientFile
}
function Install-LinuxServer([switch]$InstallOnly) {
            $linuxConfig=Join-Path $script:Cfg.StateDirectory 'linux-install.json'
            if($script:Cfg.PSObject.Properties['RemoteLlmTokenFile'] -and $script:Cfg.RemoteLlmTokenFile){$script:Cfg | Add-Member -Force -NotePropertyName LinuxRemoteTokenFile -NotePropertyValue (Wsl-Path $script:Cfg.RemoteLlmTokenFile)}
            if($script:Cfg.PSObject.Properties['RemoteDiarTokenFile'] -and $script:Cfg.RemoteDiarTokenFile){$script:Cfg | Add-Member -Force -NotePropertyName LinuxRemoteDiarTokenFile -NotePropertyValue (Wsl-Path $script:Cfg.RemoteDiarTokenFile)}
            if($script:Cfg.PSObject.Properties['CommanderTokenFile'] -and $script:Cfg.CommanderTokenFile){$script:Cfg | Add-Member -Force -NotePropertyName LinuxCommanderTokenFile -NotePropertyValue (Wsl-Path $script:Cfg.CommanderTokenFile)}
            Write-Json $linuxConfig $script:Cfg
            Progress 'server' 'Serverlaufzeiten und Modelle in der eigenen WSL-Umgebung installieren. Dieser Schritt kann länger dauern.' 58
            Wsl @('mkdir','-p','/opt/kienzledoku-server')
            $linuxStage=(Wsl @('mktemp','-d','/tmp/kienzledoku-installer-XXXXXXXX') -Capture).Trim()
            try {
                Wsl @('tar','-xf',(Wsl-Path (Join-Path $script:Root 'linux-payload.tar')),'-C',$linuxStage)
                Wsl @('python3',($linuxStage+'/managed_update.py'),$linuxStage,'/opt/kienzledoku-server/installer','install_server.py')
            } finally {if($linuxStage -match '^/tmp/kienzledoku-installer-[A-Za-z0-9]+$'){Wsl @('rm','-rf','--',$linuxStage)}}
            Wsl @('python3','/opt/kienzledoku-server/installer/install_server.py','--config',(Wsl-Path $linuxConfig))
            if($InstallOnly){return}
            Progress 'start' 'Server starten und Bereitschaft prüfen.' 87
            Wsl @('python3','/opt/kienzledoku-server/installer/control.py','start')
            if($Action -ne 'Service'){Ensure-KeepAlive}
            if($script:Cfg.Verify){
                Progress 'verify' 'Synthetische Audiokette und ausgewählte Modelle prüfen.' 91
                Wsl @('python3','/opt/kienzledoku-server/installer/control.py','verify')
            }
            Progress 'network' 'Netzwerkfreigabe einrichten. Die folgende Windows-Administratorabfrage bestätigen.' 96
            if($Action -ne 'Service'){Configure-Network;Configure-Autostart}
            # Secret output is captured directly to a protected local file, never logged.
            $token=Wsl @('python3','/opt/kienzledoku-server/installer/control.py','token') -Capture
            Assert-WindowsEndpoint '127.0.0.1' $token
            if($Action -ne 'Service' -and $script:Cfg.NetworkMode -eq 'lan'){Assert-WindowsEndpoint $script:Cfg.NetworkAddress $token}
            $clientFile=Join-Path $script:Cfg.StateDirectory 'client.token'
            [IO.File]::WriteAllText($clientFile,$token,(New-Object Text.UTF8Encoding($false)));Set-PrivateFile $clientFile
}
if($Action -eq 'Service'){return}
$operationMutex=$null;$operationHeld=$false
try {
    if($env:OS -ne 'Windows_NT'){throw 'Windows 11 x64 erforderlich.'}
    Log ('Installer '+$script:InstallerVersion+'; Aktion '+$Action+'; 64-Bit-Prozess='+[Environment]::Is64BitProcess)
    if($Action -notin @('Features','Network')){
        $operationMutex=New-Object Threading.Mutex($false,'Local\kienzledoku-server-operation')
        try{$operationHeld=$operationMutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$operationHeld=$true}
        if(-not $operationHeld){throw 'Ein anderer Installations- oder Servervorgang läuft bereits.'}
        $cancelPath=Get-AdminRetryCancelPath $script:Cfg
        if($cancelPath){Remove-Item -LiteralPath $cancelPath -Force -ErrorAction SilentlyContinue}
    }
    if($Action -eq 'Features'){
        if(-not(Is-Admin)){throw 'Administratorrechte fehlen.'}
        $featureCode=Initialize-WslFeatures
        exit $featureCode
    }
    if($Action -eq 'Network'){
        Set-ServerNetwork
        exit 0
    }
    if($Action -in @('Download','Install')){
        $script:Cfg.Version=$script:InstallerVersion
        if($Action -eq 'Install'){
            $hw=Get-Hardware
            if($hw.Build -lt 22000 -or $hw.Architecture -ne 'AMD64'){throw 'Windows 11 x64 erforderlich.'}
            if(($hw.RamBytes/1GB)-$script:Cfg.WslRamGiB -lt 3.5){throw 'Mindestens etwa 4 GiB müssen für Windows eingeplant bleiben. Kleinere WSL-Stufe wählen.'}
            $assigned=$null -ne $script:Cfg.PSObject.Properties['GpuUuids']
            if($assigned){
                $gpu=Resolve-AssignedGpus $script:Cfg $hw
                $script:Cfg.GpuIndex=if($gpu){$gpu.Index}else{0}
            }else{
                $gpu=$hw.Gpus | Where-Object {$_.Index -eq $script:Cfg.GpuIndex}
                if(!$gpu){throw 'Ausgewählte NVIDIA-GPU fehlt. Windows-Treiber installieren.'}
            }
            $vram=if($gpu){$gpu.VramMiB}else{0}
            $parallelModel='';if($script:Cfg.PSObject.Properties['ParallelModel']){$parallelModel=[string]$script:Cfg.ParallelModel}
            $script:Cfg.Profiles=Get-ProfilePlan (Get-Catalog $script:Root) $script:Cfg.Models $script:Cfg.DefaultModel $script:Cfg.Mode $vram $script:Cfg.WslRamGiB $script:Cfg.AudioCache $parallelModel -AdvisoryVram:$assigned
            if(Test-NetworkPath $script:Cfg.InstallDirectory){throw 'Die aktive WSL-Umgebung benötigt ein lokales Laufwerk.'}
            Initialize-ModelPlan
            $script:PlannedStorageProbe=$script:StorageProbe
            Assert-InstallationSpace
            Install-App
        }
        Ensure-ModelFiles
        if($Action -eq 'Install'){
            Ensure-Wsl
            Set-LinuxModelSources
            Install-LinuxServer
            if(-not $script:Cfg.StartAfterInstall){Wsl @('python3','/opt/kienzledoku-server/installer/control.py','stop')}
            Write-Json (Join-Path $script:Cfg.InstallDirectory 'config.json') $script:Cfg
            Set-PrivateFile (Join-Path $script:Cfg.InstallDirectory 'config.json')
            Complete-ModelStaging
            Complete-CodeUpdate $script:CodeUpdate
            if(-not $script:Cfg.StartAfterInstall){Invoke-WslManagement @('--terminate','kienzledoku-server')}
        }
    }elseif($Action -eq 'Uninstall'){
        if($RemoveModels){Wsl @('python3','/opt/kienzledoku-server/installer/control.py','remove-models')}
        else{Wsl @('python3','/opt/kienzledoku-server/installer/control.py','stop')}
        $script:Cfg | Add-Member -NotePropertyName NetworkRemove -NotePropertyValue $true -Force
        Write-Json $ConfigPath $script:Cfg
        Configure-Network
        Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'kienzledoku Server' -ErrorAction SilentlyContinue
        Invoke-WslManagement @('--terminate','kienzledoku-server')
        if($RemoveSettings -and -not $RemoveModels){
            Wsl @('python3','-c','from pathlib import Path; import shutil; shutil.rmtree("/etc/kienzledoku-server",ignore_errors=True); Path("/var/lib/kienzledoku-server/windows-config.json").unlink(missing_ok=True)')
            Invoke-WslManagement @('--terminate','kienzledoku-server')
        }
        if($RemoveModels){Invoke-WslManagement @('--unregister','kienzledoku-server')}
        Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('Programs')) 'kienzledoku Server') -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\kienzledoku-server' -Recurse -Force -ErrorAction SilentlyContinue
        if($RemoveSettings){
            foreach($name in @('config.json','client.token')){
                $folder=if($name -eq 'config.json'){$script:Cfg.InstallDirectory}else{$script:Cfg.StateDirectory}
                Remove-Item -LiteralPath (Join-Path $folder $name) -Force -ErrorAction SilentlyContinue
            }
            foreach($name in @('TokenFile','HuggingFaceTokenFile','RemoteLlmTokenFile','RemoteDiarTokenFile','CommanderTokenFile')){
                # Only remove known token files inside this installer's own state directory.
                $property=$script:Cfg.PSObject.Properties[$name]
                if($property -and $property.Value -and ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($property.Value)) -eq [IO.Path]::GetFullPath($script:Cfg.StateDirectory))){Remove-Item -LiteralPath $property.Value -Force -ErrorAction SilentlyContinue}
            }
        }
        Log 'Server deaktiviert. WSL/Modelle bleiben bei gewähltem Behalten erhalten; Downloadquellen wurden nicht gelöscht.'
    }else{
        if($Action -eq 'Status'){
            $statusText=Wsl @('python3','/opt/kienzledoku-server/installer/control.py','status') -Capture
            Log $statusText
        }elseif($Action -eq 'Verify'){
            $wasRunning=(Wsl @('python3','/opt/kienzledoku-server/installer/control.py','state') -Capture | ConvertFrom-Json).active
            try{
                if(-not $wasRunning){Wsl @('python3','/opt/kienzledoku-server/installer/control.py','start');Ensure-KeepAlive}
                Wsl @('python3','/opt/kienzledoku-server/installer/control.py','verify')
            }finally{
                if(-not $wasRunning){
                    Wsl @('python3','/opt/kienzledoku-server/installer/control.py','stop')
                    Invoke-WslManagement @('--terminate','kienzledoku-server')
                }
            }
        }else{Wsl @('python3','/opt/kienzledoku-server/installer/control.py',$Action.ToLowerInvariant())}
        if($Action -eq 'Start'){
            Ensure-KeepAlive
            $token=Wsl @('python3','/opt/kienzledoku-server/installer/control.py','token') -Capture
            Assert-WindowsEndpoint '127.0.0.1' $token
        }
        if($Action -eq 'Stop'){Invoke-WslManagement @('--terminate','kienzledoku-server')}
    }
    $resultMessage='Vorgang erfolgreich abgeschlossen.'
    if($Action -eq 'Status'){$resultMessage=$statusText}
    if($Action -in @('Install','Download') -and -not $script:ModelOptions.VerifyModelFiles){$resultMessage+=' Modell-Prüfsummenprüfung deaktiviert; nur Dateigrößen kontrolliert.'}
    Write-Json $script:ProgressPath @{Phase='complete';Message=$resultMessage;Percent=100;Action=$Action;Finished=$true;Success=$true}
    exit 0
}catch{
    $message=$_.Exception.Message
    $message=ConvertTo-KdLogText $message
    if($message.StartsWith('NEUSTART:')){
        Log $message
        Write-Json $script:ProgressPath @{Phase='restart';Message=$message;Percent=44;Action=$Action;Finished=$true;Success=$false;RestartRequired=$true}
        exit 3010
    }
    Log ('Fehlerkennung: '+$_.FullyQualifiedErrorId)
    Log ('Installationsphase: '+$script:CurrentPhase)
    if($script:CurrentCommand){Log ('Letzter Prozessaufruf: '+$script:CurrentCommand)}
    Log ('Ausnahmetyp: '+$_.Exception.GetType().FullName)
    if($_.ScriptStackTrace){Log ('Aufrufstelle: '+$_.ScriptStackTrace)}
    Log $message
    Write-Json $script:ProgressPath @{Phase='error';Message=$message;Percent=0;Action=$Action;Finished=$true;Success=$false;RestartRequired=$false}
    exit 1
}finally{
    if($operationHeld){$operationMutex.ReleaseMutex()}
    if($operationMutex){$operationMutex.Dispose()}
}
