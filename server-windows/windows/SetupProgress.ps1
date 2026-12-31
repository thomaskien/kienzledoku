# Local evidence for retried setup steps. No credentials or certificate approvals are stored.
# PowerShell hashtables may enumerate the same keys in a different order after a restart.
function ConvertTo-KdCanonical($Value){
    if($null -eq $Value){return $null}
    if($Value -is [array]){
        $out=New-Object 'System.Collections.Generic.List[object]'
        foreach($item in $Value){$out.Add((ConvertTo-KdCanonical $item))}
        return ,$out.ToArray()
    }
    if($Value -is [Collections.IDictionary]){
        $map=[ordered]@{}
        foreach($k in @($Value.Keys | Sort-Object)){$map[$k]=ConvertTo-KdCanonical $Value[$k]}
        return $map
    }
    if($Value.GetType().FullName -eq 'System.Management.Automation.PSCustomObject'){
        $map=[ordered]@{}
        foreach($p in @($Value.PSObject.Properties | Sort-Object Name)){$map[$p.Name]=ConvertTo-KdCanonical $p.Value}
        return $map
    }
    return $Value
}
function Get-KdDigest($Value) {
    $sha=[Security.Cryptography.SHA256]::Create()
    try{
        $data=[Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject (ConvertTo-KdCanonical $Value) -Depth 30 -Compress))
        return [BitConverter]::ToString($sha.ComputeHash($data)).Replace('-','')
    }finally{$sha.Dispose()}
}
function Get-KdSettingsHash($Settings,[string]$Code) {
    # Ignore run-specific paths, job IDs and legacy forwarding. A direct listener is part of the service.
    $values=[ordered]@{code=$Code}
    foreach($key in @('Version','Generation222','Commander','ServerRole','Models','DefaultModel','QualityModels','WslRamGiB','GpuIndex','GpuUuids','ParallelModel','AudioCache','AuthEnabled','AsrModel','AsrLeadMs','AsrOnDemand','Diarization','DiarizationMode','RemoteLlmUrl','RemoteDiarUrl','ReanalysisUnload','EnabledFields','PromptText','MultilingualPromptText','KeepDownloads','Verify','CleanupIds','T2medTarget','CdnPort','DirectCommanderAddress','ModulePorts','Services','DisabledServices','BefundwandPrivateApache')){
        if($Settings.PSObject.Properties[$key]){$values[$key]=$Settings.$key}
    }
    if($Settings.PSObject.Properties['ModulePorts'] -and $Settings.ModulePorts.Count){$values['ModuleAddress']=$Settings.ModuleAddress}
    Get-KdDigest $values
}
function Test-KdCompleted($Marker,[string]$Key,[string]$Owner,[string]$Stamp){
    if(!(Test-Path -LiteralPath $Marker -PathType Leaf)){return $false}
    try{
        $m=Read-Json $Marker
        return ($m.Schema -eq 1 -and $m.Key -eq $Key -and $m.Owner -eq $Owner -and $m.Stamp -eq $Stamp)
    }catch{return $false}
}
function Save-KdCompleted($Marker,[string]$Key,[string]$Owner,[string]$Stamp){
    Write-Json $Marker @{Schema=1;Key=$Key;Owner=$Owner;Stamp=$Stamp}
}
function Get-KdServiceKey($Settings,[string]$Server,$InputData) {
    $files=@('VERSION','linux-payload.tar','suite.tar.gz','KienzleDokuService.exe','windows\Service.ps1','windows\Migration.ps1','windows\MigrationDisk.cs','windows\Engine.ps1','windows\CommanderNetwork.ps1','windows\SetupProgress.ps1','windows\ModuleFirewall.ps1','windows\Core.psm1','models.json','audio-files.json','audio-turbo-files.json','windows\suite_wsl.py')
    $ids=@(foreach($name in $files){(Get-FileHash -LiteralPath (Join-Path $Server $name) -Algorithm SHA256).Hash})
    $plans=@(foreach($item in @($InputData.service_pins | Where-Object {$_})){[string]$item.sha256})
    $actions=@{}
    foreach($p in $InputData.role_actions.services.PSObject.Properties){
        if($p.Value -and $p.Value -ne 'keep'){$actions[$p.Name]=$p.Value}
    }
    $plan=Get-KdDigest @($ids,$plans,$actions,$InputData.module_secrets,$InputData.services,$InputData.hf_token,$InputData.server_token,$InputData.remote_llm_token,$InputData.remote_diar_token)
    Get-KdSettingsHash $Settings $plan
}
