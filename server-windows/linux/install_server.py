#!/usr/bin/env python3
"""Server-only installation inside the installer's own Ubuntu 24.04 WSL2 instance."""
import argparse
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import pwd
import secrets
import shutil
import subprocess
import sys
import time
import traceback

from model_verification import VerificationCache
from native_gpu import enabled_roles, local_role, primary_gpu, native_catalog, valid_uuid
from kienzledoku_linux_runtime import ubuntu_version, ensure_python, ensure_venv

ROOT = Path(__file__).resolve().parent
VERSION = ((ROOT if (ROOT/'VERSION').is_file() else ROOT.parent)/'VERSION').read_text().strip()
BASE = Path('/opt/kienzledoku-server')
APP = BASE / 'runtime'
STATE = Path('/var/lib/kienzledoku-server')
CONFIG = Path('/etc/kienzledoku-server')
USER = 'kienzledoku-ai'
UNITS = ['kienzledoku-commander.service', 'kienzlefon-ai-asr-backend.service', 'kienzlefon-ai-diarization.service']
LLAMA_REVISION = 'aedb2a5e9ca3d4064148bbb919e0ddc0c1b70ab3'
WHEEL_SHA = 'f11ff4c74f3efe11d09b50a08cfd6c33ed74fed4a397429d70254ada3feeeda6'
VERIFICATIONS = None
CURRENT_STEP = 'initializing'
CURRENT_COMMAND = []

def run(argv, **kwargs):
    global CURRENT_COMMAND
    CURRENT_COMMAND = list(map(str, argv))
    print('+ ' + ' '.join(map(str, argv)), flush=True)
    return subprocess.run(list(map(str, argv)), check=True, **kwargs)

def capture(argv):
    global CURRENT_COMMAND
    CURRENT_COMMAND = list(map(str, argv))
    return subprocess.check_output(list(map(str, argv)), text=True).strip()

def write(path, value, mode=0o644):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.new')
    with temp.open('w', encoding='utf-8') as f:
        os.fchmod(f.fileno(), mode); f.write(value)
    temp.replace(path)

def save(name, value):
    write(STATE / name, json.dumps(value, indent=2) + '\n', 0o600)

def file_valid(path, entry):
    if VERIFICATIONS is not None:
        return VERIFICATIONS.check(path, entry)
    path = Path(path)
    if not path.is_file() or path.stat().st_size != entry['bytes']:
        return False
    sha = entry.get('sha256')
    h = hashlib.sha256() if sha else hashlib.sha1()
    if not sha:
        if not entry.get('git_blob_sha1'): raise ValueError('Prüfsumme fehlt.')
        h.update(f'blob {path.stat().st_size}\0'.encode())
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8*1024*1024), b''): h.update(block)
    return h.hexdigest() == (sha or entry['git_blob_sha1'])

def catalog(cfg=None):
    if cfg is not None and 'GpuUuids' in cfg:
        return native_catalog(ROOT)
    return json.loads((ROOT / 'models.json').read_text())


def check_assignments(cfg):
    if 'GpuUuids' not in cfg:
        return
    assignments = cfg['GpuUuids']
    expected = {role for role in enabled_roles(cfg) if local_role(cfg, role)}
    if (not isinstance(assignments, dict) or
            set(assignments) != expected or not all(valid_uuid(uid) for uid in assignments.values())):
        raise ValueError('Ungültige GPU-Zuordnung für lokale Komponenten.')


def selected_hardware(cfg):
    check_assignments(cfg)
    if 'GpuUuids' not in cfg:
        return hardware(cfg['GpuIndex'])
    devices = {}
    for role, uid in cfg['GpuUuids'].items():
        if uid not in devices:
            try:
                devices[uid] = hardware(uid)
            except (OSError, subprocess.CalledProcessError) as exc:
                raise ValueError(f'Die NVIDIA-GPU für {role} ({uid}) ist im Server nicht erreichbar. Treiber und GPU-Zuordnung prüfen.') from exc
    if devices:
        return devices[primary_gpu(cfg)]
    return dict(vram_mib=0, ram_bytes=host_ram())


def selected_units(cfg):
    return [UNITS[0]]+([UNITS[1]] if local_role(cfg,'asr') else [])+([UNITS[2]] if local_role(cfg,'diar') else [])

def audio_files(cfg):
    entries=json.loads((ROOT/'audio-files.json').read_text())
    result=[e for e in entries if e['path'].startswith('pyannote/') and local_role(cfg,'diar')]
    if local_role(cfg,'asr'):
        if cfg.get('AsrModel','large-v3')=='turbo-int8':
            result+=json.loads((ROOT/'audio-turbo-files.json').read_text())
        else:result += [e for e in entries if e['path'].startswith('whisper/') and ('GpuUuids' not in cfg or e['path']!='whisper/large-v3.pt')]
    return result

def validate_config(cfg, vram_mib):
    choices = catalog(cfg)
    check_assignments(cfg)
    if cfg['WslRamGiB'] not in (16,24,28,32): raise ValueError('Ungültiges RAM-Limit.')
    if local_role(cfg,'llm') and cfg['DefaultModel'] not in cfg['Models']: raise ValueError('Standardmodell fehlt.')
    if cfg['AudioCache'] not in ('ram','disk'): raise ValueError('Ungültiger Audiocache.')
    if cfg.get('ServerRole','full') not in ('full','asr','llm','llm_diar','diar'): raise ValueError('Ungültige Serverrolle.')
    if cfg.get('AsrModel','large-v3') not in ('large-v3','turbo-int8'): raise ValueError('Ungültiges Whisper-Modell.')
    lead = cfg.get('AsrLeadMs', 4000)
    if type(lead) is not int or lead not in (700, 2000, 4000, 6000, 8000): raise ValueError('Ungültiger Whisper-Vorlauf.')
    if not enabled_roles(cfg): raise ValueError('Mindestens ein Dienst muss aktiv sein.')
    if 'GpuUuids' not in cfg and vram_mib < 7936:
        if cfg.get('ParallelModel') or not cfg.get('AsrOnDemand',False) or cfg.get('DiarizationMode')!='serial':
            raise ValueError('Unter 8 GB VRAM verschärft seriell mit serieller Sprechertrennung wählen.')
        if local_role(cfg,'asr') and cfg.get('AsrModel')!='turbo-int8':
            raise ValueError('Unter 8 GB VRAM Whisper large-v3-turbo int8 wählen.')
    if cfg.get('ReanalysisUnload','if_needed') not in ('if_needed','always'):
        raise ValueError('Ungültige Speicherstrategie für die Nachanalyse.')
    if cfg.get('DiarizationMode') not in (None,'resident','with_asr','serial'): raise ValueError('Ungültige Speichernutzung der Sprechertrennung.')
    if (local_role(cfg,'llm') and not cfg['Models']) or len(cfg['Models']) != len(set(cfg['Models'])): raise ValueError('Ungültige Modellauswahl.')
    if len({choices[key]['quality'] for key in cfg['Models']}) != len(cfg['Models']): raise ValueError('Modell-IDs müssen eindeutig sein.')
    if 'ParallelModel' in cfg:
        parallel=cfg['ParallelModel']
        if not isinstance(parallel,str) or (parallel and parallel not in cfg['Models']): raise ValueError('Parallelmodell fehlt.')
        configured=[key for key in cfg['Models'] if cfg['Profiles'][key]['Mode']=='parallel']
        if configured != ([parallel] if parallel else []): raise ValueError('Parallelkonfiguration stimmt nicht mit der Auswahl überein.')
    for key in cfg['Models']:
        item = choices[key]
        profile = cfg['Profiles'][key]
        if profile['Mode'] not in ('serial','parallel'): raise ValueError('Ungültige Betriebsart.')
        if 'GpuUuids' not in cfg:
            minimum = item['serial_vram_mib'] if profile['Mode']=='serial' else item['parallel_vram_mib']
            if minimum is None or vram_mib < minimum: raise ValueError('GPU reicht für ausgewähltes Profil nicht: '+key)
        if cfg['WslRamGiB']<item.get('ram_audio_min_wsl_gib',0) and cfg['AudioCache']!='disk':
            raise ValueError(item['label']+' benötigt bei diesem WSL-RAM-Limit den Whisper-SSD-Sparmodus.')
    return cfg

def host_ram():
    return int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemTotal:')))*1024


def hardware(gpu):
    smi = shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi'
    raw = capture([smi,'-i',gpu,'--query-gpu=name,memory.total,compute_cap,driver_version','--format=csv,noheader,nounits'])
    name, size, cc, driver = [s.strip() for s in raw.split(',')]
    if float(cc)<7.5: raise ValueError('CUDA 13 benötigt für diesen Installer Compute Capability 7.5 oder neuer (RTX 20-Serie oder neuer).')
    return dict(name=name,vram_mib=int(size),compute_capability=cc,driver=driver,ram_bytes=host_ram())

def check_memory(cfg,hw):
    if hw['ram_bytes'] < (cfg['WslRamGiB']-1)*1024**3:
        raise ValueError('Das gewählte WSL-RAM-Limit ist noch nicht wirksam. Alle WSL-Instanzen schließen und Windows neu starten; danach fortsetzen.')

def cuda_bin():
    # Keep the existing 24.04/WSL choice. 26.04 gets a supported toolkit and
    # explicit compiler path, independent of the current /usr/local/cuda link.
    return Path('/usr/local/cuda-13.4/bin' if ubuntu_version() == '26.04' else '/usr/local/cuda/bin')

def prepare_host():
    env=dict(os.environ,DEBIAN_FRONTEND='noninteractive',PATH='/usr/lib/wsl/lib:/usr/local/cuda/bin:'+os.environ['PATH'])
    run(['apt-get','update'],env=env)
    run(['apt-get','-o','DPkg::Lock::Timeout=300','install','-y','build-essential','cmake','ninja-build','git','patch',
         'curl','ca-certificates','python3','python3-venv','python3-pip','python3-dev','ffmpeg','sudo',
         'pkg-config','libssl-dev','libcurl4-openssl-dev','espeak-ng'],env=env)
    release=ubuntu_version()
    if not (cuda_bin()/'nvcc').exists():
        keyring=STATE/'cuda-keyring.deb'
        run(['curl','--fail','--location','--retry','4','--output',keyring,
             'https://developer.download.nvidia.com/compute/cuda/repos/'+('wsl-ubuntu' if os.environ.get('WSL_DISTRO_NAME') else {'24.04':'ubuntu2404','26.04':'ubuntu2604'}[release])+'/x86_64/cuda-keyring_1.1-1_all.deb'])
        run(['dpkg','-i',keyring])
        run(['apt-get','update'],env=env)
        # Toolkit only. Linux display drivers break CUDA's WSL driver bridge.
        run(['apt-get','-o','DPkg::Lock::Timeout=300','install','-y','cuda-toolkit-'+('13-4' if release=='26.04' else '13-0')],env=env)
    try: pwd.getpwnam(USER)
    except KeyError:
        run(['useradd','--system','--user-group','--create-home','--home-dir','/var/lib/kienzledoku-ai',
             '--shell','/usr/sbin/nologin',USER])

def import_models(cfg):
    source=Path(cfg['LinuxModelSource'])
    entries=[f for key in cfg['Models'] for f in catalog(cfg)[key]['files']]
    entries+=audio_files(cfg)
    for entry in entries:
        relative=Path(entry['path'])
        if relative.is_absolute() or '..' in relative.parts: raise ValueError('Ungültiger Modellpfad.')
        target=BASE/'models'/relative
        if file_valid(target,entry): continue
        origin=Path(cfg.get('LinuxModelSources',{}).get(entry['path'],str(source/relative)))
        # Verify the new destination after copying; a second full read of the
        # source adds no integrity guarantee. Never promote an unchecked copy
        # when checksum verification is enabled.
        if not origin.is_file() or origin.stat().st_size!=entry['bytes']:
            raise ValueError('Modellquelle fehlt oder Dateigröße falsch: '+str(relative))
        print('Importiere '+str(relative),flush=True)
        target.parent.mkdir(parents=True,exist_ok=True)
        stage=target.with_name(target.name+'.part')
        if VERIFICATIONS is not None: VERIFICATIONS.forget(stage)
        shutil.copyfile(origin,stage)
        if VERIFICATIONS is not None:
            VERIFICATIONS.commit(stage,target,entry)
        else:
            if not file_valid(stage,entry): raise ValueError('Prüfsumme nach Kopieren falsch: '+str(relative))
            stage.replace(target)
    # Reconstruct an ordinary, pinned HF cache: no authenticated downloads at service start.
    for entry in entries:
        if not entry['path'].startswith('pyannote/'): continue
        hub=BASE/'models/huggingface/hub'/('models--'+entry['repository'].replace('/','--'))
        target=hub/'snapshots'/entry['revision']/entry['filename']
        target.parent.mkdir(parents=True,exist_ok=True)
        target.unlink(missing_ok=True)
        target.symlink_to(BASE/'models'/entry['path'])
        write(hub/'refs/main',entry['revision']+'\n')
    # Avoid changing ctime on every repair, invalidating all saved model proofs.
    run(['chown','-R','--from=root',USER+':'+USER,BASE/'models'])
    if VERIFICATIONS is not None and VERIFICATIONS.enabled:
        # Initial ownership changes legitimately alter ctime after verification.
        # Carry forward only the same inode, size and mtime after our own chown.
        for entry in entries:
            target=BASE/'models'/entry['path']
            after=VERIFICATIONS.fingerprint(target)
            old=VERIFICATIONS.entries.get(after['path'],{})
            before=old.get('fingerprint',{})
            if all(before.get(k)==after[k] for k in ('device','inode','bytes','mtime_ns')):
                VERIFICATIONS.remember(after,VERIFICATIONS.checksum(entry))
    # A matching verification record binds worker metadata to the exact installed weights.
    for entry in entries:
        if entry['path'] not in ('whisper/model.bin', 'whisper-turbo/model.bin'):
            continue
        weights = BASE/'models'/entry['path']
        proof = weights.parent/'.kienzledoku-verified.json'
        if VERIFICATIONS is not None and VERIFICATIONS.enabled:
            fingerprint = VERIFICATIONS.fingerprint(weights)
            record = VERIFICATIONS.entries.get(fingerprint['path'], {})
            if record.get('fingerprint') == fingerprint and record.get('checksum') == ['sha256', entry['sha256']]:
                fields = ['device','inode','bytes','mtime_ns','ctime_ns']
                import tempfile
                with tempfile.NamedTemporaryFile(mode='w', dir=proof.parent, delete=False) as stream:
                    os.fchmod(stream.fileno(), 0o644)
                    json.dump(dict(fingerprint=[fingerprint[k] for k in fields], sha256=entry['sha256']), stream)
                Path(stream.name).replace(proof)
                continue
        proof.unlink(missing_ok=True)
    if cfg.get('ModelImportId'):
        save('model-import.json',dict(run_id=cfg['ModelImportId'],verify_model_files=cfg.get('VerifyModelFiles',True),files=[dict(path=e['path'],bytes=e['bytes']) for e in entries]))

def install_audio(cfg=None, whisper_vad_patch=None):
    from locked_dependencies import install_locked
    env=dict(os.environ,HF_HUB_DISABLE_XET='1',PIP_DISABLE_PIP_VERSION_CHECK='1',PYANNOTE_METRICS_ENABLED='0')
    python=ensure_python(BASE/'python/cpython312')
    for role, lock_role in [('asr','asr'),('diarization','diar')]:
        venv=BASE/'python'/(role+'-venv'); py=venv/'bin/python'
        ensure_venv(python,venv)
        install_locked(py, ROOT/'dependency-locks'/('linux-'+lock_role+'-py312.txt'),
                       STATE/(role+'-dependencies.json'), run, env)
        if cfg is None or local_role(cfg, lock_role):
            check_env = dict(env, CUDA_VISIBLE_DEVICES=cfg['GpuUuids'][lock_role]) if cfg and 'GpuUuids' in cfg else env
            run([py,'-c','import torch; assert torch.cuda.is_available(), "CUDA fehlt"; print(torch.cuda.get_device_name(0))'],env=check_env)
    from managed_update import replace_tree
    replace_tree(ROOT/'runtime',APP,'serial_server.py')
    scripts=BASE/'scripts';scripts.mkdir(exist_ok=True)
    diar=scripts/'diarization_server.py'
    # Preserve an already verified worker hook on a repair run.
    if not (STATE/'worker-backup/manifest.json').exists(): shutil.copyfile(ROOT/'vendor/diarization_server.py',diar)
    final_script=(ROOT/'vendor/final-block.sh').read_text().replace('/opt/kienzlefon-ai-v2',str(BASE))
    write(STATE/'patch-final-block.sh',final_script,0o700)
    run(['bash',STATE/'patch-final-block.sh'],env=dict(os.environ,KIENZLEDOKU_NO_START='1'))
    target=Path(capture([BASE/'python/asr-venv/bin/python','-c',
        'import whisperlivekit,pathlib; print(pathlib.Path(whisperlivekit.__file__).parent/"basic_server.py")']))
    patch_args = ['--whisper-vad-patch', whisper_vad_patch] if whisper_vad_patch else []
    run([sys.executable,'-m','kienzledoku_commander.patch_workers','--whisper',target,'--diar',diar,
         '--backup',STATE/'worker-backup',*patch_args],env=dict(os.environ,PYTHONPATH=str(APP)))

# Separate build directories preserve the existing llama.cpp ABI when switching models.
LLAMA_BUILDS = {
    'default': ('ggml-org/llama.cpp', LLAMA_REVISION, '9637'),
    'prism': ('PrismML-Eng/llama.cpp', '41c86f7d6d0ab27c5d0529958d7ee7aa3091309f', '12220'),
    'qwen4': ('ggml-org/llama.cpp', '8b8de44c287ae2390adbb7a6d7e251f514602c43', '13000'),
}

def required_llama_variants(cfg):
    choices = catalog(cfg)
    variants = {choices[key]['profile'].get('runtime_variant', 'default') for key in cfg['Models']
                if choices[key]['profile']['backend'] == 'llama.cpp'}
    return sorted(variants)

def check_llama_builds(cfg, hw):
    for variant in required_llama_variants(cfg):
        suffix = '' if variant == 'default' else '-' + variant
        stamp = STATE / ('llama-build' + suffix + '.json')
        server = BASE / 'bin' / ('llama-server' + suffix)
        try:
            actual = json.loads(stamp.read_text())['compute_capability']
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise ValueError(f'Build-Nachweis {stamp.name} fehlt oder ist beschädigt. Server mit dem Installer reparieren.') from error
        if not server.is_file() or actual != hw['compute_capability']:
            raise ValueError(f'{server.name} fehlt oder passt nicht zur GPU. Server mit dem Installer reparieren.')

def build_selected_llama(cfg, hw):
    for variant in required_llama_variants(cfg):
        build_llama(hw, variant)

def build_llama(hw, variant='default'):
    repository, revision, number = LLAMA_BUILDS[variant]
    suffix = '' if variant == 'default' else '-' + variant
    source = BASE/'src'/('llama.cpp' + suffix)
    build = source/'build-kienzledoku'
    stamp = STATE/('llama-build' + suffix + '.json')
    identity = {'revision':revision, 'compute_capability':hw['compute_capability'],
                'ubuntu':ubuntu_version(), 'compiler':str(cuda_bin()/'nvcc')}
    server = BASE/'bin'/('llama-server' + suffix)
    if stamp.exists() and json.loads(stamp.read_text()) == identity and server.is_file():
        return
    source.parent.mkdir(parents=True, exist_ok=True)
    if not (source/'.git').exists():
        run(['git','init',source])
        run(['git','-C',source,'remote','add','origin',f'https://github.com/{repository}.git'])
    run(['git','-C',source,'fetch','--depth','1','origin',revision])
    run(['git','-C',source,'checkout','--detach',revision])
    env=dict(os.environ,PATH=str(cuda_bin())+':'+os.environ['PATH'])
    run(['cmake','--fresh','-S',source,'-B',build,'-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DGGML_CUDA=ON',
         '-DGGML_NATIVE=OFF','-DLLAMA_OPENSSL=OFF','-DLLAMA_BUILD_UI=OFF','-DLLAMA_BUILD_NUMBER='+number,
         '-DCMAKE_CUDA_ARCHITECTURES='+hw['compute_capability'].replace('.',''),
         '-DCMAKE_CUDA_COMPILER='+str(cuda_bin()/'nvcc'),
         '-DLLAMA_BUILD_TESTS=OFF','-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_TOOLS=ON'],env=env)
    targets = ['llama-server', 'llama-cli'] if variant == 'default' else ['llama-server']
    run(['cmake','--build',build,'--target',*targets,'--clean-first','-j','2'],env=env)
    run([build/'bin'/targets[-1],'--list-devices'],env=env)
    (BASE/'bin').mkdir(exist_ok=True)
    for name in targets:
        link = BASE/'bin'/(name + suffix)
        pending = link.with_suffix('.next')
        pending.unlink(missing_ok=True)
        pending.symlink_to(build/'bin'/name)
        pending.replace(link)
    save(stamp.name,identity)

def runtime_settings(cfg,hw):
    choices = catalog(cfg)
    profiles={}
    reference = json.loads(Path(__file__).with_name('vram-reference.json').read_text())
    for key in cfg['Models']:
        item=choices[key]
        profiles[item['quality']]=dict(item['profile'],path=str(BASE/'models'/item['files'][0]['path']),
                                      grade=item.get('grade'), vram_mib=reference.get(key),
                                      label=item['label'],mode=cfg['Profiles'][key]['Mode'],
                                      parallel_vram_mib=item.get('parallel_vram_mib'),fallbacks=item.get('fallbacks',
                                      {'basis':[],'gruendlich':['basis'],'sehr_gruendlich':['gruendlich','basis']}.get(item['quality'],[])))
    server=dict(tier=round(hw['vram_mib']/1024),host='127.0.0.1',port=8185,gpu_index=cfg['GpuIndex'],
                default_quality=choices[cfg['DefaultModel']]['quality'] if local_role(cfg,'llm') else 'auto',llama_binary=str(BASE/'bin/llama-server'),
                profiles=profiles,prompt_path=str(CONFIG/'prompt_documentation.txt'),control_dir='/run/kienzledoku-commander',
                diar_control_dir='/run/kienzledoku-commander-diar',max_pending=4,max_remembered=8,max_payload_mib=512,
                load_timeout=600,backend_timeout=7200,queue_timeout=1800)
    server['asr_lead_ms'] = cfg.get('AsrLeadMs', 4000)
    server['reanalysis_unload'] = cfg.get('ReanalysisUnload','if_needed')
    if 'GpuUuids' in cfg:
        server['gpu_uuids'] = cfg['GpuUuids']
        server['tier'] = max(1, server['tier'])
    if 'ParallelModel' in cfg:
        server['resident_quality']=choices[cfg['ParallelModel']]['quality'] if cfg['ParallelModel'] else ''
    server.update(asr_model_path=str(BASE/'models'/('whisper-turbo' if cfg.get('AsrModel')=='turbo-int8' else 'whisper')),diar_model_path=str(BASE/'models/pyannote'))
    server.update(auth_enabled=cfg.get('AuthEnabled', True), asr_on_demand=cfg.get('AsrOnDemand', False),
                  diarization_mode=cfg.get('DiarizationMode'),
                  enabled_fields=cfg.get('EnabledFields', ['anamnese','befund','therapie','prozedere']),
                  remote_llm_url=cfg.get('RemoteLlmUrl', ''),remote_diar_url=cfg.get('RemoteDiarUrl',''),enabled_roles=enabled_roles(cfg))
    if 'QualityModels' in cfg and local_role(cfg,'llm'):
        mapping={q:choices[key]['quality'] for q,key in cfg['QualityModels'].items() if key in cfg['Models']}
        if not mapping: raise ValueError('Keine aktive Modellstufe gewählt.')
        server['quality_models']=mapping
        server['default_quality']=next((q for q,k in cfg['QualityModels'].items() if k==cfg['DefaultModel']),next(iter(mapping)))
    if server['remote_llm_url']: server['default_quality']='auto'
    return server

def configure(cfg,hw):
    if 'NativeBind' in cfg:
        from service_migration import migrate_legacy_commander
        if migrate_legacy_commander(STATE):
            print('Alte eigene Commander-Diensteinstellungen gesichert und migriert.',flush=True)
    CONFIG.mkdir(parents=True,exist_ok=True)
    token_file=CONFIG/'token.env'
    if not token_file.exists(): write(token_file,'KIENZLEDOKU_COMMANDER_TOKEN='+secrets.token_urlsafe(32)+'\n',0o600)
    if cfg.get('LinuxCommanderTokenFile'):
        secret=Path(cfg['LinuxCommanderTokenFile']).read_text().strip()
        if len(secret)>4096 or any(c.isspace() for c in secret): raise ValueError('Ungültiger Commander-Token.')
        if secret: write(token_file,'KIENZLEDOKU_COMMANDER_TOKEN='+secret+'\n',0o600)
    if cfg.get('LinuxRemoteTokenFile'):
        secret=Path(cfg['LinuxRemoteTokenFile']).read_text().strip()
        if len(secret)>4096 or any(c.isspace() for c in secret): raise ValueError('Ungültiger Remote-Token.')
        original=token_file.read_text().splitlines()[0]
        write(token_file,original+'\n'+('KIENZLEDOKU_REMOTE_LLM_TOKEN='+secret+'\n' if secret else ''),0o600)
    if cfg.get('LinuxRemoteDiarTokenFile'):
        secret=Path(cfg['LinuxRemoteDiarTokenFile']).read_text().strip()
        if len(secret)>4096 or any(c.isspace() for c in secret): raise ValueError('Ungültiger Diarisierungs-Token.')
        lines=[line for line in token_file.read_text().splitlines() if not line.startswith('KIENZLEDOKU_REMOTE_DIAR_TOKEN=')]
        write(token_file,'\n'.join(lines)+'\n'+('KIENZLEDOKU_REMOTE_DIAR_TOKEN='+secret+'\n' if secret else ''),0o600)
    server=runtime_settings(cfg,hw)
    if cfg.get('MultilingualPromptText'):
        write(CONFIG/'prompt_multilingual.txt',cfg['MultilingualPromptText'])
    write(CONFIG/'prompt_documentation.txt',cfg.get('PromptText') or (APP/'prompt_documentation.txt').read_text())
    write(CONFIG/'installer.json',json.dumps(server,indent=2)+'\n')
    save('windows-config.json',cfg)
    # Reserve 3 GiB of the WSL limit for the Linux kernel and shared runtime code.
    cap=cfg['WslRamGiB']-3
    write('/etc/systemd/system/kienzledoku-ai.slice',f'[Unit]\nDescription=Kienzledoku server memory budget\n[Slice]\nMemoryHigh={cap-1}G\nMemoryMax={cap}G\nMemorySwapMax=0\n')
    shared=f'''User={USER}
Group={USER}
Slice=kienzledoku-ai.slice
Environment=PYTHONPATH={APP}
Environment=PYTHONUNBUFFERED=1
Environment=DIARIZATION_MAX_BYTES=268435456
Environment=HF_HOME={BASE}/models/huggingface
Environment=HF_HUB_OFFLINE=1
Environment=PYANNOTE_METRICS_ENABLED=0
Environment=HF_HUB_DISABLE_XET=1
Environment=KIENZLEDOKU_SERIAL_BOOT=1
Environment=KIENZLEDOKU_AUDIO_CACHE={cfg['AudioCache']}
Restart=on-failure
RestartSec=10
TimeoutStartSec=600
TimeoutStopSec=120
KillMode=control-group
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
StandardOutput=null
StandardError=journal
'''
    devices = cfg.get('GpuUuids', {})
    def gpu_env(role):
        device = devices.get(role, cfg['GpuIndex'])
        return f'Environment=CUDA_VISIBLE_DEVICES={device}\n'

    diar=f'''[Unit]
Description=Kienzledoku pyannote worker
After=network.target
[Service]
{shared}{gpu_env('diar')}WorkingDirectory={BASE}
Environment=DIARIZATION_HOST=127.0.0.1
Environment=DIARIZATION_PORT=8183
Environment=DIARIZATION_DEVICE=cuda:0
Environment=PYANNOTE_MODEL=pyannote/speaker-diarization-community-1
Environment=KIENZLEDOKU_COMMANDER_CONTROL_DIR=/run/kienzledoku-commander-diar
RuntimeDirectory=kienzledoku-commander-diar
RuntimeDirectoryMode=0700
ExecStart={BASE}/python/diarization-venv/bin/python {BASE}/scripts/diarization_server.py
ExecStartPost=/usr/bin/python3 {APP}/wait_worker.py /run/kienzledoku-commander-diar/diarization.sock
'''
    asr_after=UNITS[2] if local_role(cfg,'diar') else 'network.target'
    asr_requires=UNITS[2] if local_role(cfg,'diar') else ''
    int8_worker = 'GpuUuids' in cfg or cfg.get('AsrModel')=='turbo-int8'
    asr_variant = 'whisper-turbo' if cfg.get('AsrModel')=='turbo-int8' else 'whisper'
    asr_exec=(f'{BASE}/python/asr-venv/bin/python {APP}/turbo_asr.py' if int8_worker else f'{BASE}/python/asr-venv/bin/wlk --backend faster-whisper --backend-policy simulstreaming --language de --host 127.0.0.1 --port 8179 --frame-threshold 25 --pcm-input --model-path {BASE}/models/whisper')
    asr=f'''[Unit]
Description=Kienzledoku Whisper worker
After={asr_after}
Requires={asr_requires}
[Service]
{shared}{gpu_env('asr')}Environment=KIENZLEDOKU_SERIAL_ASR_CPU_STAGE={0 if int8_worker else 1}
Environment=KIENZLEDOKU_WHISPER_MODEL={BASE}/models/{asr_variant}
Environment=KIENZLEDOKU_COMMANDER_CONTROL_DIR=/run/kienzledoku-commander
RuntimeDirectory=kienzledoku-commander
RuntimeDirectoryMode=0700
ExecStart={asr_exec}
ExecStartPost=/usr/bin/python3 {APP}/wait_worker.py /run/kienzledoku-commander/whisper.sock
'''
    dependencies=' '.join(selected_units(cfg)[1:])
    release_env = f'Environment=KIENZLEDOKU_LINUX_RELEASE={VERSION}\n' if 'GpuUuids' in cfg else ''
    control_directory = '' if local_role(cfg,'asr') else 'RuntimeDirectory=kienzledoku-commander\nRuntimeDirectoryMode=0700\n'
    commander=f'''[Unit]
Description=kienzledoku Server {VERSION}
After=network.target {dependencies}
Requires={dependencies}
[Service]
{shared}{gpu_env('llm')}{release_env}{control_directory}WorkingDirectory={APP}
EnvironmentFile={token_file}
EnvironmentFile=-/run/kienzledoku-wsl-lan.env
ExecStart=/usr/bin/python3 {APP}/serial_server.py --config {CONFIG}/installer.json
'''
    for name,unit in zip(UNITS,[commander,asr,diar]):
        if name not in selected_units(cfg):
            subprocess.run(['systemctl','disable','--now',name],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            Path('/etc/systemd/system/'+name).unlink(missing_ok=True)
            continue
        if 'NativeBind' in cfg:
            unit+='\n[Install]\nWantedBy=multi-user.target\n'
        write('/etc/systemd/system/'+name,unit)
    run(['systemctl','daemon-reload'])
    env=dict(os.environ,PYTHONPATH=str(APP))
    env['KIENZLEDOKU_COMMANDER_TOKEN']=token_file.read_text().splitlines()[0].split('=',1)[1]
    run([sys.executable,APP/'serial_server.py','--config',CONFIG/'installer.json','--check-config'],env=env)
    save('installed.json',{'version':VERSION,'models':cfg['Models'],'default':cfg['DefaultModel'],'parallel_model':cfg.get('ParallelModel'),
                           'hardware':hw,'time':time.time(),'verified':False,'model_checksums_verified':cfg.get('VerifyModelFiles',True)})

def host_ready():
    """Only reuse a complete host step, including verified pre-2.1.3 installations."""
    try:
        if not (cuda_bin()/'nvcc').is_file(): return False
        pwd.getpwnam(USER)
        packages=['build-essential','cmake','ninja-build','git','patch','curl','ca-certificates',
                  'python3','python3-venv','python3-pip','python3-dev','ffmpeg','sudo',
                  'pkg-config','libssl-dev','libcurl4-openssl-dev','espeak-ng']
        states=subprocess.check_output(['dpkg-query','-W','-f=$'+'{db:Status-Status}\\n',*packages],
                                       text=True,stderr=subprocess.DEVNULL).splitlines()
        return states==['installed']*len(packages)
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError):
        return False


def resume_host():
    for filename in ('setup-steps.json','installed.json'):
        try:
            proof=json.loads((STATE/filename).read_text())
            if (proof.get('version') in ('2.1.2','2.1.3','2.1.4','2.1.5','2.1.6','2.2.0','2.2.1',VERSION) and
                    (proof.get('host') is True or proof.get('verified') is True)):
                return host_ready()
        except (ValueError,OSError,AttributeError):pass
    return False


def main():
    global VERIFICATIONS, CURRENT_STEP
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True,type=Path)
    args=parser.parse_args();cfg=json.loads(args.config.read_text(encoding='utf-8-sig'))
    if os.geteuid()!=0 or not re.fullmatch(r'kienzledoku-server(?:-[0-9a-f]{32})?', os.environ.get('WSL_DISTRO_NAME', '')):
        raise ValueError('Nur als root in der eigenen WSL-Instanz kienzledoku-server ausführen.')
    ubuntu_version()
    STATE.mkdir(parents=True,exist_ok=True)
    with (STATE/'install.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        hw=selected_hardware(cfg);validate_config(cfg,hw['vram_mib']);check_memory(cfg,hw)
        subprocess.run(['systemctl','stop',*UNITS],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        VERIFICATIONS=VerificationCache(STATE/'model-verifications.json',
            force=cfg.get('ForceModelVerification',False) and not cfg.get('ModelPreflightVerified',False),
            enabled=cfg.get('VerifyModelFiles',True))
        steps=[('Systempakete und CUDA-Toolkit',prepare_host,()),('Modelle übernehmen',import_models,(cfg,)),
               ('Whisper und pyannote vorbereiten',install_audio,(cfg,ROOT/'whisper-kienzlefon-vad.patch'))]
        if local_role(cfg,'llm'):
            steps.append(('llama.cpp bereitstellen und kompilieren',build_selected_llama,(cfg,hw)))
        steps.append(('Server konfigurieren',configure,(cfg,hw)))
        continuing=cfg.get('ResumeSetup',False)
        completed=[]
        for name,action,arguments in steps:
            CURRENT_STEP=name
            save('progress.json',{'state':'installing','version':VERSION,'step':name})
            print('Installationsschritt: '+name,flush=True)
            if action is prepare_host and continuing and resume_host():
                print('Systempakete und CUDA bereits geprüft.',flush=True)
            else:
                action(*arguments)
            completed.append(name)
            save('setup-steps.json',dict(version=VERSION,host=True,completed=completed))
        # Windows owns start/autostart; no independent Linux boot entry point.
        subprocess.run(['systemctl','disable',*UNITS],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        save('progress.json',{'state':'installed','version':VERSION,'verified':False})
        print('SERVER_INSTALL_OK',flush=True)

def report_failure(exc):
    detail={'state':'error','version':VERSION,'step':CURRENT_STEP,'command':CURRENT_COMMAND,
            'exception':type(exc).__name__,'message':str(exc),'traceback':traceback.format_exc()}
    try: save('installation-error.json',detail)
    except OSError: pass
    print('Serverinstallation fehlgeschlagen im Schritt '+CURRENT_STEP+': '+str(exc),file=sys.stderr,flush=True)
    traceback.print_exc()

if __name__=='__main__':
    try: main()
    except Exception as exc:
        report_failure(exc);sys.exit(1)
