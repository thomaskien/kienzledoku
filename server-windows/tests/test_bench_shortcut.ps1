$ErrorActionPreference='Stop'
$root=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
. (Join-Path $root 'windows/SetupUninstall.ps1')
function Assert($condition,[string]$message){if(!$condition){throw $message}}

# Use a real shortcut in a temporary menu on Windows. Other hosts exercise
# the same implementation against a file-backed WScript.Shell double.
if($env:OS -ne 'Windows_NT'){
    function New-Object([string]$ComObject){
        Assert ($ComObject -eq 'WScript.Shell') 'Unexpected COM object'
        $shell=[pscustomobject]@{}
        $shell | Add-Member ScriptMethod CreateShortcut {
            param($path)
            $link=[pscustomobject]@{Path=$path;TargetPath='';Arguments='';WorkingDirectory=''}
            if([IO.File]::Exists($path)){
                $saved=[IO.File]::ReadAllText($path)|ConvertFrom-Json
                $link.TargetPath=$saved.TargetPath;$link.WorkingDirectory=$saved.WorkingDirectory
            }
            $link | Add-Member ScriptMethod Save {
                [IO.File]::WriteAllText($this.Path,($this|ConvertTo-Json))
            }
            return $link
        }
        return $shell
    }
}
$original=$env:LOCALAPPDATA
$temp=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
try{
    $env:LOCALAPPDATA=Join-Path $temp 'AppData'
    $package=Join-Path $temp 'package'
    $menu=Join-Path $temp 'Start menu'
    $sourceDir=Join-Path $package 'KienzleBench'
    $null=[IO.Directory]::CreateDirectory($menu)
    $null=[IO.Directory]::CreateDirectory($sourceDir)
    $source=Join-Path $sourceDir $script:KienzleBenchFileName
    $directory=Join-Path $env:LOCALAPPDATA 'Programs/KienzleBench'
    $target=Join-Path $directory $script:KienzleBenchFileName
    $link=Join-Path $menu 'KienzleBench.lnk'
    $expected='synthetic KienzleBench'
    [IO.File]::WriteAllText($source,$expected)

    Install-KienzleBench $package $menu
    $shell=New-Object -ComObject WScript.Shell
    $shortcut=$shell.CreateShortcut($link)
    Assert ((Test-Path -LiteralPath $link) -and $shortcut.TargetPath -eq $target) 'Incorrect shortcut target'
    Assert ($shortcut.WorkingDirectory -eq $directory) 'Incorrect working directory'
    Assert ([IO.File]::ReadAllText($target) -ceq $expected) 'Incorrect installed binary'

    $report=Join-Path $directory 'persoenlicher-bericht.txt'
    [IO.File]::WriteAllText($report,'keep')
    $old=Join-Path $directory 'Kienzlebench-1.3-Windows.exe'
    [IO.File]::WriteAllText($old,'user-owned')
    Install-KienzleBench $package $menu
    Assert ([IO.File]::ReadAllText($old) -ceq 'user-owned') 'Modified previous binary was removed'
    [IO.File]::Copy((Join-Path $root 'bundled/kienzlebench/Kienzlebench-1.3-Windows.exe'),$old,$true)
    $shortcut.TargetPath=$old
    $shortcut.Save()
    [IO.File]::WriteAllText($target,'older binary')
    Install-KienzleBench $package $menu
    Install-KienzleBench $package $menu
    Assert ([IO.File]::ReadAllText($target) -ceq $expected) 'Upgrade or repeat install failed'
    Assert (!(Test-Path -LiteralPath $old)) 'Previous released binary survived upgrade'
    Assert ($shell.CreateShortcut($link).TargetPath -eq $target) 'Old link target after upgrade'
    Complete-KienzledokuUninstall @{Client=$directory;ServerConfig=$null} $false $false
    Assert ((Test-Path -LiteralPath $link) -and (Test-Path -LiteralPath $target)) 'Partial uninstall removed the shared tool'
    Remove-KienzleBench $menu
    Assert (!(Test-Path -LiteralPath $link) -and !(Test-Path -LiteralPath $target)) 'Installed shortcut or binary survived removal'
    Assert ([IO.File]::ReadAllText($report) -ceq 'keep') 'User report was removed'
    # Exercise the actual reboot branch of the bridge with synthetic engine results.
    $bridge=[Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'windows/WizardBridge.ps1'),[ref]$null,[ref]$null)
    $restart=$bridge.Find({param($node) $node -is [Management.Automation.Language.IfStatementAst] -and $node.Clauses[0].Item1.Extent.Text.Contains('$outcome.RestartRequired')},$true)
    Assert ($null -ne $restart) 'WSL reboot handling missing'
    $branch=[scriptblock]::Create($restart.Extent.Text)
    $script:maintenanceRuns=0
    function Install-KienzledokuMaintenance {$script:maintenanceRuns++}
    $outcome=@{RestartRequired=$true}
    $Operation='Install';& $branch
    $outcome.RestartRequired=$false;& $branch
    $Operation='Uninstall';$outcome.RestartRequired=$true;& $branch
    Assert ($script:maintenanceRuns -eq 1) 'Shared tools must be registered on the confirmed install reboot'
    Write-Output 'PASS KienzleBench installation, shortcut target, repair, repeated setup and selective cleanup'
}finally{
    $env:LOCALAPPDATA=$original
    if([IO.Directory]::Exists($temp)){[IO.Directory]::Delete($temp,$true)}
}
