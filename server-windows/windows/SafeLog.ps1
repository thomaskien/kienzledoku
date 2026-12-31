# The same rules are applied to older Windows logs on diagnostic export.
$patterns=[IO.File]::ReadAllText((Join-Path $PSScriptRoot 'LogRules.json')) | ConvertFrom-Json
$script:KdLogRules=@(foreach($pattern in $patterns){
    [regex]::new($pattern,[Text.RegularExpressions.RegexOptions]::CultureInvariant,[timespan]::FromMilliseconds(250))
})
$script:KdLogSecrets=@()
$script:KdPrivateBlock=$false
function Initialize-KdLogSecrets($Config) {
    $values=@()
    foreach($key in 'TokenFile','CommanderTokenFile','RemoteLlmTokenFile','RemoteDiarTokenFile'){
        if(!$Config.PSObject.Properties[$key]){continue}
        $path=$Config.$key
        if($path -and [IO.File]::Exists($path)){$values+=[IO.File]::ReadAllText($path).Trim()}
    }
    foreach($file in 'client.token','module-secrets.json'){
        $path=Join-Path $Config.StateDirectory $file
        if(![IO.File]::Exists($path)){continue}
        $raw=[IO.File]::ReadAllText($path).Trim()
        if($file -eq 'client.token'){$values+=$raw;continue}
        if($raw -and $raw -ne 'null'){
            $data=$raw|ConvertFrom-Json
            if($data){foreach($p in $data.PSObject.Properties){if($p.Value -is [string]){$values+=$p.Value}}}
        }
    }
    $script:KdLogSecrets=@($values | Where-Object {$_} | Sort-Object Length -Descending)
}
function ConvertTo-KdLogText([string]$Text) {
    try{
        foreach($secret in $script:KdLogSecrets){$Text=$Text.Replace($secret,'[geschützt]')}
        $filtered=foreach($line in ($Text -split '\r\n|\r|\n')){
            if($line -match '-----BEGIN [^-]*PRIVATE KEY-----'){$script:KdPrivateBlock=$true}
            if($script:KdPrivateBlock){
                if($line -match '-----END [^-]*PRIVATE KEY-----'){$script:KdPrivateBlock=$false}
                '[geschützt]';continue
            }
            $clean=$line
            foreach($pattern in $script:KdLogRules){$clean=$pattern.Replace($clean,'[geschützt]')}
            $clean
        }
        return ($filtered -join [Environment]::NewLine)
    }catch{return '[Zeile aus Sicherheitsgründen ausgeblendet]'}
}
