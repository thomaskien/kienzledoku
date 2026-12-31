# Windows 2.2.1: desktop, elevated setup and SCM each inspect their own context.
# Only elevated setup writes the migration journal and the per-attempt permit in HKLM.
function Get-KdDiskPath($Distro) {
    $dir=([string]$Distro.BasePath).TrimEnd('\')
    if($dir.StartsWith('\\?\') -or $dir.StartsWith('\??\')){$dir=$dir.Substring(4)}
    if($dir -notmatch '^[A-Za-z]:\\' -or $dir.Substring(2) -match '[:%*?]' -or
       $dir -ne [IO.Path]::GetFullPath($dir)){throw 'WSL-Pfad ist nicht eindeutig. Beide Datenträger bleiben erhalten.'}
    $name='ext4.vhdx'
    if($Distro.PSObject.Properties['VhdFileName'] -and $Distro.VhdFileName){$name=$Distro.VhdFileName}
    if($name -ne 'ext4.vhdx'){throw 'Abweichender WSL-Datenträger. Zuordnung prüfen.'}
    return [IO.Path]::Combine($dir,$name)
}
function Assert-KdRegistrationPath($Expected,$Path){
    if($Expected -and $Expected -ne $Path){throw 'WSL-Registrierung verweist auf einen anderen Datenträger. Keine Änderung.'}
}
function Get-KdRegistration([string]$Expected='', [string]$UserSid='', [string]$DistroName='kienzledoku-server') {
    $hive='HKCU:'
    if($UserSid){
        if($UserSid -notmatch '^S-1-(5-21|12-1)-([0-9]+-){3}[0-9]+$'){throw 'Benutzerkonto nicht eindeutig.'}
        $hive="Registry::HKEY_USERS\$UserSid"
    }
    $key="$hive\Software\Microsoft\Windows\CurrentVersion\Lxss"
    $found=$null
    if(Test-Path -LiteralPath $key -ErrorAction Stop){
        foreach($item in Get-ChildItem -LiteralPath $key -ErrorAction Stop){
            $d=Get-ItemProperty -LiteralPath $item.PSPath -ErrorAction Stop
            if(!$d.PSObject.Properties['DistributionName']){continue}
            if($d.DistributionName -ne $DistroName){
                if($Expected -and $d.PSObject.Properties['BasePath']){
                    $dir=([string]$d.BasePath).TrimEnd('\')
                    if($dir.StartsWith('\\?\') -or $dir.StartsWith('\??\')){$dir=$dir.Substring(4)}
                    if($dir -eq [IO.Path]::GetDirectoryName($Expected)){throw 'Eine andere WSL-Registrierung verwendet das Ziel.'}
                }
                continue
            }
            if($found -or !$d.PSObject.Properties['BasePath'] -or ($d.PSObject.Properties['Version'] -and $d.Version -ne 2)){
                throw 'Keine eindeutige WSL2-Registrierung für KienzleDoku.'
            }
            $path=Get-KdDiskPath $d
            Assert-KdRegistrationPath $Expected $path
            $found=[pscustomobject]@{Disk=$path;Key=[string]$item.PSChildName}
        }
    }
    return $found
}
function Test-KdManaged($Machine) {
    if(!$Machine){return $false}
    if(($Machine.PSObject.Properties['Ready'] -and $Machine.Ready) -or
       ($Machine.PSObject.Properties['ServiceAccepted221'] -and $Machine.ServiceAccepted221)){return $true}
    return ($Machine.PSObject.Properties['Migration221'] -and $Machine.Migration221 -and ($Machine.Migration221|ConvertFrom-Json).Phase -eq 'accepted')
}
# A power loss can separate the service's final acknowledgement from the
# administrator's commit. Adopt only the matching, completed service attempt.
function Test-KdCompletedBoot($Machine,$Base,$Previous,$Result) {
    if(!$Machine -or !$Machine.Migration221 -or !$Previous -or !$Result -or !$Result.Ready){return $false}
    $r=$Machine.Migration221|ConvertFrom-Json
    return ($r.Schema -eq 1 -and $r.Phase -eq 'importing' -and $r.Account -eq $Machine.Sid -and
        $Previous.Base -eq $Base -and $Previous.DiskPlan221 -eq 'migrate' -and
        $r.Job -match '^[0-9a-f]{32}$' -and $r.Boot -match '^[0-9a-f]{32}$' -and
        $r.Job -eq $Result.Request -and $r.Job -eq $Previous.AdminRetryId -and $r.Boot -eq $Result.Boot)
}
function Get-KdMigrationPlan($Machine,$UserDisk,$OldConfig,$HasPending,$HasService,$HasDisk,$HasRemainder) {
    if(Test-KdManaged $Machine){
        $missing=@()
        if(!$HasService){$missing+='Windows-Dienst KienzleDoku'}
        if(!$OldConfig){$missing+='Config\service.json'}
        if(!$HasDisk){$missing+='WSL\ext4.vhdx'}
        if($missing.Count){
            throw ('Der eingerichtete Dienst ist unvollständig. Es fehlt mindestens ein Bestandteil ('+($missing -join ', ')+'). Windows kennt die frühere Einrichtung noch. Es wird keine alte WSL-Platte zurückgespielt. Bitte Diagnose speichern.')
        }
        return 'managed'
    }
    if($HasPending){
        if(!$HasService -or !$OldConfig -or !$HasDisk -or $UserDisk){throw 'Aktiver Dienst und frühere Installation nicht eindeutig zugeordnet. Bitte Diagnose speichern.'}
        return 'managed'
    }
    if($UserDisk){return 'migrate'}
    if($OldConfig -and $OldConfig.DiskPlan221 -eq 'migrate'){throw 'Quelle der begonnenen WSL-Übernahme fehlt.'}
    if(($Machine -and $Machine.Migration221) -or $HasRemainder){
        throw 'Die frühere WSL-Quelle fehlt. Setup im ursprünglichen Windows-Konto starten. Die vorhandenen Dateien bleiben erhalten.'
    }
    if($HasDisk){
        if(!$HasService -or !$OldConfig){throw 'WSL-Ziel ohne eindeutige Herkunft. Bitte im ursprünglichen Konto fortsetzen und Diagnose speichern.'}
        # Only an existing matching registration may resume without a source.
        return 'registered'
    }
    return 'new'
}
function Get-KdDiskAcl($Stream,[string]$Account) {
    $acl=$Stream.GetAccessControl()
    $owner=$acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
    $state=[ordered]@{Owner=($owner -eq $Account);AdminOwner=($owner -in @('S-1-5-32-544','S-1-5-18',[Security.Principal.WindowsIdentity]::GetCurrent().User.Value))
        System=$false;Admins=$false;Modify=$false;WriteDac=$false;Private=$acl.AreAccessRulesProtected}
    $all=[Security.AccessControl.FileSystemRights]::FullControl
    $mod=[Security.AccessControl.FileSystemRights]::Modify
    $dac=[Security.AccessControl.FileSystemRights]::ChangePermissions
    foreach($rule in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])){
        $who=$rule.IdentityReference.Value
        $rights=$rule.FileSystemRights
        if($rule.AccessControlType -ne 'Allow'){$state.Private=$false;continue}
        if($who -eq $Account){
            $state.Modify=(($rights -band $mod) -eq $mod)
            $state.WriteDac=[bool]($rights -band $dac)
        }elseif($who -eq 'S-1-5-18'){$state.System=(($rights -band $all) -eq $all)}
        elseif($who -eq 'S-1-5-32-544'){$state.Admins=(($rights -band $all) -eq $all)}
        elseif($who -notmatch '^S-1-5-83-1-\d+-\d+-\d+-\d+$'){$state.Private=$false}
    }
    return [pscustomobject]$state
}
function Test-KdDiskAcl($Info){
    return ($Info.Owner -and $Info.Modify -and $Info.WriteDac -and $Info.System -and $Info.Admins -and $Info.Private)
}
function Get-KdFileIdentity($Handle,$Path){[KdDisk221]::Identity($Handle,$Path)}
function Open-KdTarget($Path){[KdDisk221]::OpenTarget($Path)}
function Set-KdDiskAcl($Handle,$Account){[KdDisk221]::Secure($Handle,$Account)}
function Add-KdParentPins($Pins,$FilePath){
    $drive=New-Object IO.DriveInfo($FilePath.Substring(0,1))
    if($drive.DriveType -ne 'Fixed' -or $drive.DriveFormat -ne 'NTFS'){throw 'Die WSL-Migration benötigt ein lokales NTFS-Laufwerk.'}
    $dir=[IO.Path]::GetDirectoryName($FilePath)
    $dirs=@()
    while($dir -and $dir.Length -gt 3){$dirs=@($dir)+$dirs;$dir=[IO.Path]::GetDirectoryName($dir)}
    foreach($p in $dirs){$null=$Pins.Add([KdDisk221]::Pin($p))}
}
function Send-KdMigrationStatus($Context,[string]$Message,[int]$Percent=5){
    Write-Json (Join-Path $Context.Base 'Logs/migration.json') $Context.Detail
    if($Message){Write-Json (Join-Path $Context.Base 'Logs/progress.json') @{Phase='migration';Message=$Message;Percent=$Percent}}
}
function Save-KdMigration($Context,$Phase){
    $Context.Record.Phase=$Phase
    Set-ItemProperty -LiteralPath $Context.Registry -Name Migration221 -Value ($Context.Record|ConvertTo-Json -Compress)
}
function Open-KdReadHandle($File){
    return [IO.File]::Open($File,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
}
function Open-KdSource($Context,[int]$Seconds=90) {
    $Context.Detail.Lock='waiting'
    if($Context.Base){Send-KdMigrationStatus $Context 'Warte auf Freigabe der bisherigen WSL-Festplatte (maximal 90 Sekunden).'}
    $deadline=[DateTime]::UtcNow.AddSeconds($Seconds)
    do{
        try{
            $s=Open-KdReadHandle $Context.Source
            $Context.Detail.Lock='held'
            return $s
        }catch{
            $err=$_.Exception.GetBaseException()
            if(($err.HResult -band 65535) -notin @(32,33)){
                $Context.Detail.Lock='failed'
                throw 'Die WSL-Quelle lässt sich nicht lesend öffnen. Pfad, Datenträger und Rechte prüfen.'
            }
        }
        if([DateTime]::UtcNow -ge $deadline){break}
        Start-Sleep -Milliseconds 500
    }while($true)
    $Context.Detail.Lock='timeout'
    throw 'Die bisherige WSL-Festplatte ist noch belegt. Alte KienzleDoku-Fenster schließen und den Schritt erneut versuchen.'
}
function Get-KdHash($Stream){
    $sha=[Security.Cryptography.SHA256]::Create()
    try{$Stream.Position=0;return [BitConverter]::ToString($sha.ComputeHash($Stream)).Replace('-','')}
    finally{$sha.Dispose()}
}
function Get-KdFreeSpace($Target){
    $drive=New-Object IO.DriveInfo([IO.Path]::GetPathRoot($Target))
    return $drive.AvailableFreeSpace
}
function Test-KdSpace($Context,[long]$Length){
    $available=Get-KdFreeSpace $Context.Target
    # AvailableFreeSpace already subtracts any old, retained .vhdx files.
    if($available -lt ($Length+6GB)){
        $Context.Detail.Copy='space'
        $more=[Math]::Ceiling(($Length+6GB-$available)/1GB)
        throw "Für die geprüfte WSL-Kopie fehlen mindestens $more GB. Vorhandene Kopien bleiben erhalten. Bitte Platz schaffen und erneut versuchen."
    }
}
function Copy-KdBytes($Context,$From,$To) {
    $From.Position=0
    $block=New-Object byte[] (4MB)
    $next=0L
    while(($n=$From.Read($block,0,$block.Length)) -gt 0){
        $To.Write($block,0,$n)
        if($To.Position -ge $next){
            $next=$To.Position+512MB
            $pct=[int](100.0*$To.Position/$From.Length)
            Send-KdMigrationStatus $Context "WSL-Festplatte sichern · $pct % der Kopie geschrieben."
        }
    }
    $To.Flush($true)
}

function Get-KdOldFailure($Base,$Before,$Machine,$Service) {
    # Old builds had no journal. Accept a prior failed attach only with corroborating
    # installation, path, timeline and status evidence. Mere file age is insufficient.
    if(!$Before -or !$Machine -or !$Service -or $Machine.Ready -or $Machine.OwnerSid -or
       $Service.Status -ne 'Stopped' -or $Service.StartType -ne 'Manual' -or
       $Before.Base -ne $Base -or !$Before.Commander -or $Before.Version -notmatch '^2\.[0-2](\.\d+)?$' -or
       (Test-Path "$Base\Config\setup-completed.json") -or (Test-Path "$Base\Config\client.token")){return $false}
    try {
        $errorFile=Get-Item -LiteralPath "$Base\Logs\service.json" -ErrorAction Stop
        $result=Read-Json $errorFile.FullName
        $progress=Read-Json "$Base\Logs\progress.json"
        $image=Get-Item -LiteralPath "$Base\WSL\ext4.vhdx" -ErrorAction Stop
        $settings=Get-Item -LiteralPath "$Base\Config\service.json" -ErrorAction Stop
        return ($result.Ready -eq $false -and $result.Message -match 'RegisterDistro/MountDisk/HCS/E_ACCESSDENIED' -and
            $result.Message.Contains('--import-in-place kienzledoku-server '+$image.FullName) -and
            $progress.Phase -eq 'migration' -and $image.LastWriteTimeUtc -le $errorFile.LastWriteTimeUtc -and
            $settings.LastWriteTimeUtc -le $errorFile.LastWriteTimeUtc)
    }catch{return $false}
}
function New-KdTransfer($Base,$Registry,$Owner,$Account,$Job,$Disk,$Saved,$OldFailure) {
    $target=Join-Path $Base 'WSL/ext4.vhdx'
    if(!$Disk -or $Disk -eq $target -or [IO.Path]::GetDirectoryName($Disk) -eq [IO.Path]::GetDirectoryName($target)){
        throw 'Quelle und Ziel der WSL-Übernahme nicht eindeutig getrennt.'
    }
    $record=[pscustomobject]@{Schema=1;Phase='initial';User=$Owner;Account=$Account;Source='';SourceKey='';Hash='';Target='';Temp='';TempId='';Job=$Job;Boot=''}
    if($Saved){
        $record=$Saved | ConvertFrom-Json
        if($record.Schema -ne 1 -or $record.User -ne $Owner -or $record.Account -ne $Account -or
            $record.Phase -notin @('copying','checked','prepared','importing','accepted') -or
            ($record.Temp -and $record.Temp -notmatch '^migration-[0-9a-f]{32}\.vhdx$')){
            throw 'Die gesicherte WSL-Zuordnung passt nicht zu diesem Konto. Bitte Diagnose speichern.'
        }
    }
    return [pscustomobject]@{Base=$Base;Registry=$Registry;Target=$target;Source=$Disk;OldFailure=$OldFailure
        Job=$Job;DesktopId='';Record=$record;Pins=(New-Object Collections.ArrayList);SourceHandle=$null
        Detail=[ordered]@{Lock='pending';Copy='pending';Check='pending';Registration='unknown';Remainder=$false;Code='';Version='';Request=$Job}}
}
function Close-KdTransfer($Context){
    if(!$Context){return}
    if($Context.SourceHandle){$Context.SourceHandle.Dispose()}
    foreach($pin in $Context.Pins){$pin.Dispose()}
}
function Test-KdFile($Path){
    if(!(Test-Path -LiteralPath $Path -ErrorAction Stop)){return $false}
    $item=Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)){
        throw 'Verknüpfte oder ungültige WSL-Datei. Keine Änderung.'
    }
    return $true
}
function Test-KdHeader($Handle){
    $Handle.Position=0
    $head=New-Object byte[] 8
    if($Handle.Read($head,0,8) -ne 8 -or [Text.Encoding]::ASCII.GetString($head) -cne 'vhdxfile'){
        throw 'Kein gültiger VHDX-Dateikopf. Die WSL-Datenträger bleiben unverändert.'
    }
}
function Get-KdMigrationChoice($Context,$Registered,$Existing,$SourceHash,$SourceId){
    $r=$Context.Record
    if($r.Source -and $r.Source -ne $SourceId){throw 'Die ursprüngliche WSL-Festplatte hat sich geändert. Zuordnung prüfen.'}
    if(!$Existing){
        if($Registered -or $r.Phase -in @('importing','accepted')){throw 'Der zugeordnete Dienst-Datenträger fehlt. Keine erneute Übernahme.'}
        return 'copy'
    }
    if($Existing.Id -eq $SourceId){throw 'Quelle und Ziel bezeichnen dieselbe WSL-Datei.'}
    $known=$r.Target -and $r.Target -eq $Existing.Id
    if($r.Target -and !$known){throw 'Die WSL-Zieldatei wurde ausgetauscht. Bitte Diagnose speichern.'}
    if($Registered){
        if($known -and $r.Phase -in @('importing','accepted') -and $SourceHash -eq $r.Hash){return 'registered'}
        if(!$r.Target -and $Existing.Hash -eq $SourceHash){return 'registered'}
    }elseif($r.Phase -ne 'accepted'){
        if($Existing.Hash -eq $SourceHash){return 'reuse'}
        if(($known -and $r.Phase -in @('checked','prepared','importing') -and $Existing.Hash -eq $r.Hash) -or
           ($Context.OldFailure -and !$r.Target -and $Existing.Acl.AdminOwner -and $Existing.Acl.Modify -and !$Existing.Acl.WriteDac)){
            return 'refresh'
        }
    }
    throw 'Die WSL-Datenstände weichen voneinander ab. Eine sichere Zuordnung ist nicht möglich. Beide bleiben erhalten. Bitte Diagnose-ZIP speichern.'
}
function Get-KdTransferFile($Path){
    try{$h=Open-KdTarget $Path}catch{
        throw 'Die WSL-Zieldatei ist belegt oder nicht zugänglich. Keine Übernahme. Bitte Diagnose speichern.'
    }
    try{
        Test-KdHeader $h
        return [pscustomobject]@{Handle=$h;Id=(Get-KdFileIdentity $h $Path)}
    }catch{$h.Dispose();throw}
}
function New-KdVerifiedDisk($Context,$Hash,$PreviousId) {
    $r=$Context.Record
    $s=$Context.SourceHandle
    $folder=[IO.Path]::GetDirectoryName($Context.Target)
    # A 2.1.x leftover can be promoted only if the stable source proves every byte.
    # A partial/unknown file remains untouched and counts against free space.
    $staged=''
    foreach($leaf in @($r.Temp,'migration.vhdx')){
        if(!$leaf){continue}
        $path=Join-Path $folder $leaf
        if(!(Test-KdFile $path)){continue}
        $Context.Detail.Remainder=$true
        $h=Open-KdTarget $path
        try{
            $tmpId=Get-KdFileIdentity $h $path
            if($tmpId -eq $r.Source){throw 'Migrationsdatei ist mit der Quelle identisch.'}
            if($h.Length -eq $s.Length -and (Get-KdHash $h) -eq $Hash){
                $staged=$path;$r.Temp=$leaf;$r.TempId=$tmpId;$Context.Detail.Copy='recovered';break
            }
        }finally{$h.Dispose()}
    }
    if(!$staged){
        Test-KdSpace $Context $s.Length
        $r.Temp='migration-'+[guid]::NewGuid().ToString('N')+'.vhdx'
        $staged=Join-Path $folder $r.Temp
        $Context.Detail.Copy='copying'
        Send-KdMigrationStatus $Context 'Geprüfte Kopie der bisherigen WSL-Festplatte anlegen.'
        $h=[IO.File]::Open($staged,'CreateNew','ReadWrite','None')
        try{
            $r.TempId=Get-KdFileIdentity $h $staged
            if($PreviousId){Save-KdMigration $Context 'prepared'}else{Save-KdMigration $Context 'copying'}
            Copy-KdBytes $Context $s $h
            Send-KdMigrationStatus $Context 'Länge und SHA-256 der geschriebenen Kopie prüfen.' 6
            if($s.Length -ne $h.Length -or (Get-KdHash $h) -ne $Hash){
                $Context.Detail.Check='mismatch';$Context.Detail.Remainder=$true
                throw 'Kopierprüfung fehlgeschlagen (Länge oder SHA-256). Keine Registrierung. Datenträger prüfen und Schritt erneut versuchen.'
            }
            $Context.Detail.Copy='copied'
        }finally{$h.Dispose()}
    }
    $Context.Detail.Check='verified'
    if($PreviousId){
        $old=Get-KdTransferFile $Context.Target
        try{if($old.Id -ne $PreviousId){throw 'WSL-Zieldatei hat sich während der Prüfung geändert.'}}
        finally{$old.Handle.Dispose()}
        # Keep a fall-back even for a demonstrably unused copy.
        [IO.File]::Move($Context.Target,(Join-Path $folder ('recovery-'+[guid]::NewGuid().ToString('N')+'.vhdx')))
        $Context.Detail.Copy='refreshed'
    }
    $r.Hash=$Hash;$r.Target=$r.TempId
    Save-KdMigration $Context 'checked'
    [IO.File]::Move($staged,$Context.Target)
}
function Invoke-KdTransfer($Context,[bool]$Registered){
    $r=$Context.Record
    $detail=$Context.Detail
    $r.Job=$Context.Job
    $detail.Registration=if($Registered){'existing'}else{'absent'}
    $s=$Context.SourceHandle
    Test-KdHeader $s
    $sourceId=Get-KdFileIdentity $s $Context.Source
    $detail.Check='source'
    Send-KdMigrationStatus $Context 'SHA-256 der gesperrten WSL-Quelle prüfen.'
    $hash=Get-KdHash $s
    $existing=$null
    if(Test-KdFile $Context.Target){
        Send-KdMigrationStatus $Context 'Herkunft und Aktualität der vorhandenen WSL-Kopie prüfen.'
        $file=Get-KdTransferFile $Context.Target
        try{
            $access=Get-KdDiskAcl $file.Handle $r.Account
            $detail.PreviousOwner=$access.Owner;$detail.PreviousModify=$access.Modify;$detail.PreviousWriteDac=$access.WriteDac
            $existing=[pscustomobject]@{Id=$file.Id;Acl=$access;Hash=(Get-KdHash $file.Handle)}
        }finally{$file.Handle.Dispose()}
    }
    $detail.Check='comparison'
    $choice=Get-KdMigrationChoice $Context $Registered $existing $hash $sourceId
    $r.Source=$sourceId
    if($choice -eq 'refresh'){
        # Keep the verified, unused identity across an interrupted refresh.
        $r.Target=$existing.Id
        $r.Hash=$existing.Hash
        Save-KdMigration $Context 'prepared'
    }
    if($choice -in @('copy','refresh')){
        $oldId=if($existing){$existing.Id}else{''}
        New-KdVerifiedDisk $Context $hash $oldId
    }else{
        $detail.Copy=$choice
        $detail.Check=if($existing.Hash -eq $hash){'verified'}else{'journal'}
        $r.Target=$existing.Id
        $r.Hash=$hash
    }
    Send-KdMigrationStatus $Context 'Eigentümer und Zugriffsrechte der geprüften WSL-Kopie einrichten.' 7
    $file=Get-KdTransferFile $Context.Target
    try{
        if($file.Id -ne $r.Target){throw 'Die geprüfte WSL-Kopie wurde ausgetauscht.'}
        $access=Get-KdDiskAcl $file.Handle $r.Account
        if(!(Test-KdDiskAcl $access)){
            Set-KdDiskAcl $file.Handle $r.Account
            $access=Get-KdDiskAcl $file.Handle $r.Account
        }
        foreach($key in 'Owner','Modify','WriteDac','Admins','System','Private'){$detail[$key]=$access.$key}
        if(!(Test-KdDiskAcl $access)){throw 'Eigentümer oder Zugriffsrechte der WSL-Kopie konnten nicht bestätigt werden.'}
        if(!$Registered){Save-KdMigration $Context 'prepared'}
    }finally{$file.Handle.Dispose()}
    Send-KdMigrationStatus $Context 'Geprüfte WSL-Kopie für den Dienst freigeben.' 8
    Save-KdMigration $Context 'importing'
}

function Confirm-KdServiceIdentity($Base,$Account,$Current) {
    if(!$Current){return}
    $service=Get-CimInstance Win32_Service -Filter "Name='KienzleDoku'" -ErrorAction Stop
    $path=Join-Path $Base 'Server\KienzleDokuService.exe'
    if(!$service -or $service.PathName.Trim('"') -ne $path -or
       $service.StartName -notin @('.\KDService',"$env:COMPUTERNAME\KDService")){
        throw 'Dienstkonto oder Programmverzeichnis weicht ab. Keine Übernahme eines fremden Dienstes.'
    }
    $name=New-Object Security.Principal.NTAccount($env:COMPUTERNAME,'KDService')
    if($name.Translate([Security.Principal.SecurityIdentifier]).Value -ne $Account){throw 'Dienst-SID nicht bestätigt.'}
}
function Start-KdTransfer($Context) {
    if(!('KdDisk221' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'MigrationDisk.cs') -ErrorAction Stop}
    $registration=Get-KdRegistration $Context.Source $Context.Record.User
    if(!$registration -or ($Context.Record.SourceKey -and $Context.Record.SourceKey -ne $registration.Key)){
        throw 'Die ursprüngliche WSL-Registrierung fehlt oder wurde ausgetauscht.'
    }
    $Context.Record.SourceKey=$registration.Key
    Add-KdParentPins $Context.Pins $Context.Source
    Add-KdParentPins $Context.Pins $Context.Target
    $Context.SourceHandle=Open-KdSource $Context
    if(!(Test-KdFile $Context.Source)){throw 'Die ursprüngliche WSL-Datei fehlt.'}
    $identity=Get-KdFileIdentity $Context.SourceHandle $Context.Source
    if($identity -ne $Context.DesktopId){throw 'Die WSL-Quelle hat sich seit der Freigabe im Benutzerkonto geändert.'}
}
function Wait-KdDiskProbe($Context) {
    $until=[DateTime]::UtcNow.AddMinutes(2)
    do{
        $path=Join-Path $Context.Base 'Logs/migration-probe.json'
        if(Test-Path -LiteralPath $path){
            $probe=Read-Json $path
            if($probe.Request -eq $Context.Job -and $probe.Sid -eq $Context.Record.Account -and $probe.Registered -is [bool]){
                if($probe.Boot -notmatch '^[0-9a-f]{32}$'){throw 'Startkennung des Dienstes fehlt.'}
                $Context.Record.Boot=$probe.Boot
                $Context.Detail.Version=[string]$probe.Version
                Invoke-KdTransfer $Context $probe.Registered
                return
            }
        }
        $failure=Join-Path $Context.Base 'Logs/service.json'
        if(Test-Path -LiteralPath $failure){
            $failure=Read-Json $failure
            if(!$failure.Ready -and $failure.Request -eq $Context.Job){throw $failure.Message}
        }
        if((Get-Service KienzleDoku).Status -eq 'Stopped'){break}
        Start-Sleep -Milliseconds 500
    }while([DateTime]::UtcNow -lt $until)
    throw 'Dienstkonto hat die WSL-Registrierung nicht bestätigt. Bitte Diagnose speichern.'
}

# SCM side. HKCU here belongs to KDService, never to the desktop user or UAC account.
function Read-KdPermit($Registry) {
    $state=Get-ItemProperty -LiteralPath $Registry -ErrorAction Stop
    if($state.PSObject.Properties['Migration221'] -and $state.Migration221){return ($state.Migration221 | ConvertFrom-Json)}
    return $null
}
function Confirm-KdImportFile($Path,$Journal,$Registered){
    if(!('KdDisk221' -as [type])){Add-Type -Path (Join-Path $PSScriptRoot 'MigrationDisk.cs') -ErrorAction Stop}
    $h=Open-KdTarget $Path
    try{
        if((Get-KdFileIdentity $h $Path) -ne $Journal.Target -or !(Test-KdDiskAcl (Get-KdDiskAcl $h $Journal.Account))){
            throw 'Die Eigentümer- oder Dateiprüfung als KDService ist fehlgeschlagen.'
        }
        if(!$Registered){
            Progress 'migration' 'Dienstkonto prüft den Datenträger vor der ersten Registrierung.' 8
            if((Get-KdHash $h) -ne $Journal.Hash){throw 'Die WSL-Kopie wurde nach der Prüfung verändert. Keine Registrierung.'}
        }
    }finally{$h.Dispose()}
}
function Invoke-KdRegistration($Path,$Journal,$WasRegistered) {
    $known=Get-KdRegistration $Path
    if([bool]$known -ne $WasRegistered){throw 'Die WSL-Registrierung hat sich während der Prüfung geändert.'}
    Confirm-KdImportFile $Path $Journal $WasRegistered
    if(!$known){
        Progress 'migration' 'Gesicherte WSL-Installation unter dem Dienstkonto registrieren.' 9
        $result=Invoke-WslManagement @('--import-in-place','kienzledoku-server',$Path) -Result
        if($result.ExitCode -ne 0){
            if($result.Output -match 'E_ACCESSDENIED|0x80070005'){
                throw 'WSL-Import als KDService verweigert (E_ACCESSDENIED). Beide Platten bleiben erhalten. Bitte Diagnose-ZIP speichern.'
            }
            throw "WSL-Registrierung der geprüften Kopie fehlgeschlagen (Exitcode $($result.ExitCode)). Bitte Diagnose speichern."
        }
    }
    if(!(Get-KdRegistration $Path)){throw 'Die WSL-Registrierung der geprüften Kopie fehlt.'}
    $script:KdOwnMount=$true
    $null=Wsl @('test','-f','/etc/kienzledoku-server/windows-installer-owned') -Capture
}
function Get-KdAccountSid {return [Security.Principal.WindowsIdentity]::GetCurrent().User.Value}
function Initialize-KdServiceDisk($Base,$Config,$Setup,$StopPath) {
    $regPath='HKLM:\SOFTWARE\KienzleDoku\Server'
    $machine=Get-ItemProperty -LiteralPath $regPath -ErrorAction Stop
    $actual=Get-KdAccountSid
    if($machine.Sid -ne $actual -or $machine.Root -ne $Base -or $Config.Base -ne $Base){throw 'WSL-Dienstkonto oder Installationsordner falsch.'}
    if((Get-KdGeneration $machine) -ne (Get-KdGeneration $Config) -or
       ($machine.PSObject.Properties['Reset222'] -and $machine.Reset222)){throw 'Neueinrichtung des Servers ist noch nicht abgeschlossen.'}
    $name=Get-KdDistroName $Config
    $image=Join-Path (Get-KdWslDirectory $Base $Config) 'ext4.vhdx'
    $registered=Get-KdRegistration $image -DistroName $name
    $job=$Config.AdminRetryId
    if(!$Setup -and $Config.PSObject.Properties['DiskPlan221'] -and $Config.DiskPlan221 -eq 'migrate' -and
       !($machine.PSObject.Properties['Ready'] -and $machine.Ready) -and
       !($machine.PSObject.Properties['ServiceAccepted221'] -and $machine.ServiceAccepted221)){
        throw 'Die Übernahme muss zuerst im Installer abgeschlossen werden.'
    }
    if($Setup -and [IO.File]::ReadAllText((Join-Path $Base 'Config\setup.request')).Trim() -ne $job){
        throw 'Dienstauftrag ist nicht mehr aktuell.'
    }
    if($Setup -and $Config.PSObject.Properties['DiskPlan221'] -and $Config.DiskPlan221 -eq 'migrate'){
        if(Test-KdManaged $machine){throw 'Eine bestehende Dienstinstallation darf nicht erneut migriert werden.'}
        $v=''
        try{$v=[string](Get-WslVersion (Invoke-WslManagement @('--version') -Result))}catch{}
        Write-Json (Join-Path $Base 'Logs/migration-probe.json') @{Request=$job;Sid=$actual;Registered=[bool]$registered;Version=$v;Boot=$boot}
        $end=[DateTime]::UtcNow.AddHours(24)
        do{
            if((Test-Path -LiteralPath $StopPath) -or [DateTime]::UtcNow -gt $end){throw 'WSL-Übertragung wurde angehalten.'}
            $permit=Read-KdPermit $regPath
            if($permit -and $permit.Job -eq $job -and $permit.Boot -eq $boot -and $permit.Phase -eq 'importing' -and $permit.Account -eq $actual){break}
            Start-Sleep -Milliseconds 500
        }while($true)
        Invoke-KdRegistration $image $permit ([bool]$registered)
    }elseif(!$registered){
        if(!$Setup -or !$Config.PSObject.Properties['DiskPlan221'] -or $Config.DiskPlan221 -ne 'new' -or
           (Test-KdFile $image) -or (Read-KdPermit $regPath)){
            throw 'Keine passende Registrierung im Dienstkonto. Vorhandene WSL-Daten bleiben unverändert.'
        }
    }elseif(!(Test-KdFile $image)){throw 'Datenträger der Dienstregistrierung fehlt.'}
    if($Setup){Ensure-Wsl}
    if(!(Get-KdRegistration $image -DistroName $name) -or !(Test-KdFile $image)){throw 'WSL-Zieldatenträger nach Einrichtung nicht bestätigt.'}
}
