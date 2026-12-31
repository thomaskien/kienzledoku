# Pure configuration mapping, shared by the bridge and portable regression tests.
function New-WizardServerConfig($InputConfig,$Previous,$Hardware,[string]$State,[string]$Version,$Catalog) {
    $ui=$InputConfig
    $cfg=[ordered]@{}
    if($Previous){foreach($p in $Previous.PSObject.Properties){$cfg[$p.Name]=$p.Value}}
    $cfg.Version=$Version;$cfg.Models=@($ui.selected_models);$cfg.DefaultModel=[string]$ui.default_model
    $cfg.WslRamGiB=[int]$ui.wsl_ram_gib;$cfg.Mode='selected'
    $cfg.ParallelModel=if($ui.memory_mode -eq 'parallel'){[string]$ui.parallel_model}else{''}
    $strategy=if($ui.PSObject.Properties['reanalysis_unload']){[string]$ui.reanalysis_unload}elseif($cfg.Contains('ReanalysisUnload')){$cfg.ReanalysisUnload}else{'if_needed'}
    if($strategy -notin @('if_needed','always')){throw 'Ungültige Speicherstrategie für die Nachanalyse.'}
    $cfg.ReanalysisUnload=$strategy
    $cfg.AudioCache=[string]$ui.audio_cache;$cfg.GpuIndex=[int]$ui.gpu_index
    $cfg.CacheDirectory=[IO.Path]::GetFullPath($ui.cache_directory)
    $cfg.InstallDirectory=[IO.Path]::GetFullPath($ui.install_directory)
    $cfg.Sources=@($ui.sources -split '\r?\n'|ForEach-Object{$_.Trim()}|Where-Object{$_})
    $cfg.StateDirectory=$State;$cfg.TokenFile=Join-Path $State 'hf.token'
    $cfg.NetworkMode=[string]$ui.network;$cfg.NetworkAddress=if($ui.network -eq 'lan'){[string]$ui.listen_host}else{''}
    # Windows 11 22H2+ supports mirrored networking in the dedicated WSL service account.
    $cfg.DirectCommanderAddress=if($cfg.NetworkMode -eq 'lan' -and $Hardware.Build -ge 22621){$cfg.NetworkAddress}else{''}
    $cfg.NetworkRemove=$false;$cfg.Autostart=[bool]$ui.autostart;$cfg.StartAfterInstall=$true
    $cfg.Verify=[bool]$ui.verify;$cfg.VerifyModelFiles=[bool]$ui.verify_models
    $cfg.CleanupModelStaging=[bool]$ui.cleanup_staging;$cfg.ForceModelVerification=($ui.verify_models -and $ui.recheck_models)
    $cfg.AuthEnabled=[bool]$ui.auth_enabled;$cfg.AsrOnDemand=([bool]$ui.asr_on_demand -and $ui.memory_mode -eq 'serial')
    $lead=if($ui.PSObject.Properties['asr_lead_ms']){$ui.asr_lead_ms}elseif($cfg.Contains('AsrLeadMs')){$cfg.AsrLeadMs}else{4000}
    if(($lead -isnot [int] -and $lead -isnot [long]) -or $lead -notin @(700,2000,4000,6000,8000)){throw 'Ungültiger Whisper-Vorlauf.'}
    $cfg.AsrLeadMs=[int]$lead
    $cfg.DiarizationMode=[string]$ui.diarization_mode;$cfg.RemoteLlmUrl=[string]$ui.remote_llm_url
    $cfg.ServerRole=if($ui.server_role){[string]$ui.server_role}else{'full'};$cfg.AsrModel=if($ui.asr_model){[string]$ui.asr_model}else{'large-v3'};$cfg.Diarization=if($null -ne $ui.diarization){[bool]$ui.diarization}else{$true}
    $cfg.RemoteDiarUrl=[string]$ui.remote_diar_url;$cfg.RemoteDiarTokenFile=Join-Path $State 'remote-diar.token'
    if($ui.server_role -in @('asr','diar') -or $ui.remote_llm_url){$cfg.Models=@();$cfg.DefaultModel='';$cfg.ParallelModel=''}
    $cfg.RemoteLlmTokenFile=Join-Path $State 'remote-llm.token'
    $cfg.CommanderTokenFile=Join-Path $State 'installer-commander.token'
    $cfg.EnabledFields=@($ui.fields);$cfg.QualityModels=$ui.quality_models;$cfg.PromptText=[string]$ui.prompt
    if($ui.multilingual_prompt){$cfg.MultilingualPromptText=[string]$ui.multilingual_prompt}
    $cfg.AdminRetryId=[guid]::NewGuid().ToString('N')
    $assigned=$null -ne $ui.PSObject.Properties['gpu_uuids']
    if($assigned){
        $mapping=[ordered]@{}
        foreach($role in @(Get-LocalGpuRoles ([pscustomobject]$cfg))){$property=$ui.gpu_uuids.PSObject.Properties[$role];$mapping[$role]=if($property){[string]$property.Value}else{''}}
        $cfg.GpuUuids=[pscustomobject]$mapping
        $gpu=Resolve-AssignedGpus ([pscustomobject]$cfg) $Hardware
        $cfg.GpuIndex=if($gpu){$gpu.Index}else{0}
    }else{
        $cfg.Remove('GpuUuids')
        $gpu=$Hardware.Gpus|Where-Object{$_.Index -eq $cfg.GpuIndex}
        if(!$gpu){throw 'Ausgewählte NVIDIA-GPU fehlt.'}
    }
    $vram=if($gpu){$gpu.VramMiB}else{0}
    $cfg.Profiles=Get-ProfilePlan $Catalog $cfg.Models $cfg.DefaultModel $cfg.Mode $vram $cfg.WslRamGiB $cfg.AudioCache $cfg.ParallelModel -AdvisoryVram:$assigned
    return [pscustomobject]$cfg
}
Export-ModuleMember -Function New-WizardServerConfig
