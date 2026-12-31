# Exercise the exact server startup code against a fake WSL provider.
param([string]$Package='')
$ErrorActionPreference='Stop'
if($env:OS -eq 'Windows_NT'){throw 'Only run the isolated fixture on Unix.'}
$src=Split-Path $PSScriptRoot -Parent
if($Package){$src=Join-Path $Package 'server'}
$scratch=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
function Check($ok,$msg){if(!$ok){throw $msg}}
function MustFail([scriptblock]$body,$pattern){
    try{& $body}catch{if($_.Exception.Message -match $pattern){return};throw}
    throw "Expected $pattern"
}
try{
    $env:USERPROFILE=$scratch
    $generation=[guid]::NewGuid().ToString('N')
    $newName="kienzledoku-server-$generation"
    $diskFolder=Join-Path $scratch "WSL/Neu-$generation"
    foreach($d in @('Config','Logs','Temp',"WSL/Neu-$generation")){
        $null=[IO.Directory]::CreateDirectory((Join-Path $scratch $d))
    }
    $cfgFile="$scratch/Config/service.json"
    $initial=[pscustomobject]@{Base=$scratch;AdminRetryId='attempt';DiskPlan221='new';Generation222=$generation;
        WslRamGiB=8;InstallDirectory=$scratch;StateDirectory="$scratch/Config";TokenFile='';
        Commander=$false;ModulePorts=@(8445);VerifyModelFiles=$true;CleanupModelStaging=$false}
    $initial|ConvertTo-Json|Set-Content $cfgFile
    [IO.File]::WriteAllText("$scratch/Config/setup.request",'attempt')
    [IO.File]::WriteAllText("$scratch/WSL/ext4.vhdx",'old')
    . (Join-Path $src 'windows/Engine.ps1') -ConfigPath $cfgFile -Action Service
    . (Join-Path $src 'windows/Migration.ps1')
    $script:imports=0;$script:registered=$false;$script:oldRunning=$false
    $script:machine=[pscustomobject]@{Generation222=$generation;Sid='service';Root=$scratch}
    function Get-KdAccountSid {'service'}
    function Get-ItemProperty($LiteralPath){
        if($LiteralPath -eq 'old'){return [pscustomobject]@{DistributionName='kienzledoku-server';BasePath="$scratch/WSL"}}
        if($LiteralPath -eq 'current'){return [pscustomobject]@{DistributionName=$newName;BasePath=$diskFolder}}
        return $script:machine
    }
    function Get-ChildItem($LiteralPath){
        [pscustomobject]@{PSPath='old';PSChildName='old'}
        if($script:registered){[pscustomobject]@{PSPath='current';PSChildName='active'}}
    }
    function Test-Path($LiteralPath){
        if($LiteralPath -like 'HKCU:*'){return $true}
        return (Microsoft.PowerShell.Management\Test-Path -LiteralPath $LiteralPath)
    }
    function Get-KdDiskPath($Distro){return (Join-Path $Distro.BasePath 'ext4.vhdx')}
    function Get-Download($url,$archive){[IO.File]::WriteAllText($archive,'test')}
    function Get-FileHash {return [pscustomobject]@{Hash=(Read-Json (Join-Path $src 'ubuntu.json')).sha256}}
    function Progress {}
    function Invoke-WslManagement([string[]]$Arguments,[switch]$Capture){
        if($Arguments[0] -eq '--list'){
            if($script:oldRunning){return 'kienzledoku-server'}
            return ''
        }
        Check ($Arguments[1] -ceq $newName) 'Wrong registration touched'
        if($Arguments[0] -eq '--import'){
            Check ($Arguments[2] -eq $diskFolder -and !$script:registered) 'Overlapping import'
            [IO.File]::WriteAllText("$diskFolder/ext4.vhdx",'new')
            $script:registered=$true
            $script:imports++
        }else{Check ($Arguments[0] -eq '--terminate') 'Unexpected global operation'}
    }
    function Invoke-Native($Exe,[string[]]$Arguments,[switch]$Capture){
        Check ($Arguments[0] -eq '--distribution' -and $Arguments[1] -ceq $newName) 'Wrong Linux instance'
        switch($Arguments[5]){
            'uname'{return 'microsoft-standard-WSL2'}
            'cat'{return 'systemd'}
            'wslpath'{return '/mnt/c/test'}
        }
    }
    $script:oldRunning=$true
    MustFail {Initialize-KdServiceDisk $scratch $script:Cfg $true 'stop'} 'Andere WSL-Instanzen'
    $script:oldRunning=$false
    Initialize-KdServiceDisk $scratch $script:Cfg $true 'stop'
    Check ($script:imports -eq 1 -and (Get-OwnDistroDirectory) -eq $diskFolder) 'Missing new disk'
    $script:Cfg.DiskPlan221='managed'
    Initialize-KdServiceDisk $scratch $script:Cfg $true 'stop'
    Initialize-KdServiceDisk $scratch $script:Cfg $false 'stop'
    Check ((Get-Content "$scratch/WSL/ext4.vhdx") -eq 'old' -and $script:imports -eq 1) 'Old disk or second import'
    $script:machine.Generation222='b'*32
    MustFail {Initialize-KdServiceDisk $scratch $script:Cfg $true 'stop'} 'Neueinrichtung'
    $script:machine.Generation222=$generation
    $script:registered=$false
    MustFail {Initialize-KdServiceDisk $scratch $script:Cfg $true 'stop'} 'Keine passende Registrierung'
    Write-Output 'PASS new WSL disk alongside old one, protected restart, retry, wrong and missing registration'
}finally{
    if(Microsoft.PowerShell.Management\Test-Path -LiteralPath $scratch){Remove-Item -LiteralPath $scratch -Recurse -Force}
}
