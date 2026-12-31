# Elevated maintenance only. Never deregister a distribution, move a VHDX,
# or take ownership of an unknown account. The existing setup mutex is held.
function Test-KdResetFolder([string]$Path) {
    if(!(Test-Path -LiteralPath $Path -ErrorAction Stop)){return $false}
    $item=Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if(!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)){
        throw 'Verknüpfter oder ungültiger Serverordner. Die Bereinigung wurde angehalten.'
    }
    return $true
}
function Get-KdResetState {
    $machine=Get-ItemProperty -LiteralPath $reg -ErrorAction SilentlyContinue
    if(!$machine){throw 'Kein registrierter KienzleDoku-Dienst gefunden. Eine normale Neuinstallation ist ohne Bereinigung möglich, wenn das Ziel frei ist.'}
    $base=[string]$machine.Root
    if($base -notmatch '\A[A-Za-z]:\\kienzledoku\z' -or
       (New-Object IO.DriveInfo($base.Substring(0,1))).DriveType -ne 'Fixed'){
        throw 'Unbekannter Installationsort. Keine Bereinigung.'
    }
    $account=Get-LocalUser -Name KDService -ErrorAction Stop
    if(!$machine.Sid -or $account.SID.Value -ne $machine.Sid -or
       ($machine.OwnerSid -and $machine.OwnerSid -ne $OwnerSid)){
        throw 'Dienstkonto oder ursprünglicher Benutzer stimmt nicht überein. Keine Bereinigung.'
    }
    if($machine.Migration221 -and ($machine.Migration221|ConvertFrom-Json).User -ne $OwnerSid){
        throw 'Begonnene Migration gehört einem anderen Konto. Keine Bereinigung.'
    }
    try{$current=Get-Service -Name $svc -ErrorAction Stop}
    catch{if($_.FullyQualifiedErrorId -notlike 'NoServiceFoundForGivenName*'){throw};$current=$null}
    Confirm-KdServiceIdentity $base $machine.Sid $current
    if($current -and $current.Status -notin @('Stopped','Running')){throw 'Der Dienst wechselt gerade seinen Status. Bitte kurz warten.'}
    $generation=Get-KdGeneration $machine
    $pending=[string]$machine.Reset222
    if($pending -and $pending -cnotmatch '\A[0-9a-f]{32}\z'){throw 'Ungültiger Sicherungsauftrag.'}
    $folders=@()
    if(Test-KdResetFolder $base){
        foreach($part in 'Config','Logs','Temp','Server','Modelle','WSL','Sicherungen'){
            if(Test-KdResetFolder (Join-Path $base $part)){$folders+=$part}
        }
    }
    $dir=Get-KdWslDirectory $base $machine
    if($generation){$null=Test-KdResetFolder $dir}
    $cfg=Join-Path $base 'Config\service.json'
    $disk=Join-Path $dir 'ext4.vhdx'
    $info=[ordered]@{Root=$base;Sid=$machine.Sid;Owner=$machine.OwnerSid;Generation=$generation;
        Active=[bool]$current;Running=[bool]($current -and $current.Status -eq 'Running')
        Pending=$pending;Folders=$folders;Disk=$disk;Size=$null;Config=$null;Stamp=$null}
    if(Test-KdFile $disk){$info.Size=(Get-Item -LiteralPath $disk -Force).Length}
    if(Test-KdFile $cfg){$info.Config=(Get-FileHash -LiteralPath $cfg -Algorithm SHA256).Hash}
    $info.Stamp=Get-KdDigest @($machine.Ready,$machine.ServiceAccepted221,$machine.Migration221)
    return [pscustomobject]$info
}
function Confirm-KdReset($Snapshot,$Archive,$Target) {
    Add-Type -AssemblyName System.Windows.Forms
    $disk=if($null -eq $Snapshot.Size){'fehlt'}else{'{0:N1} GiB' -f ($Snapshot.Size/1GB)}
    $config=if($Snapshot.Config){'vorhanden'}else{'fehlt'}
    $state=if(!$Snapshot.Active){'fehlt'}elseif($Snapshot.Running){'läuft'}else{'angehalten'}
    $action=if($Snapshot.Pending){'Begonnene Bereinigung fortsetzen?'}else{'Server für eine Neuinstallation bereinigen?'}
    $message=@"
$action

Windows-Dienst KienzleDoku ($state)
Serverkonfiguration ($config)
$($Snapshot.Disk) ($disk)

Der Dienst wird gestoppt und bis zur nächsten Einrichtung deaktiviert. Eigene Freigaben werden entfernt. Programme, Einstellungen, Protokolle und temporäre Serverdateien werden, soweit vorhanden, hier gesichert
$Archive

Die neue WSL-Installation entsteht nach der Modulauswahl unter
$Target

Die bisherigen WSL-Platten, die Modelle im Windows-Archiv, der Arbeitsplatz und die Diagnosen bleiben erhalten. Daten der bisherigen Fachdienste werden nicht in die leere Umgebung übernommen. Für die neue Installation ist zusätzlicher Speicherplatz nötig.

Jetzt bereinigen und die Serverauswahl zurücksetzen?
"@
    $answer=[Windows.Forms.MessageBox]::Show($message,'KienzleDoku – Server bereinigen',
        [Windows.Forms.MessageBoxButtons]::YesNo,[Windows.Forms.MessageBoxIcon]::Warning,
        [Windows.Forms.MessageBoxDefaultButton]::Button2,[Windows.Forms.MessageBoxOptions]::DefaultDesktopOnly)
    return ($answer -eq [Windows.Forms.DialogResult]::Yes)
}
function Move-KdResetFolders($Base,$Archive) {
    # Same-volume directory renames only. On interruption each folder is
    # either in the old location or already archived. Never merge trees.
    foreach($part in 'Server','Logs','Temp','Config'){
        $from=Join-Path $Base $part
        $to=Join-Path $Archive $part
        if(!(Test-KdResetFolder $from)){continue}
        if(Test-Path -LiteralPath $to){throw 'Sicherung und aktiver Ordner sind gleichzeitig vorhanden. Beide bleiben erhalten.'}
        [IO.Directory]::Move($from,$to)
    }
}
function Remove-KdResetRules($Base,[switch]$Inspect) {
    $cfgPath=Join-Path $Base 'Config\service.json'
    $marker=Join-Path $Base 'Config\network-owned.json'
    $old=$null
    if(Test-KdFile $cfgPath){
        try{$old=Read-Json $cfgPath}catch{$old=$null}
        if($old -and $old.Base -ne $Base){throw 'Die vorhandene Dienstkonfiguration passt nicht zum Zielordner.'}
    }
    $legacy=$null
    if(Test-KdFile $marker){$legacy=Get-KdLegacyBinding $marker ''}
    Initialize-KdServicePorts $null $old
    # Check only our exact rule names, protocol, port, scope and VM creator.
    # A missing config can no longer identify custom ports.
    $script:KdPorts=@(@($script:KdPorts)+@(8185) | Sort-Object -Unique)
    $plan=New-KdFirewallPlan -Ports @() -PreviousPorts $script:KdPorts -Address ''
    if($Inspect){return}
    try{
        Set-KdModuleFirewall $plan -Retire
        Assert-KdModuleFirewall $plan
        Remove-KdLegacyBinding $legacy
    }catch{
        $cause=$_
        $null=Undo-KdModuleFirewall $plan
        if($legacy){Restore-KdLegacyBinding $legacy}
        throw $cause
    }
}
function Invoke-KdReset {
    $snapshot=Get-KdResetState
    $base=$snapshot.Root
    $key=if($snapshot.Pending){$snapshot.Pending}else{[guid]::NewGuid().ToString('N')}
    $archive=Join-Path $base "Sicherungen\Server-$key"
    $target=Join-Path $base "WSL\Neu-$key"
    if(!(Confirm-KdReset $snapshot $archive $target)){return @{ok=$true;cancelled=$true}}
    if((Get-KdDigest $snapshot) -ne (Get-KdDigest (Get-KdResetState))){
        throw 'Der Serverzustand hat sich seit der Vorschau geändert. Bitte erneut prüfen.'
    }
    if(Test-Path -LiteralPath $target){throw 'Das neue WSL-Ziel ist bereits belegt.'}
    Remove-KdResetRules $base -Inspect
    if(!(Test-KdResetFolder $base)){Safe-Dir $base;Protect $base $snapshot.Sid}
    $parent=Join-Path $base 'Sicherungen'
    if(!(Test-KdResetFolder $parent)){Safe-Dir $parent;Protect $parent}
    if(!$snapshot.Pending -and (Test-Path -LiteralPath $archive)){throw 'Sicherungsziel bereits belegt.'}
    if(!(Test-KdResetFolder $archive)){Safe-Dir $archive;Protect $archive}
    $saved=Join-Path $archive 'serverstatus.json'
    if(!$snapshot.Pending){
        $machine=Get-ItemProperty -LiteralPath $reg
        $receipt=@{Version=(Get-InstallerVersion);Time=[DateTimeOffset]::Now.ToString('o');Previous=$snapshot
            Ready=$machine.Ready;Accepted=$machine.ServiceAccepted221;Migration=$machine.Migration221;Next=$key}
        Write-Json $saved $receipt
        Set-ItemProperty $reg Reset222 $key
    }
    if(!(Test-KdFile $saved)){throw 'Zur begonnenen Bereinigung fehlt die Sicherungsbestätigung.'}
    $receipt=Read-Json $saved
    if($receipt.Next -ne $key -or $receipt.Previous.Sid -ne $snapshot.Sid -or $receipt.Previous.Root -ne $base){
        throw 'Sicherung gehört nicht zu diesem Dienst.'
    }
    if($snapshot.Active){
        Set-Service $svc -StartupType Disabled -ErrorAction Stop
        if($snapshot.Running){Stop-Service $svc -ErrorAction Stop}
        if((Get-Service $svc -ErrorAction Stop).Status -ne 'Stopped'){throw 'Der bisherige Dienst läuft noch.'}
    }
    Remove-KdResetRules $base
    Move-KdResetFolders $base $archive
    foreach($property in 'Ready','ServiceAccepted221','Migration221'){
        if((Get-ItemProperty -LiteralPath $reg).PSObject.Properties[$property]){
            Remove-ItemProperty -LiteralPath $reg -Name $property -ErrorAction Stop
        }
    }
    Set-ItemProperty $reg OwnerSid $OwnerSid
    Set-ItemProperty $reg Generation222 $key
    Remove-ItemProperty -LiteralPath $reg -Name Reset222 -ErrorAction Stop
    return @{ok=$true;generation=$key;archive=$archive;target=$target}
}
