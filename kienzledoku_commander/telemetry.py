"""Additive local runtime contract. Reports only allow-listed worker metadata."""
import os
import platform
import re
import shutil
import time
from pathlib import Path

from .errors import CommanderError
from .hardware import HardwareProbe, timestamp
from .memory_probe import collect_memory, counter


def identifier(value):
    return value if isinstance(value,str) and re.fullmatch(r'[\w@.+:-]{1,100}(?:/[\w.+-]{1,100})?',value) else None


def local_view(cmd):
    with cmd._condition:
        status = cmd.status()
        target = dict(cmd._change_target or {}) if cmd._transition else {}
        bench = cmd._benchmark or {}
        return status, target, bench.get('quality')


def process_id(proc):
    return proc.pid if proc is not None and proc.poll() is None else None


def component_info(cmd):
    cfg, runtime = cmd.settings, cmd.runtime
    status, target, requested = local_view(cmd)
    parts, roots, allocators = {}, {}, {}
    for role in ('commander', *cfg.enabled_roles):
        if role in ('diar','llm') and getattr(cfg,'remote_'+role+'_url'):
            continue
        loaded = status['loaded'].get(role)
        state = 'ready' if role=='commander' else status['services'][role]['state']
        state = {'standby':'unloaded','busy':'working'}.get(state,state)
        worker = {}
        pid = None
        cfg_id = label = actual = backend = version = precision = device = None
        if role == 'commander':
            from .benchmark import VERSION
            pid, backend, version, device = os.getpid(), 'CPython', platform.python_version(), 'cpu'
            cfg_id = actual = 'kienzledoku-commander'
            label = 'KienzleDoku Commander ' + VERSION
        elif role == 'llm':
            pid = process_id(getattr(runtime,'process',None))
            quality = (getattr(runtime,'model',None) if pid else None) or target.get(role) or loaded or requested or cfg.default
            if quality:
                spec = cfg.model(quality)
                cfg_id = identifier(spec.model_id) or identifier(quality)
                label = spec.label
                backend = getattr(spec,'backend','llama.cpp')
                if pid and getattr(runtime,'model',None)==quality:
                    build = getattr(runtime,'backend_build',None)
                    version = build if isinstance(build,str) and re.fullmatch(r'[a-zA-Z0-9 ()._+-]{1,80}',build) else None
                    actual = cfg_id  # load_llm checked the owned backend's /props.model_path
                    match = re.search(r'(?:IQ|Q)\d+(?:_[A-Z0-9]+)*',Path(spec.path).stem,re.I)
                    precision = match.group().upper() if match else None
            if not actual and state in ('ready','working'):
                state = 'unknown'
            device = 'metal' if cfg.platform=='macos' else 'cuda'
        else:
            path = getattr(cfg,role+'_model_path','')
            cfg_id = identifier(Path(path).name) if path else None
            cfg_id = {'whisper':'large-v3','whisper-large-v3-mlx':'large-v3',
                      'whisper-turbo':'large-v3-turbo','whisper-turbo-8bit-mlx':'large-v3-turbo',
                      'pyannote':'pyannote/speaker-diarization-community-1',
                      'pyannote-community-1':'pyannote/speaker-diarization-community-1'}.get(cfg_id,cfg_id)
            label = {'large-v3':'Whisper Large v3','large-v3-turbo':'Whisper Large v3 Turbo',
                     'pyannote/speaker-diarization-community-1':'pyannote Community-1'}.get(cfg_id,cfg_id)
            try:
                if cfg.platform=='macos':
                    proc = getattr(runtime,'worker_processes',{}).get(role)
                    pid = process_id(proc)
                    if pid:
                        cached = getattr(runtime,'worker_metadata',{}).get(role)
                        if cached and cached[0] is proc:
                            worker = cached[1]  # Same live child; allocator readings are never cached.
                        reply = runtime._http(getattr(cfg,role+'_url')+'/health', timeout=.20)
                        if reply.get('pid') == pid and reply.get('ok') is True:
                            worker = reply
                elif hasattr(runtime,'control'):
                    worker = runtime.control(role,'status')
                    pid = worker.get('pid')
                    if type(pid) != int or pid <= 0:
                        worker, pid = {}, None
            except (CommanderError, OSError, ValueError):
                pass
            ready = worker.get('resident',worker.get('ready')) is True and worker.get('loaded',True) is True
            if worker and ready:
                state = 'working' if worker.get('active') or state=='working' else 'ready'
                actual = identifier(worker.get('actual_model'))
            elif worker.get('changing'):
                state = 'loading' if target.get(role) else 'unloading'
            elif state in ('ready','working'):
                state = 'unloaded' if worker else 'unknown'
            backend = identifier(worker.get('backend'))
            version = identifier(worker.get('backend_version'))
            precision = identifier(worker.get('precision')) if ready else None
            device = identifier(worker.get('device',worker.get('shared_device')))
            if type(worker.get('allocator_bytes'))==int and worker['allocator_bytes']>=0:
                allocators[role] = worker['allocator_bytes']
        roots[role] = pid
        parts[role] = dict(state=state,configured_model=cfg_id,label=label,actual_model=actual,
                           identity_source='worker_confirmed' if actual and role!='commander' else
                           'commander' if role=='commander' else 'configured_only' if cfg_id else 'unavailable',
                           backend=backend,backend_version=version,precision=precision,
                           precision_source=('model_filename' if role=='llm' else 'worker') if precision else None,
                           devices=[device] if device else [], measured_at=timestamp())
    return parts,roots,allocators


def components(cmd):
    parts,_,_ = component_info(cmd)
    cfg = cmd.settings
    assigned = getattr(cfg,'gpu_uuids',None) or {}
    if assigned and cfg.platform=='linux':
        probe = HardwareProbe()
        tool = shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi'
        lines = probe._command([tool,'--query-gpu=index,uuid','--format=csv,noheader,nounits'],time.monotonic()+.6)
        mapping = {}
        for line in lines.decode(errors='replace').splitlines():
            index, sep, uuid = line.partition(',')
            if sep and index.strip().isdigit():
                mapping[uuid.strip()] = 'nvidia:'+index.strip()
        for role,component in parts.items():
            component['assigned_gpu'] = mapping.get(assigned.get(role))
    return dict(schema_version=1,measured_at=timestamp(),components=parts)


def memory(cmd):
    before,roots,allocators = component_info(cmd)
    result = collect_memory(roots)
    after,roots_after,_ = component_info(cmd)
    for role, entry in result['components'].items():
        first, last = before[role],after[role]
        stable = (roots[role]==roots_after[role] and first['actual_model']==last['actual_model']
                  and first['configured_model']==last['configured_model'] and first['state']==last['state'])
        if not stable:
            entry['ram'] = counter(None,entry['ram']['source'],'component_changed_during_sample')
            entry['gpus'] = {k:counter(None,v['source'],'component_changed_during_sample') for k,v in entry['gpus'].items()}
        elif role in allocators and result['unified_memory']:
            entry['gpus']['metal:0'] = counter(allocators[role],'mlx.active_memory' if role=='asr' else 'torch.mps.current_allocated_memory')
        entry.update(state=first['state'] if stable else 'changing',actual_model=first['actual_model'] if stable else None,
                     configured_model=first['configured_model'],identity_source=first['identity_source'] if stable else 'unavailable')
    result['schema_version'] = 1
    return result
