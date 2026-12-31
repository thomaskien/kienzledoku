param([string]$Package)
$ErrorActionPreference='Stop'
$root=if($Package){Join-Path $Package 'server'}else{Split-Path -Parent $PSScriptRoot}
$base=Join-Path ([IO.Path]::GetTempPath()) ('kd-logs-'+[guid]::NewGuid().ToString('N'))
$cfg=Join-Path $base 'service.json'
$null=[IO.Directory]::CreateDirectory((Join-Path $base 'Logs'))
try{
    $env:USERPROFILE=$base
    $tokens=@('hf_syntheticKey123','genericServerMarker','genericRemoteMarker','genericDiarMarker','genericClientMarker')
    $paths=@('hf.token','installer-commander.token','remote-llm.token','remote-diar.token','client.token')
    for($i=0;$i -lt $paths.Count;$i++){[IO.File]::WriteAllText((Join-Path $base $paths[$i]),$tokens[$i])}
    @{Base=$base;InstallDirectory=$base;StateDirectory=$base;Models=@();TokenFile=(Join-Path $base $paths[0]);CommanderTokenFile=(Join-Path $base $paths[1]);RemoteLlmTokenFile=(Join-Path $base $paths[2]);RemoteDiarTokenFile=(Join-Path $base $paths[3]);KeepDownloads=$true}|ConvertTo-Json|Set-Content $cfg
    [IO.File]::WriteAllText((Join-Path $base 'module-secrets.json'),'{"test":"genericModuleMarker"}')
    . (Join-Path $root 'windows/Engine.ps1') -ConfigPath $cfg -Action Service
    foreach($t in $tokens){Log ('plain '+$t)}
    Log 'first record'
    Log 'genericModuleMarker'
    Log 'Authorization: Bearer syntheticHeader'
    Log 'https://someone:syntheticPass@localhost/path?sig=syntheticURL'
    Log '{"secret":"syntheticJSON"}'
    Log '-----BEGIN PRIVATE KEY-----'
    Log 'syntheticPEM'
    Log '-----END PRIVATE KEY-----'
    Log 'secret=syntheticLine'
    Log 'tiktoken==0.11.0'
    $f=''
    try{Invoke-Native (Get-Command python3).Source @('-c','import sys; print("Authorization: Bearer syntheticNative");print("HTTP Error 502: Bad Gateway");sys.exit(1)')}
    catch{$f=$_.Exception.Message}
    if($f -notmatch 'HTTP Error 502' -or $f -match 'syntheticNative'){throw 'Unfiltered process error or lost HTTP status.'}
    try{Invoke-Native (Get-Command python3).Source @('-c','import sys;print("syntheticCaptured");sys.exit(1)') -Capture}
    catch{}
    Log 'last record'
    $result=[IO.File]::ReadAllText($script:LogPath)
    if($result -match 'synthetic|generic\w+Marker'){throw 'Sensitive value in Windows log'}
    if($result -notmatch 'first record' -or $result -notmatch 'last record' -or $result -notmatch 'tiktoken==0.11.0' -or $result -notmatch 'HTTP Error 502'){throw 'Incomplete log'}
    Write-Output 'PASS Windows logging before disk writes, process, stderr, captures, protected credentials'
}finally{Remove-Item -LiteralPath $base -Recurse -Force}
