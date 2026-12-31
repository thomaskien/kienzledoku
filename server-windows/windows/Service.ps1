# Entry point of the SCM service, in the dedicated local account.
$ErrorActionPreference='Stop'
$base=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$configFile=Join-Path $base 'Config\service.json'
$stop=Join-Path $base 'Temp\stop.request'
$install=Join-Path $base 'Config\setup.request'
$ready=Join-Path $base 'Logs\service.json'
$keeper=$null
$setup=$false
$script:Cfg=$null
$script:KdOwnMount=$false
$boot=[guid]::NewGuid().ToString('N')
try {
    Write-Output 'Starting KienzleDoku'
    . (Join-Path $PSScriptRoot 'Engine.ps1') -ConfigPath $configFile -Action Service
    $setup=Test-Path -LiteralPath $install
    . (Join-Path $PSScriptRoot 'Migration.ps1')
    Initialize-KdServiceDisk $base $script:Cfg $setup $stop
    $owned=Get-OwnDistroDirectory
    if(!$owned -or [IO.Path]::GetFullPath($owned).TrimEnd('\') -ne (Get-KdWslDirectory $base $script:Cfg)){throw 'Falsche WSL-Registrierung im Dienstkonto.'}
    Wsl @('test','-f','/etc/kienzledoku-server/windows-installer-owned')
    $keeper=Start-Process -FilePath (Get-WslExecutable) -ArgumentList "--distribution $script:KdDistro --user root --exec /bin/sleep infinity" -NoNewWindow -PassThru
    # Apply reviewed TLS pins before any lengthy model downloads.
    if($setup -and $script:Cfg.ConfigureModules){
        Progress 'modules' 'Fachdienste mit Connect einrichten und prüfen.' 7
        $stage=(Wsl @('mktemp','-d','/tmp/kienzledoku-suite-XXXXXXXX') -Capture).Trim()
        try {
            Wsl @('tar','-xzf',(Wsl-Path (Join-Path $script:Root 'suite.tar.gz')),'--strip-components=1','-C',$stage)
            Wsl @('python3','-I','-B',(Wsl-Path (Join-Path $PSScriptRoot 'suite_wsl.py')),$stage,(Wsl-Path (Join-Path $base 'Config\module-plan.json')),(Wsl-Path (Join-Path $base 'Config\module-secrets.json')))
        } finally {
            if($stage -match '^/tmp/kienzledoku-suite-[a-zA-Z0-9]+$'){Wsl @('rm','-rf','--',$stage)}
            Remove-Item -LiteralPath (Join-Path $base 'Config\module-secrets.json') -Force -ErrorAction SilentlyContinue
        }
    }
    if($setup -and $script:Cfg.Commander){
        Initialize-ModelPlan
        $script:PlannedStorageProbe=$script:StorageProbe
        . (Join-Path $PSScriptRoot 'SetupProgress.ps1')
        Resume-KdCommander
        if($script:Cfg.CleanupIds.Count){
            Wsl (@('python3','/opt/kienzledoku-server/installer/model_cleanup.py','remove')+@($script:Cfg.CleanupIds))
        }
    }elseif($script:Cfg.Commander){
        Start-KdWslCommander
        $token=Wsl @('python3','/opt/kienzledoku-server/installer/control.py','token') -Capture
        Assert-WindowsEndpoint '127.0.0.1' $token
        if($script:Cfg.PSObject.Properties['DirectCommanderAddress'] -and $script:Cfg.DirectCommanderAddress){
            Assert-KdCommander $script:Cfg.DirectCommanderAddress $token $script:Cfg.ServerRole "$base\Logs"
        }
    }
    foreach($port in @($script:Cfg.ModulePorts)){
        $limit=(Get-Date).AddSeconds(120)
        do{
            $socket=New-Object Net.Sockets.TcpClient
            try{$socket.Connect($script:Cfg.ModuleAddress,[int]$port);break}
            catch{if((Get-Date) -ge $limit){throw "Fachdienst auf Port $port ist nicht erreichbar."};Start-Sleep -Seconds 2}
            finally{$socket.Dispose()}
        }while($true)
    }
    Assert-BefundwandServices
    if($script:Cfg.Commander){
        $inv=Wsl @('python3','-c','import os,runpy; os.chdir("/opt/kienzledoku-server/installer"); runpy.run_path("model_cleanup.py",run_name="__main__")','inventory') -Capture
        Write-Json (Join-Path $base 'Logs\models.json') ($inv|ConvertFrom-Json)
    }
    if($keeper.HasExited){throw 'WSL-Sitzung wurde vorzeitig beendet.'}
    if($setup){
        if([IO.File]::ReadAllText($install).Trim() -ne $script:Cfg.AdminRetryId -or
           !(Get-KdRegistration (Join-Path $owned 'ext4.vhdx') -DistroName $script:KdDistro)){throw 'Dienstauftrag oder WSL-Registrierung hat sich geändert.'}
        if($script:Cfg.Commander){
            $checkToken=([IO.File]::ReadAllText((Join-Path $base 'Config\client.token'))).Trim()
            Assert-WindowsEndpoint '127.0.0.1' $checkToken
        }
        Remove-Item -LiteralPath $install -Force
    }
    Progress 'ready' 'Windows-Dienst und ausgewählte Server sind bereit.' 96
    Write-Json $ready @{Ready=$true;Boot=$boot;Request=$script:Cfg.AdminRetryId}
    while(!(Test-Path -LiteralPath $stop)){
        if($keeper.WaitForExit(1500)){throw 'Die WSL-Sitzung wurde unerwartet beendet.'}
    }
    Write-Json $ready @{Ready=$false;Boot=$boot;Message='Dienst wird angehalten.'}
} catch {
    $msg='Dienstinitialisierung vor dem Start der Protokollierung fehlgeschlagen.'
    $trace=''
    if(Get-Command ConvertTo-KdLogText -CommandType Function -ErrorAction SilentlyContinue){
        $msg=ConvertTo-KdLogText $_.Exception.Message
        $trace=ConvertTo-KdLogText $_.ScriptStackTrace
    }
    [IO.File]::AppendAllText((Join-Path $base 'Logs\service.log'),((Get-Date -Format o)+' '+$msg+' '+$trace+[Environment]::NewLine))
    $failedId=if($script:Cfg -and $script:Cfg.PSObject.Properties['AdminRetryId']){$script:Cfg.AdminRetryId}else{''}
    Write-Json $ready @{Ready=$false;Boot=$boot;Request=$failedId;Message=$msg}
    exit 1
} finally {
    if($keeper -or $script:KdOwnMount){
        if($keeper -and $script:Cfg.Commander){try{Wsl @('python3','/opt/kienzledoku-server/installer/control.py','stop')}catch{}}
        try{Invoke-WslManagement @('--terminate',$script:KdDistro)}catch{}
        if($keeper){$keeper.Dispose()}
    }
    if($setup -and $script:Cfg -and $script:Cfg.PSObject.Properties['DiskPlan221'] -and $script:Cfg.DiskPlan221 -eq 'migrate'){
        try{
            $status=Invoke-WslManagement @('--list','--running','--quiet') -Result
            $names=@($status.Output.Replace([string][char]0,'') -split '\r?\n' | ForEach-Object {$_.Trim()})
            if($status.ExitCode -eq 0 -and $script:KdDistro -notin $names){
                Write-Json (Join-Path $base 'Logs\migration-inactive.json') @{Request=$script:Cfg.AdminRetryId;Boot=$boot;Stopped=$true}
            }
        }catch{}
    }
}
