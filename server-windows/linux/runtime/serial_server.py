"""Server catalogue with explicit serial and resident profiles, 32k / one slot."""
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
import argparse
import ipaddress
import json
import os
import shutil
import signal
import socket
import subprocess
import threading
import time
from urllib.parse import urlsplit

from kienzledoku_commander.config import Settings, Model, LABELS, QUALITIES
from kienzledoku_commander.errors import BackendFailure
from kienzledoku_commander.runtime import Runtime
from kienzledoku_commander.scheduler import Commander
from kienzledoku_commander.api import API
from kienzledoku_commander.ownership import owner

@dataclass(frozen=True)
class SerialModel(Model):
    backend: str = 'llama.cpp'
    gpu_layers: int = 999
    runtime_variant: str = 'default'
    mtp: bool = False
    run_config: str = ''
    batch: int | None = None
    ubatch: int | None = None

@dataclass(frozen=True)
class SerialSettings(Settings):
    reanalysis_unload: str = 'if_needed'
    gpu_uuids: dict | None = None
    profiles: dict = field(default_factory=dict)
    resident_quality: str | None = None
    quality_models: dict = field(default_factory=dict)
    auth_enabled: bool = True

    @property
    def allowed(self):
        return tuple(self.quality_models or self.profiles) if not self.remote_llm_url and "llm" in self.enabled_roles else ()

    @property
    def default(self):
        return (self.default_quality if self.default_quality != "auto" else next(iter(self.allowed), None))

    @property
    def baseline_llm(self):
        if self.remote_llm_url or 'llm' not in self.enabled_roles: return None
        if self.resident_quality is not None:
            return (("@" if self.quality_models else "") + self.resident_quality) if self.resident_quality else None
        return self.default if self.persistent(self.default) else None

    def persistent(self, quality):
        return self.profiles[self.profile_id(quality)].get('mode', 'serial') == 'parallel'

    def profile_id(self, quality):
        return quality[1:] if quality.startswith('@') else self.quality_models.get(quality, quality)

    def runtime_quality(self, quality):
        # The same installed model may be addressed by a public quality and by
        # the resident selection. Both must share one process and backend alias.
        return '@' + self.profile_id(quality) if self.quality_models else quality

    def accepts_model_option(self, value):
        return (bool(self.quality_models) and isinstance(value, str) and value.startswith('@')
                and value[1:] in self.profiles and 'llm' in self.enabled_roles)

    def record_models(self):
        if not self.quality_models:
            return []
        options = []
        available = {mid for mid, profile in self.profiles.items() if Path(profile['path']).is_file()}
        resident = self.profile_id(self.baseline_llm or self.default)
        for mid, profile in self.profiles.items():
            if mid not in available:
                continue
            grade = self.model_grade(mid)
            label = LABELS.get(grade, 'Modell') + ' · ' + profile['label']
            fallback = self.fallback('@' + mid)
            options.append(dict(id='@' + mid, label=label, model_id=mid, model_label=profile['label'],
                                default=mid == resident, persistent=self.persistent('@' + mid),
                                fallback=fallback if fallback and fallback[1:] in available else None))
        return options

    def quality(self, value=None):
        q = self.default if value is None else value
        if isinstance(q, str) and (q in self.allowed or self.profile_id(q) in self.profiles): return q
        return super().quality(value)

    def model_grade(self, mid):
        return self.profiles[mid].get('grade') or next((q for q, key in self.quality_models.items() if key == mid), None)

    def fallback(self, quality):
        if self.accepts_model_option(quality):
            grade = self.model_grade(self.profile_id(quality))
            lower = self.fallback(grade) if grade else None
            if lower:
                mid = self.quality_models[lower]
                if Path(self.profiles[mid]['path']).is_file():
                    return '@' + mid
            return None
        if self.quality_models:
            grades = ('basis', 'gruendlich', 'sehr_gruendlich')
            before = grades[:grades.index(quality)] if quality in grades else ()
            return next((q for q in reversed(before) if q in self.allowed), None)
        if 'fallbacks' in self.profiles[quality]:
            return next((q for q in self.profiles[quality]['fallbacks'] if q != quality and q in self.allowed),None)
        # Larger selections may fall back only to an installed 9B model.
        order = ('sehr_gruendlich','gruendlich','basis')
        candidates = order[order.index(quality)+1:] if quality in order else ('gruendlich','basis')
        return next((q for q in candidates if q in self.allowed),None)

    def model(self, quality):
        quality = self.quality(quality)
        p = self.profiles[self.profile_id(quality)]
        return SerialModel(quality=quality,path=p['path'],context=p['context'],slots=p['slots'],kv=p['kv'],
                           model_id=self.profile_id(quality),label=p['label'],backend=p['backend'],gpu_layers=p['gpu_layers'],run_config=p.get('run_config',''),
                           runtime_variant=p.get('runtime_variant','default'),mtp=p.get('mtp',False),
                           batch=p.get('batch'),ubatch=p.get('ubatch'))

    def validate(self):
        if self.reanalysis_unload not in ('if_needed','always'):
            raise ValueError('Unbekannte Speicherstrategie für Nachanalysen.')
        if type(self.tier) is not int or self.tier < (1 if self.gpu_uuids is not None else 4) or (self.gpu_uuids is None and self.tier > 128):
            raise ValueError('Ungültiger physischer VRAM-Wert.')
        # Preserve all original transport, queue, path and timeout checks.
        common = {f.name:getattr(self,f.name) for f in fields(Settings)}
        common.update(tier=8,default_quality='auto')
        Settings(**common).validate()
        ipaddress.ip_address(self.host)
        if 'llm' in self.enabled_roles and not self.remote_llm_url and (not self.profiles or self.profile_id(self.default) not in self.profiles):
            raise ValueError('Standardmodell fehlt.')
        if self.resident_quality is not None:
            if not isinstance(self.resident_quality,str) or (self.resident_quality and self.resident_quality not in self.profiles):
                raise ValueError('Parallelmodell fehlt.')
            selected=[q for q,p in self.profiles.items() if p.get('mode','serial') == 'parallel']
            if selected != ([self.resident_quality] if self.resident_quality else []):
                raise ValueError('Genau das ausgewählte Parallelmodell darf als parallel konfiguriert sein.')
        if set(self.quality_models) - {'basis','gruendlich','sehr_gruendlich'} or any(v not in self.profiles for v in self.quality_models.values()):
            raise ValueError('Ungültige Stufenzuordnung.')
        for quality,p in self.profiles.items():
            if not isinstance(quality,str) or not quality.replace('_','').isalnum():
                raise ValueError('Ungültige Modell-ID.')
            if not Path(p['path']).is_absolute() or p['context'] not in (8192,32768) or p['slots'] != 1:
                raise ValueError('Nur hinterlegte 8k-/32k-Ein-Slot-Profile verwenden.')
            variant = p.get('runtime_variant','default')
            if variant not in ('default','prism','qwen4') or type(p.get('mtp',False)) is not bool:
                raise ValueError('Unbekannte LLM-Laufzeit oder MTP-Einstellung.')
            if p.get('mtp') and variant != 'qwen4':
                raise ValueError('MTP erfordert die Qwen4-Laufzeit.')
            if p['backend'] not in ('llama.cpp','strata') or p['kv'] not in ('q8_0','int8'):
                raise ValueError('Unbekanntes Backend oder KV-Format.')
            if type(p['gpu_layers']) is not int or not 0 <= p['gpu_layers'] <= 999:
                raise ValueError('Ungültiges GPU-Layer-Limit.')
            if p.get('mode','serial') not in ('serial','parallel'):
                raise ValueError('Ungültige Betriebsart.')
            minimum=p.get('parallel_vram_mib',{'basis':16128,'gruendlich':20224}.get(quality))
            if self.gpu_uuids is None and p.get('mode','serial') == 'parallel' and (type(minimum) is not int or minimum <= 0 or self.tier*1024 < minimum):
                raise ValueError('Kein freigegebenes Parallelprofil für dieses Modell/VRAM.')
            if 'fallbacks' in p and (not isinstance(p['fallbacks'],list) or any(not isinstance(q,str) for q in p['fallbacks'])):
                raise ValueError('Ungültige Modell-Fallbacks.')
            if p['backend']=='strata' and not Path(p.get('run_config','')).is_absolute():
                raise ValueError('Strata benötigt eine vorbereitete Startkonfiguration.')
            if quality not in QUALITIES:
                LABELS[quality] = p['label']
        return self

class SerialCommander(Commander):
    def _alternate_analysis(self, job):
        return (job is not None and job.role == 'llm' and job.payload.get('reanalysis')
                and not self.settings.remote_llm_url and self.settings.gpu_uuids is not None
                and self.settings.runtime_quality(job.quality) != self.settings.baseline_llm)

    def _start_change(self, desired, selected=None):
        # Release only the old LLM first. Audio remains available while measuring
        # actual free memory on the target GPU, without estimating reclaimed VRAM.
        if (self._alternate_analysis(selected) and self.settings.reanalysis_unload == 'if_needed'
                and selected.audio_fits is None and not self._uncertain):
            if (self._transition or time.monotonic() < self._retry_at
                    or any(j.role == 'llm' for j in self._active.values())):
                return False
            target = dict(self._loaded, llm=None)
            self._planned = None
            self._blocked = {'llm'}
            self._transition = True
            self._change_target = target
            self._phase = 'preparing_model'
            future = self._changes.submit(self._measure_after_llm, selected, target)
            future.add_done_callback(lambda result: self._changed(target, selected, result))
            return True
        return super()._start_change(desired, selected)

    def _perform_change(self, desired, force, selected=None):
        with self._condition:
            if self._alternate_analysis(selected) and self._loaded['asr'] and not desired['asr']:
                self._resume_asr = True
        super()._perform_change(desired, force, selected)

    def _publish(self, role, value):
        with self._condition:
            if role == 'asr' and value:
                self._resume_asr = False
            super()._publish(role, value)

    def _measure_after_llm(self, job, target):
        self._perform_change(target, False, job)
        profile = self.settings.profiles[self.settings.profile_id(job.quality)]
        needed = profile.get('vram_mib')
        fits = False
        if type(needed) is int and needed > 0:
            try:
                free = self.runtime.free_llm_vram()
                fits = free >= needed + 1024
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        with self._condition:
            job.audio_fits = fits

    def _desired(self, job):
        if not self._alternate_analysis(job):
            return super()._desired(job)
        devices = self.settings.gpu_uuids
        desired = dict(self._loaded, llm=job.quality)
        if not job.audio_fits:
            # In always mode audio follows its normal switching policy even
            # across cards. In pressure mode separate cards keep their workers.
            always = self.settings.reanalysis_unload == 'always'
            if always or devices.get('asr') == devices.get('llm'):
                desired['asr'] = False
            if (always or devices.get('diar') == devices.get('llm')) and self.settings.diarization_mode != 'resident':
                desired['diar'] = False
        if self.settings.diarization_mode == 'serial':
            desired['diar'] = False
        return self._runtime_target(desired)

    def status(self):
        value=super().status()
        loaded=value['loaded']['llm']
        value.update(resident_quality=self.settings.resident_quality if self.settings.resident_quality is not None else self.settings.baseline_llm,
            loaded_llm_label=self.settings.model(loaded).label if loaded else None,
            loaded_llm_mode=('parallel' if self.settings.persistent(loaded) else 'serial') if loaded else None,
            asr_on_demand=self.settings.asr_on_demand)
        return value

    def _baseline_legacy(self):
        return {'asr': 'asr' in self.settings.enabled_roles and (not self.settings.asr_on_demand or self._loaded['asr'] or getattr(self, '_resume_asr', False)),'diar':self.settings.baseline_llm is not None,
                'llm':self.settings.baseline_llm}

    def _desired_legacy(self,job):
        if job.role=='llm' and self.settings.remote_llm_url: return dict(self._loaded)
        if job.role=='llm':
            if self.settings.persistent(job.quality):
                return {'asr':True,'diar':True,'llm':job.quality}
            return {'asr':False,'diar':False,'llm':job.quality}
        if job.role=='diar' and self.settings.baseline_llm is None:
            return {'asr':False,'diar':True,'llm':None}
        desired = self._baseline()
        desired[job.role] = True
        return desired

def model_command(settings,spec,quality):
    address=urlsplit(settings.llm_url)
    if spec.backend=='strata':
        return ['/opt/kienzledoku-strata/bin/strata','serve','--profile',spec.run_config,
                '--host',address.hostname,'--port',str(address.port),'--parallel','1','--offline','--quiet']
    batches = ['--batch-size', str(spec.batch), '--ubatch-size', str(spec.ubatch)] if spec.batch and spec.ubatch else []
    binary = settings.llama_binary
    options = []
    if spec.runtime_variant != 'default':
        binary += '-' + spec.runtime_variant
    if spec.runtime_variant == 'qwen4':
        options += ['--load-mode','mmap','--lazy-mode','on','-ot','per_layer_token_embd=CPU','--cache-ram','0']
        if spec.mtp:
            options += ['--spec-type','draft-mtp','--spec-draft-n-max','3']
    return [binary,'--model',spec.path,'--alias',quality,
            '--host',address.hostname,'--port',str(address.port),
            '--parallel','1','--ctx-size',str(spec.context),'--n-gpu-layers',str(spec.gpu_layers),
            '--reasoning','off','--reasoning-format','deepseek',
            '--chat-template-kwargs','{"enable_thinking":false}',
            '--no-mmproj','--jinja','--cache-type-k',spec.kv,'--cache-type-v',spec.kv,
            '--flash-attn','on','--fit','off',*batches,'--cont-batching','--top-k','40',
            '--top-p','0.95','--min-p','0.05','--repeat-penalty','1.0',*options,'--log-disable']

class SerialRuntime(Runtime):
    def free_llm_vram(self):
        gpu = self.settings.gpu_uuids['llm']
        raw = subprocess.check_output(
            [shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi', '-i', gpu,
             '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
            timeout=3, text=True, stderr=subprocess.DEVNULL)
        return int(raw.strip())

    def infer(self,job):
        if job.role=='llm' and not self.settings.remote_llm_url and self.settings.model(job.quality).backend=='strata':
            request=dict(job.payload['llm'])
            request.update(chat_template_kwargs={'enable_thinking':False},reasoning_effort='none')
            job=replace(job,payload=dict(job.payload,llm=request))
        return super().infer(job)

    def load_llm(self,quality):
        if self._shutdown.is_set():raise BackendFailure('Commander wird beendet.')
        if self.process is not None:
            if self.model==quality and self.process.poll() is None:
                return
            raise BackendFailure('Vorheriges LLM muss freigegeben sein.')
        spec=self.settings.model(quality)
        if not Path(spec.path).is_file():
            raise BackendFailure('Modelldatei fehlt.')
        address=urlsplit(self.settings.llm_url)
        try:
            with socket.create_connection((address.hostname,address.port),timeout=.2):
                raise BackendFailure('Interner LLM-Port bereits belegt.')
        except OSError:
            pass
        device = (self.settings.gpu_uuids or {}).get('llm', self.settings.gpu_index)
        env=dict(os.environ,CUDA_VISIBLE_DEVICES=str(device))
        try:
            self.process=subprocess.Popen(model_command(self.settings,spec,quality),env=env,
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            deadline=time.monotonic()+self.settings.load_timeout
            while time.monotonic()<deadline and not self._shutdown.is_set():
                if self.process.poll() is not None:
                    raise BackendFailure('LLM-Start fehlgeschlagen.')
                try:
                    health=self._http(self.settings.llm_url+'/health',timeout=2)
                    props=self._http(self.settings.llm_url+'/props',timeout=2)
                    if (health.get('status')=='ok' and
                        Path(props.get('model_path','')).resolve()==Path(spec.path).resolve() and
                        props.get('total_slots')==1 and
                        props.get('default_generation_settings',{}).get('n_ctx')==spec.context):
                        self.backend_build=props.get('build_info')
                        self.model=quality
                        return
                except BackendFailure:
                    pass
                time.sleep(.2)
            raise BackendFailure('LLM-Startzeit überschritten.')
        except (OSError,BackendFailure):
            self.stop_llm()
            raise BackendFailure('LLM konnte nicht bereitgestellt werden.') from None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',required=True,type=Path)
    parser.add_argument('--check-config',action='store_true')
    args=parser.parse_args()
    config = json.loads(args.config.read_text())
    uuids = config.get('gpu_uuids') or {}
    if uuids and not args.check_config:
        # Resolve the current index for telemetry. CUDA assignment always uses the UUID.
        device = next(uuids[role] for role in ('llm','asr','diar') if role in uuids)
        config['gpu_index'] = int(subprocess.check_output(
            [shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi','-i',device,'--query-gpu=index','--format=csv,noheader,nounits'],text=True).strip())
    settings=SerialSettings(**config).validate()
    if args.check_config:
        print(json.dumps({'default':settings.default,'allowed':settings.allowed,
                          'resident_quality':settings.baseline_llm,
                          'modes':{q:settings.profiles[settings.profile_id(q)].get('mode','serial') for q in settings.allowed}}));return
    with owner(settings.control_dir):
        commander=SerialCommander(settings,SerialRuntime(settings))
        try:
            server=API((settings.host,settings.port),commander)
            def stop(*_):
                threading.Thread(target=server.shutdown,daemon=True).start()
            signal.signal(signal.SIGTERM,stop)
            signal.signal(signal.SIGINT,stop)
            try:
                server.serve_forever()
            finally:
                server.server_close()
        finally:
            commander.close()

if __name__=='__main__':
    main()
