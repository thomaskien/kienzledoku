"""Shared installation plan and macOS installation engine. No patient data."""
from __future__ import annotations
import errno
import hashlib
import math
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tomllib
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kienzledoku_document import DEFAULT_DOCUMENT_FIELDS, DOCUMENT_FIELDS, DOCUMENT_LABELS, validate_fields, multilingual_template, upgrade_default_prompt
from kienzledoku_product_key import production_build
from kienzledoku_config import DEFAULT_COMMANDER_URL

from installer import mac_memory, mac_model_cleanup
from kienzledoku_commander.config import MAC_LLAMA_PROFILES

VERSION = '2.2.3'
SEPARATE_CLIENT = (ROOT.parent / 'commander-installer').is_file()
from installer.options import SERVER_ROLES, ASR_MODELS, asr_lead_label, roles, local_role
GRADES = ('basis', 'gruendlich', 'sehr_gruendlich')
GRADE_LABELS = dict(zip(GRADES, ('Basis', 'Gründlich', 'Sehr gründlich')))
DIARIZATION_MODES = {'resident':'Immer geladen', 'with_asr':'Zusammen mit Whisper', 'serial':'Seriell'}
DOCS_URL = 'https://github.com/thomaskien/kienzledoku/blob/main/README.md#t2med-einrichten-und-verwenden'
CATALOG = json.loads((ROOT / 'installer/models.json').read_text())
LOCKS = json.loads((ROOT / 'installer/runtime-lock.json').read_text())
WHISPER_REV = '49e6aa286ad60c14352c404340ded53710378a11'
WHISPER_FILES = {'weights.npz': '05ff791ce3630fae47e7c51004e9666204d786246ec07cac6110af768099b40d', 'config.json': '34982ce6ae286095000f82ae9583b3431639e8b092bf60c961f203745e6500e3'}
PYANNOTE_REPO = 'pyannote/speaker-diarization-community-1'
PYANNOTE_REV = '3533c8cf8e369892e6b79ff1bf80f7b0286a54ee'
SECRET_FIELDS = ('commander_token', 'server_token', 'remote_llm_token', 'remote_diar_token', 'hf_token')


def support_dir():
    return Path.home() / 'Library/Application Support/Kienzledoku'


def hardware():
    ram = 0
    try:
        ram = int(subprocess.check_output(['/usr/sbin/sysctl', '-n', 'hw.memsize'], stderr=subprocess.DEVNULL, timeout=5)) // 2**30
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    addresses=[]
    for interface in ('en0','en1','en2','en3','en4','en5'):
        try:
            ip=subprocess.check_output(['/usr/sbin/ipconfig','getifaddr',interface],stderr=subprocess.DEVNULL,timeout=2,text=True).strip()
            if ip and ip not in addresses: addresses.append(ip)
        except (OSError,subprocess.SubprocessError): pass
    return dict(platform=sys.platform, arch=platform.machine(), ram_gib=ram,lan_addresses=addresses,
                free_gib=shutil.disk_usage(Path.home()).free // 2**30,
                server_supported=sys.platform == 'darwin' and platform.machine() == 'arm64' and ram >= 16)


def huggingface_token(support):
    """Reuse a configured token without importing HF or making network calls."""
    def clean(value):
        value = value.strip()
        return value if len(value) <= 4096 and not any(c.isspace() for c in value) else ''
    for name in ('HF_TOKEN', 'HUGGING_FACE_HUB_TOKEN'):
        token = clean(os.environ.get(name, ''))
        if token:
            return token
    cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')
    hf_home = Path(os.environ.get('HF_HOME') or cache/'huggingface').expanduser()
    hf_path = Path(os.environ.get('HF_TOKEN_PATH') or hf_home/'token').expanduser()
    for path in (support/'huggingface.token', hf_path):
        try:
            with path.open(encoding='utf-8') as source:
                raw = source.read(4097)
            token = clean(raw) if len(raw) <= 4096 else ''
            if token:
                return token
        except (OSError, UnicodeError):
            pass
    return ''


def defaults(hw=None, support=None):
    hw, support = hw or hardware(), support or support_dir()
    chosen = [m['id'] for m in CATALOG if m['default'] and hw['ram_gib'] >= m['min_ram_gib']]
    standard = (ROOT/'prompt_documentation.txt').read_text()
    cfg = dict(mode='server' if SEPARATE_CLIENT else ('combined' if hw['server_supported'] else 'client'), server_role='full',
               connection_mode='connect', t2med_url='https://127.0.0.1:16567/aps/fhir/api/r4',
               t2med_insecure=False, commander_url=DEFAULT_COMMANDER_URL, commander_token='',
               network='local', listen_host='0.0.0.0', listen_port=8185, auth_enabled=False, server_token='',
               remote_llm_url='', remote_llm_token='', remote_diar_url='', remote_diar_token='', asr_model='large-v3', selected_models=chosen,
               quality_models={m['quality']: m['id'] for m in CATALOG if m['id'] in chosen},
               reanalysis_unload='if_needed', default_model='', parallel_model='', cleanup_models=[], cleanup_confirmed=False,
               asr_lead_ms=4000,
               memory_mode='serial', diarization_mode='serial', asr_on_demand=True, diarization=True, hf_token='',
               fields=list(DEFAULT_DOCUMENT_FIELDS), multilingual_prompt=None, prompt=standard)
    saved = support / 'installer.json'
    # The running Commander may have been adjusted independently of the wizard.
    policy_path = support/'commander/config.toml'
    if saved.is_file():
        try:
            previous = json.loads(saved.read_text())
            cfg.update({k:v for k,v in previous.items() if k in cfg and k not in (*SECRET_FIELDS, 'cleanup_models', 'cleanup_confirmed')})
            # Keep the user's remaining choices when a model leaves the catalog.
            catalog_ids = {model['id'] for model in CATALOG}
            if isinstance(cfg['selected_models'], list):
                cfg['selected_models'] = [mid for mid in cfg['selected_models']
                                          if isinstance(mid, str) and mid in catalog_ids]
            if isinstance(cfg['quality_models'], dict):
                cfg['quality_models'] = {grade: mid for grade, mid in cfg['quality_models'].items()
                                         if isinstance(mid, str) and mid in catalog_ids}
            if 'diarization_mode' not in previous:
                cfg['diarization_mode']='resident' if cfg['memory_mode']=='parallel' else 'serial'
        except (OSError, ValueError):
            pass
    try:
        import kienzledoku_config as client
        old = client.load(support/'config.toml')
        if (support/'config.toml').exists():
            cfg.update(t2med_url=old['connection']['target'], connection_mode=old['connection']['mode'],
                       t2med_insecure=old['connection']['allow_insecure_tls'], commander_url=old['commander']['url'])
    except (OSError, ValueError):
        pass
    try:
        policy = tomllib.loads(policy_path.read_text()).get('policy', {})
        if isinstance(policy, dict):
            if 'asr_lead_ms' in policy:
                asr_lead_label(policy['asr_lead_ms'])
                cfg['asr_lead_ms'] = policy['asr_lead_ms']
            if isinstance(policy.get('enabled_fields'), list):
                cfg['fields'] = list(validate_fields(policy['enabled_fields']))
    except (OSError, ValueError):
        pass
    second = support/'commander/prompt_multilingual.txt'
    prompt = support/'commander/prompt.txt'
    if prompt.is_file():
        cfg['prompt'] = prompt.read_bytes().decode('utf-8')
    # Only migrate the byte-identical shipping default from 1.9.2.
    if isinstance(cfg['prompt'],str) and hashlib.sha256(cfg['prompt'].encode()).hexdigest() == '09d490f880398b780ad3bc25c77cd201f7c87a379646e43ce71ad01eb47d306b':
        cfg['prompt'] = standard
    cfg['prompt'] = upgrade_default_prompt(cfg['prompt'], standard)
    if second.is_file():
        cfg['multilingual_prompt'] = second.read_bytes().decode('utf-8')
    elif cfg['multilingual_prompt'] is None:
        cfg['multilingual_prompt'] = multilingual_template(cfg['prompt'])
    if isinstance(cfg['multilingual_prompt'], str):
        cfg['multilingual_prompt'] = upgrade_default_prompt(
            cfg['multilingual_prompt'], multilingual_template(standard), multilingual=True)
    if SEPARATE_CLIENT and cfg['mode'] == 'client':
        cfg['mode'] = 'server'
    cfg['hf_token'] = huggingface_token(support)
    return cfg


RESUME_FILE = 'Commander-Auswahl-2.1.json'
RESUME_FIELDS = ('asr_model','asr_lead_ms','diarization','memory_mode','asr_on_demand','diarization_mode',
                 'selected_models','quality_models','parallel_model','default_model','reanalysis_unload','listen_port')


def resume_choice(support, hw):
    path = support / RESUME_FILE
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
            return None
        values = json.loads(path.read_text())
        # A saved 2.1 selection had no lead field. Keep the current value in that case.
        if not isinstance(values, dict) or set(values) not in (
                set(RESUME_FIELDS), set(RESUME_FIELDS) - {'asr_lead_ms'}):
            return None
        candidate = defaults(hw, support)
        candidate.update(values)
        validate(candidate, hw)
        return values
    except (OSError, ValueError, TypeError, KeyError):
        return None


def check_port(cfg, support):
    if cfg['mode'] == 'client':
        return
    port = cfg['listen_port']
    host = '127.0.0.1' if cfg['network']=='local' else cfg['listen_host']
    try:
        with socket.socket(socket.AF_INET6 if ':' in host else socket.AF_INET) as sock:
            sock.bind((host, port))
    except OSError as exc:
        # A registered Commander may still be serving this exact endpoint.
        if exc.errno == errno.EADDRINUSE:
            try:
                current = tomllib.loads((support/'commander/config.toml').read_text())['server']
                if current.get('port',8185)==port and current.get('host')==host:
                    return
            except (OSError, KeyError, ValueError):
                pass
        raise ValueError(f'Commander-Adresse oder Port {port} nicht verfügbar. Bitte Netzwerk und Port prüfen.') from None


def bootstrap(hw=None, support=None):
    hw = hw or hardware()
    unavailable = False
    try:
        sizes = mac_model_cleanup.candidates((support or support_dir())/'models', CATALOG, [])
    except OSError:
        sizes, unavailable = {}, True
    models = []
    for model in CATALOG:
        mid = model['id']
        entry = dict(model, installed_bytes=sizes.get(mid, 0), measured_rss_gib=mac_memory.LLM_RSS.get(mid, mac_memory.SHORT_RUN_RSS.get(mid)),
                     short_measurement=mid in mac_memory.SHORT_RUN_RSS)
        entry['supported'] = bool(hw['server_supported'] and hw['ram_gib'] >= model['min_ram_gib'])
        entry['reason'] = '' if entry['supported'] else 'Für lokalen Betrieb mindestens %s GB gemeinsamer Arbeitsspeicher erforderlich.' % model['min_ram_gib']
        models.append(entry)
    return dict(version=VERSION, hardware=hw, resume=resume_choice(support or support_dir(),hw), mac_memory=True, model_inventory_unavailable=unavailable, models=models,separate_client=SEPARATE_CLIENT,production_key=production_build(ROOT),
                fields=[dict(id=f,label=DOCUMENT_LABELS[f],default=f in DEFAULT_DOCUMENT_FIELDS) for f in DOCUMENT_FIELDS],
                defaults=defaults(hw,support), default_prompt=(ROOT/'prompt_documentation.txt').read_text(), default_multilingual_prompt=multilingual_template((ROOT/'prompt_documentation.txt').read_text()), docs_url=DOCS_URL)


def address(value):
    if not isinstance(value,str) or any(ord(c)<33 for c in value):
        raise ValueError('Bitte eine vollständige Commander-Adresse eingeben.')
    p=urlsplit(value)
    if p.scheme not in ('http','https') or not p.hostname or not p.port or p.path not in ('','/') or p.username is not None or p.query or p.fragment:
        raise ValueError('Commander-Adresse: http(s)://Rechner:Port ohne weitere Pfade.')
    return value.rstrip('/')


def validate(cfg, hw=None):
    hw=hw or hardware()
    if not isinstance(cfg,dict): raise ValueError('Installationsauswahl fehlt.')
    allowed=set(defaults(hw,Path('/nonexistent')))
    if set(cfg)!=allowed: raise ValueError('Unvollständige oder unbekannte Installationseinstellungen.')
    asr_lead_label(cfg['asr_lead_ms'])
    for field,choices in [('mode',('client','server','combined')),('server_role',tuple(SERVER_ROLES)),('asr_model',ASR_MODELS),('connection_mode',('direct','connect')),('network',('local','lan')),('memory_mode',('serial','parallel')),('diarization_mode',tuple(DIARIZATION_MODES))]:
        if cfg[field] not in choices: raise ValueError('Ungültige Auswahl: '+field)
    if SEPARATE_CLIENT and cfg['mode'] == 'client':
        raise ValueError('Dieser Installer richtet den Commander ein. Für den Client im KienzleDoku Installer einrichten.')
    for field in ('t2med_insecure','auth_enabled','asr_on_demand','diarization'):
        if type(cfg[field]) is not bool: raise ValueError('Ungültige Einstellung: '+field)
    for field in SECRET_FIELDS:
        token=cfg[field]
        if not isinstance(token,str) or len(token)>4096 or any(c.isspace() for c in token): raise ValueError('Ungültiges Token.')
    address(cfg['commander_url'])
    if cfg['remote_llm_url']: address(cfg['remote_llm_url'])
    if cfg['remote_diar_url']: address(cfg['remote_diar_url'])
    import kienzledoku_config as client
    c=client.defaults(); c['connection'].update(target=cfg['t2med_url'],mode=cfg['connection_mode'],allow_insecure_tls=cfg['t2med_insecure']); client.validate(c)
    fields=validate_fields(cfg['fields'])
    if list(fields)!=cfg['fields']: raise ValueError('Dokumentationsfelder müssen in der vorgesehenen Reihenfolge stehen.')
    if not isinstance(cfg['multilingual_prompt'],str) or not cfg['multilingual_prompt'].strip() or len(cfg['multilingual_prompt'])>202000:
        raise ValueError('Bitte einen mehrsprachigen Prompt mit höchstens 202.000 Zeichen eingeben.')
    if not isinstance(cfg['prompt'],str) or not cfg['prompt'].strip() or len(cfg['prompt'])>65536: raise ValueError('Bitte einen Prompt mit höchstens 65.536 Zeichen eingeben.')
    if not isinstance(cfg['selected_models'],list) or len(set(cfg['selected_models']))!=len(cfg['selected_models']): raise ValueError('Ungültige Modellauswahl.')
    models={m['id']:m for m in CATALOG}
    if any(m not in models for m in cfg['selected_models']): raise ValueError('Unbekanntes Modell.')
    if not isinstance(cfg['quality_models'],dict) or set(cfg['quality_models'])-set(GRADES): raise ValueError('Ungültige Stufenzuordnung.')
    server=cfg['mode']!='client'
    local_llm=server and local_role(cfg,'llm')
    if server:
        mac_version=platform.mac_ver()[0] if sys.platform=='darwin' else ''
        if mac_version and tuple(map(int,mac_version.split('.')[:2])) < (14,0):
            raise ValueError('Lokale KI-Laufzeiten benötigen macOS 14 oder neuer.')
        if not hw['server_supported']: raise ValueError('Lokaler KI-Server benötigt Apple Silicon mit mindestens 16 GB Arbeitsspeicher. Der Client kann einen anderen Commander verwenden.')
        if type(cfg['listen_port']) is not int or not 1024 <= cfg['listen_port'] <= 65535:
            raise ValueError('Für den Commander einen Port zwischen 1024 und 65535 angeben.')
        if not isinstance(cfg['listen_host'],str) or not re.fullmatch(r'[A-Za-z0-9.:-]{1,253}',cfg['listen_host']): raise ValueError('Ungültige Serveradresse.')
        if cfg['auth_enabled'] and not cfg['server_token']:
            # Empty means keep an existing token; confirmed during install.
            pass
    remove = cfg['cleanup_models']
    if (type(cfg['cleanup_confirmed']) is not bool or not isinstance(remove,list)
            or any(not isinstance(mid,str) or mid not in models for mid in remove)
            or len(set(remove)) != len(remove) or bool(remove) != cfg['cleanup_confirmed']
            or remove and (not server or local_llm and set(remove).intersection(cfg['selected_models']))):
        raise ValueError('Das Entfernen abgewählter Modelldateien muss ausdrücklich bestätigt werden.')
    if cfg['reanalysis_unload'] not in ('if_needed','always'):
        raise ValueError('Ungültige Speicherstrategie für Nachanalysen.')
    if local_llm:
        if cfg['default_model'] and cfg['default_model'] not in cfg['quality_models'].values():
            raise ValueError('Ein aktives Standardmodell auswählen.')
        if cfg['memory_mode']=='parallel' and cfg['parallel_model'] and cfg['parallel_model'] not in cfg['selected_models']:
            raise ValueError('Ein installiertes residentes Modell auswählen.')
        if not cfg['selected_models'] or not cfg['quality_models']: raise ValueError('Mindestens ein Modell und eine aktive Verarbeitungsstufe auswählen.')
        for mid in cfg['selected_models']:
            if hw['ram_gib']<models[mid]['min_ram_gib']: raise ValueError(models[mid]['label']+': zu wenig gemeinsamer Arbeitsspeicher.')
        for grade,mid in cfg['quality_models'].items():
            if mid not in cfg['selected_models'] or models[mid]['quality']!=grade: raise ValueError('Jede Stufe benötigt ein installiertes Modell dieser Stufe.')
        for mid in set(cfg['quality_models'].values()) | ({cfg['parallel_model']} if cfg['memory_mode']=='parallel' and cfg['parallel_model'] else set()):
            serial, parallel = mac_memory.requirements(cfg, models[mid])
            resident = cfg['memory_mode']=='parallel' and (not cfg['parallel_model'] or mid==cfg['parallel_model'])
            required = parallel if resident else serial
            if hw['ram_gib'] < required:
                raise ValueError(f"{models[mid]['label']} benötigt für die gewählte Betriebsart voraussichtlich {mac_memory.gib(required)}. Bitte Modellbetrieb und Sprechertrennung seriell wählen oder ein kleineres Modell verwenden.")
    return cfg


def plan(cfg,hw=None):
    validate(cfg,hw)
    server=cfg['mode']!='client'; client=cfg['mode']!='server'
    llm=server and local_role(cfg,'llm')
    lines=[]
    if client: lines += ['Arbeitsplatz konfigurieren · im KienzleDoku Installer einrichten' if SEPARATE_CLIENT else 'kienzledoku record und Connect installieren', 'T2med: '+cfg['t2med_url']]
    if server:
        lines += ['Commander installieren: '+('nur auf diesem Mac' if cfg['network']=='local' else 'im Praxisnetz erreichbar'),
                  'Commander-Port · '+str(cfg['listen_port']),
                  'Zugangstoken: '+('aktiviert' if cfg['auth_enabled'] else 'ausgeschaltet'),
                  'Modellbetrieb: '+('seriell' if cfg['memory_mode']=='serial' else 'parallel'),
                  'Whisper: '+('erst bei Bedarf laden' if cfg['asr_on_demand'] else 'beim Start laden')]
        if local_role(cfg,'diar'):
            lines += ['Sprechertrennung: '+DIARIZATION_MODES[cfg['diarization_mode']],
                      'Sprechertrennung auf dem Mac: ca. 6 GB Arbeitsreserve einplanen (Richtwert, abhängig vom Gespräch).']
        if cfg['remote_llm_url']: lines += ['LLM über '+cfg['remote_llm_url']]
        if cfg['remote_diar_url']: lines += ['Sprechertrennung über '+cfg['remote_diar_url']]
        if local_role(cfg,'asr'): lines += [asr_lead_label(cfg['asr_lead_ms']), 'Whisper: '+('Large v3 Turbo · 8 Bit (MLX)' if cfg['asr_model']=='turbo-int8' else 'Large v3')]
    if llm:
        by_id={m['id']:m for m in CATALOG}
        lines += [GRADE_LABELS[g]+': '+by_id[m]['label'] for g,m in cfg['quality_models'].items()]
    if server:
        memory = mac_memory.recommendation(cfg, (hw or hardware())['ram_gib'], CATALOG)
        lines.append(memory['heading'])
        lines.extend(memory['lines'][:1])
    if cfg['cleanup_models']:
        labels = {m['id']: m['label'] for m in CATALOG}
        lines.append('Nach erfolgreicher Installation endgültig entfernen: ' + ', '.join(labels[mid] for mid in cfg['cleanup_models']))
    return dict(summary=lines,download_bytes=sum(m['bytes'] for m in CATALOG if llm and m['id'] in cfg['selected_models']))


def atomic_write(path,data,mode=0o600):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,tmp=tempfile.mkstemp(prefix='.'+path.name+'-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(data if isinstance(data,bytes) else data.encode()); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp,mode); os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''): h.update(block)
    return h.hexdigest()


def download(url,destination,expected,progress=lambda text:None,cancel=None):
    destination=Path(destination); destination.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if destination.exists() and sha256(destination)==expected:
        progress('Geprüft, wird wiederverwendet: '+destination.name)
        return destination
    partial=destination.with_name(destination.name+'.part')
    progress('Download: '+destination.name)
    try:
        with urlopen(Request(url,headers={'User-Agent':'kienzledoku-installer/'+VERSION}),timeout=60) as response, open(partial,'wb') as target:
            total=int(response.headers.get('Content-Length') or 0); received=0; last=0
            while True:
                if cancel and cancel.is_set(): raise InterruptedError('Installation abgebrochen.')
                chunk=response.read(2*1024*1024)
                if not chunk: break
                target.write(chunk); received+=len(chunk)
                if time.monotonic()-last>2:
                    progress('%s: %.0f MB%s' % (destination.name,received/1e6,(' / %.0f MB (%.0f %%)'%(total/1e6,min(100,received*100/total))) if total else '')); last=time.monotonic()
        progress(destination.name+': Download vollständig; Prüfsumme wird geprüft.')
        if sha256(partial)!=expected: raise ValueError('Die Prüfsumme stimmt nicht: '+destination.name)
        os.replace(partial,destination)
    finally:
        if partial.exists(): partial.unlink()
    return destination


def model_files(model):
    return model.get('files', [model])


def extract_archive(archive,directory):
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(directory,filter='data')


def require_closed_record(support):
    """Do not restart Commander while a patient's Record window is open."""
    import fcntl
    for path in (Path(support)/'sessions').glob('*/record.lock'):
        with path.open('rb') as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError('Bitte zuerst das offene Patientenfenster in kienzledoku record schließen und die Installation erneut starten.') from None
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def commander_toml(cfg,version_root,support):
    q=lambda s:json.dumps(str(s),ensure_ascii=False)
    enabled=roles(cfg)
    memory=hardware()['ram_gib']; tier=24 if memory>=32 else (16 if memory>=24 else 8)
    local_llm = local_role(cfg,'llm')
    default_grade = next((g for g in GRADES if cfg['quality_models'].get(g) == cfg.get('default_model') and g in cfg['quality_models']),
                         next((g for g in GRADES if g in cfg['quality_models']), 'auto'))
    resident = cfg.get('parallel_model') or cfg['quality_models'].get(default_grade, '')
    data=['[server]','host = '+q('127.0.0.1' if cfg['network']=='local' else cfg['listen_host']),'port = '+str(cfg['listen_port']),
          'auth_enabled = '+str(cfg['auth_enabled']).lower(),'token_env = "KIENZLEDOKU_COMMANDER_TOKEN"',
          '', '[gpu]', 'vram_gib = '+str(tier), '', '[policy]', 'memory_mode = '+q(cfg['memory_mode']),
          'diarization_mode = '+q(cfg['diarization_mode']), 'reanalysis_unload = '+q(cfg['reanalysis_unload']),
          'resident_model = '+q(resident if local_llm and cfg['memory_mode']=='parallel' else ''),
          'asr_lead_ms = '+str(cfg['asr_lead_ms']),
          'asr_on_demand = '+str(cfg['asr_on_demand']).lower(),'enabled_roles = '+json.dumps(enabled),
          'enabled_fields = '+json.dumps(cfg['fields']),
          'default_quality = '+q(default_grade if local_llm else 'auto'),
          'load_timeout = 600', 'backend_timeout = 7200', 'queue_timeout = 3600',
          '', '[backends]', 'platform = "macos"', 'prompt_path = '+q(support/'commander/prompt.txt'),
          'control_dir = '+q(support/'commander/run'), 'llama_binary = '+q(version_root/'llama/llama-server'),
          'asr_url = "http://127.0.0.1:8179"','diar_url = "http://127.0.0.1:8183"','llm_url = "http://127.0.0.1:8086"',
          'asr_command = '+json.dumps([str(version_root/'asr-venv/bin/python'),str(version_root/'local-ai-macos/asr_server_mlx.py')]),
          'diar_command = '+json.dumps([str(version_root/'diar-venv/bin/python'),str(version_root/'local-ai-macos/diarization_server_mps.py')]),
          'asr_model_path = '+q(support/'models'/('whisper-turbo-8bit-mlx' if cfg['asr_model']=='turbo-int8' else 'whisper-large-v3-mlx')),'diar_model_path = '+q(support/'models/pyannote-community-1'),
          '', '[remote_llm]', 'url = '+q(cfg['remote_llm_url']), 'token_env = "KIENZLEDOKU_REMOTE_LLM_TOKEN"',
          '', '[remote_diar]', 'url = '+q(cfg['remote_diar_url']), 'token_env = "KIENZLEDOKU_REMOTE_DIAR_TOKEN"']
    models={m['id']:m for m in CATALOG}
    if local_role(cfg,'llm'):
        for grade,mid in cfg['quality_models'].items():
            m=models[mid]
            data += ['', '[models.'+grade+']', 'path = '+q(support/'models'/mid/m['filename']), 'model_id = '+q(mid),
                     'label = '+q(m['label']), 'context = '+str(m['context']),'slots = 1','kv = "q8_0"']
        for mid in cfg['selected_models']:
            m=models[mid]
            _, parallel = mac_memory.requirements(cfg, m)
            data += ['', '[benchmark_models.'+q(mid)+']', 'path = '+q(support/'models'/mid/m['filename']),
                     'label = '+q(m['label']), 'context = '+str(m['context']), 'slots = 1', 'kv = "q8_0"',
                     'parallel_available = '+str(memory >= parallel).lower(), 'grade = '+q(m['quality']),
                     'ram_required_mib = '+str(math.ceil(mac_memory.model_budget_gib(m)*1024)),
                     'parts = '+json.dumps([part['filename'] for part in model_files(m)])]
            if 'quantization' in m:
                data.append('quantization = '+q(m['quantization']))
    return '\n'.join(data)+'\n'


def local_commander_url(host, port=8185):
    if host == '0.0.0.0':
        host = '127.0.0.1'
    if host == '::':
        host = '::1'
    return 'http://' + ('[' + host + ']' if ':' in host else host) + ':' + str(port)


class Installer:
    def __init__(self,support=None,hw=None):
        self.support=Path(support or support_dir()); self.hw=hw or hardware()
        self.cancel=threading.Event(); self.lock=threading.Lock(); self.proc=None
        self.state=dict(running=False,done=False,error='',step='',message='',progress=0,logs=[],client_installed=False,commander_url='',server_token='',launch_url='')

    def snapshot(self):
        with self.lock: return dict(self.state,logs=list(self.state['logs']))

    def report(self,message,progress=None):
        with self.lock:
            self.state['message']=message
            if progress is not None: self.state['progress']=progress
            self.state['logs']=(self.state['logs']+[message])[-100:]

    def _stop_commander(self,domain,label):
        from kienzledoku_commander.macos_processes import cleanup_after_stop
        subprocess.run(['/bin/launchctl','bootout',domain+'/'+label],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        if cleanup_after_stop(self.support/'commander/run'):
            self.report('Verwaiste eigene Modellprozesse bereinigt.')

    def _wait_commander(self):
        data=tomllib.loads((self.support/'commander/config.toml').read_text())
        policy=data['policy'];roles=set(policy['enabled_roles'])
        parallel=policy.get('memory_mode')=='parallel'
        diar_mode=policy.get('diarization_mode') or ('resident' if parallel else 'serial')
        asr='asr' in roles and not policy.get('asr_on_demand',False)
        required=set()
        if asr:required.add('asr')
        if 'diar' in roles and not data.get('remote_diar',{}).get('url') and (diar_mode=='resident' or diar_mode=='with_asr' and asr):required.add('diar')
        if 'llm' in roles and parallel and not data.get('remote_llm',{}).get('url'):required.add('llm')
        # Each sequential cold start has its own configured limit.
        deadline=time.monotonic()+30+max(1,len(required))*policy.get('load_timeout',600)
        last_reachable=time.monotonic()
        credentials=json.loads((self.support/'commander/credentials.json').read_text())
        headers={'Authorization':'Bearer '+credentials['KIENZLEDOKU_COMMANDER_TOKEN']} if data['server'].get('auth_enabled') else {}
        endpoint = local_commander_url(data['server'].get('host','127.0.0.1'), data['server'].get('port',8185))
        announced=None
        while True:
            if self.cancel.is_set():raise InterruptedError('Installation abgebrochen.')
            try:
                with urlopen(Request(endpoint + '/v1/runtime/status',headers=headers),timeout=2) as response:
                    status=json.loads(response.read(65536))
                last_reachable=time.monotonic()
                if status.get('last_error'):
                    raise RuntimeError('Commander ist erreichbar, konnte aber ein Modell nicht laden. Die vorherige Konfiguration wird wiederhergestellt.')
                loaded=status.get('loaded',{})
                missing=required-{role for role in required if loaded.get(role)}
                if not missing and not status.get('transition_running'):
                    with urlopen(Request(endpoint + '/health',headers=headers),timeout=2) as response:
                        if response.status==200:return
                names={'asr':'Whisper','diar':'Sprechertrennung','llm':'LLM'}
                message='Commander erreichbar – Modelle werden geladen: '+', '.join(names[r] for r in ('asr','diar','llm') if r in missing)
                if not missing:message='Commander schließt den Modellstart ab.'
                if message!=announced:self.report(message);announced=message
            except (OSError,ValueError,KeyError):pass
            if time.monotonic()-last_reachable>=30:
                raise RuntimeError('Commander ist nicht erreichbar. Die vorherige Konfiguration wird wiederhergestellt.')
            if time.monotonic()>=deadline:
                raise RuntimeError('Commander wurde innerhalb der Modellladezeit nicht bereit. Die vorherige Konfiguration wird wiederhergestellt.')
            time.sleep(.5)

    def run(self,argv,env=None):
        if self.cancel.is_set(): raise InterruptedError('Installation abgebrochen.')
        # Only expose known high-level messages. pip/download error output could contain credentials.
        env=dict(os.environ if env is None else env)
        for key in ('PYTHONHOME','PYTHONPATH','DYLD_LIBRARY_PATH','DYLD_FALLBACK_LIBRARY_PATH'):
            env.pop(key,None)
        with tempfile.TemporaryFile() as output:
            self.proc=subprocess.Popen([str(x) for x in argv],stdout=output,stderr=output,env=env,start_new_session=True)
            try:
                while self.proc.poll() is None:
                    if self.cancel.wait(.2):
                        os.killpg(self.proc.pid,signal.SIGTERM)
                        try: self.proc.wait(timeout=10)
                        except subprocess.TimeoutExpired: os.killpg(self.proc.pid,signal.SIGKILL); self.proc.wait()
                        raise InterruptedError('Installation abgebrochen.')
                if self.proc.returncode: raise RuntimeError('Installationsschritt fehlgeschlagen: '+Path(str(argv[0])).name+' (Exit '+str(self.proc.returncode)+'). Bitte Verbindung, Speicherplatz und gegebenenfalls den Hugging-Face-Zugang prüfen.')
            finally: self.proc=None

    def start(self,cfg):
        validate(cfg,self.hw)
        if SEPARATE_CLIENT: check_port(cfg, self.support)
        require_closed_record(self.support)
        if cfg["mode"] != "client" and local_role(cfg,"diar") and not cfg["hf_token"]:
            marker=self.support/"models/pyannote-community-1/.kienzledoku-revision"
            if not marker.is_file() or marker.read_text().strip()!=PYANNOTE_REV:
                raise ValueError("Für die Sprechertrennung bitte zuerst das Hugging-Face-Token eingeben und die Modellbedingungen bestätigen, oder Sprechertrennung abwählen.")
        with self.lock:
            if self.state['running']: raise ValueError('Die Installation läuft bereits.')
            self.cancel.clear(); self.state.update(running=True,done=False,error='',progress=0,logs=[])
        threading.Thread(target=self._work,args=(dict(cfg),),daemon=True).start()

    def _work(self,cfg):
        from installer.update_macos import update_guard, preserve_unselected, stop_idle_launchers
        try:
            with update_guard(self.support):
                self._preserved_versions=preserve_unselected(self.support,Path.home(),cfg['mode']!='client',cfg['mode']!='server' and not SEPARATE_CLIENT)
                if cfg['mode']!='server' and not SEPARATE_CLIENT:stop_idle_launchers(Path.home())
                self._update_guard_held=True
                try:self._work_locked(cfg)
                finally:self._update_guard_held=False
        except Exception as exc:
            message=str(exc) if isinstance(exc,(ValueError,RuntimeError)) else 'Updateprüfung fehlgeschlagen; keine Freigabe zur Bereinigung.'
            with self.lock:self.state.update(running=False,error=message)
            self.report(message)

    def _work_locked(self,cfg):
        version=None
        try:
            self.report('Installation vorbereiten',2)
            self.support.mkdir(parents=True,exist_ok=True,mode=0o700)
            os.chmod(self.support,0o700)
            if SEPARATE_CLIENT and cfg['mode']!='client':
                atomic_write(self.support/RESUME_FILE, json.dumps({k:cfg[k] for k in RESUME_FIELDS}))
            server=cfg['mode']!='client'; client=cfg['mode']!='server'
            client_files=('kienzledoku_window','kienzleconnect','kienzledoku_record_app','kienzledoku_connect_app')
            if production_build(ROOT):
                client_files+=('libkienzledoku_product.dylib','release.json')
            if SEPARATE_CLIENT:
                client_files = ()
            if client and not SEPARATE_CLIENT:
                for name in client_files:
                    if not (ROOT/name).is_file():
                        raise RuntimeError('Installationspaket unvollständig: '+name+' fehlt. Bitte einen korrigierten Installer verwenden.')
            llm=server and local_role(cfg,'llm')
            asr=server and local_role(cfg,'asr')
            size=plan(cfg,self.hw)['download_bytes']+(5*2**30 if asr else 0)+3*2**30
            existing=0
            if llm:
                for m in CATALOG:
                    if m['id'] in cfg['selected_models']:
                        for part in model_files(m):
                            path = self.support/'models'/m['id']/part['filename']
                            if path.is_file() and path.stat().st_size == part['bytes']:
                                existing += part['bytes']
            if shutil.disk_usage(self.support).free<max(2*2**30,size-existing): raise ValueError('Für die gewählten Komponenten ist nicht genug freier Speicherplatz vorhanden.')
            version=self.support/'versions'/(VERSION+'-'+secrets.token_hex(4)); version.mkdir(parents=True)
            from installer.update_macos import mark_version
            mark_version(version)
            for path in ROOT.glob('kienzledoku*.py'): shutil.copy2(path,version/path.name)
            for name in ('kienzledoku_commander','local-ai-macos','assets','installer'):
                shutil.copytree(ROOT/name,version/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            for name in ('LICENSE','NOTICE','prompt_documentation.txt','requirements-asr-client.txt',*client_files):
                if (ROOT/name).is_file(): shutil.copy2(ROOT/name,version/name)
            if SEPARATE_CLIENT and server:
                shutil.copy2(ROOT/'KienzleBench',version/'KienzleBench')
                shutil.copy2(ROOT/'universal.md',version/'universal.md')
            if SEPARATE_CLIENT:
                self.report('Externes Python 3.12 für Commander verwenden', 7)
                if (sys.version_info[:2] != (3, 12) or platform.machine() != 'arm64'
                        or sys.implementation.name != 'cpython' or sys.prefix != sys.base_prefix):
                    raise RuntimeError('Für den Commander wird ein natives externes CPython 3.12 benötigt.')
                python = Path(sys.executable)
            else:
                self.report('Eigene Python-Laufzeit bereitstellen',7)
                packaged=ROOT.parent/'runtime/python'
                if not packaged.is_dir():
                    archive=self.support/'downloads/python.tar.gz'; info=LOCKS['python_'+self.hw['arch']]
                    download(info['url'],archive,info['sha256'],self.report,self.cancel)
                    extract_archive(archive,version/'runtime'); python=version/'runtime/python/bin/python3.12'
                else:
                    shutil.copytree(packaged,version/'runtime/python',symlinks=True)
                    python=version/'runtime/python/bin/python3.12'
            self.run([python,'-m','venv',version/'venv']); runtime=version/'venv/bin/python'
            if client and not SEPARATE_CLIENT:
                self.report('Client-Komponenten einrichten',12)
                wheelhouse=ROOT.parent/'wheelhouse'
                options=['--no-index','--find-links',wheelhouse] if wheelhouse.is_dir() else []
                self.run([runtime,'-m','pip','install',*options,'-r',version/'requirements-asr-client.txt'])
                self.run([runtime,version/'kienzledoku_vad.py'])
            if llm:
                self.report('Metal-Laufzeit bereitstellen',18)
                directories = {MAC_LLAMA_PROFILES.get(mid, ('llama', False))[0] for mid in cfg['selected_models']}
                for directory in sorted(directories):
                    info = LOCKS[directory+'_'+self.hw['arch']]
                    archive = self.support/'downloads'/(directory+'.tar.gz')
                    download(info['url'],archive,info['sha256'],self.report,self.cancel)
                    unpack = version/(directory+'-unpack')
                    extract_archive(archive,unpack)
                    executable, = unpack.rglob('llama-server')
                    shutil.copytree(executable.parent,version/directory,symlinks=True)
                for m in CATALOG:
                    if m['id'] in cfg['selected_models']:
                        self.report('Modell installieren: '+m['label'],25)
                        for part in model_files(m):
                            download(part['url'],self.support/'models'/m['id']/part['filename'],part['sha256'],self.report,self.cancel)
            if asr:
                self.report('Whisper-Laufzeit einrichten',45)
                self.run([python,'-m','venv',version/'asr-venv'])
                from installer.locked_dependencies import install_locked
                install_locked(version/'asr-venv/bin/python', ROOT/'installer/dependency-locks/macos-asr-py312.txt', version/'asr-dependencies.json', self.run)
                self.run([version/'asr-venv/bin/python', version/'kienzledoku_vad.py'])
                if cfg['asr_model']=='turbo-int8':
                    info=json.loads((ROOT/'installer/asr-turbo-mlx.json').read_text())
                    for entry in info:
                        download(entry['url'],self.support/'models/whisper-turbo-8bit-mlx'/entry['filename'],entry['sha256'],self.report,self.cancel)
                else:
                    for name,digest in WHISPER_FILES.items():
                        download('https://huggingface.co/mlx-community/whisper-large-v3-mlx/resolve/'+WHISPER_REV+'/'+name,self.support/'models/whisper-large-v3-mlx'/name,digest,self.report,self.cancel)
            if server and local_role(cfg,'diar'):
                self.report('Sprechertrennung einrichten',60)
                self.run([python,'-m','venv',version/'diar-venv'])
                from installer.locked_dependencies import install_locked
                install_locked(version/'diar-venv/bin/python', ROOT/'installer/dependency-locks/macos-diar-py312.txt', version/'diar-dependencies.json', self.run, dict(os.environ,PYANNOTE_METRICS_ENABLED='0'))
                env=dict(os.environ,HF_TOKEN=cfg['hf_token'],HF_HUB_DISABLE_TELEMETRY='1',PYANNOTE_METRICS_ENABLED='0')
                self.run([version/'diar-venv/bin/python',version/'installer/download_diarization.py',self.support/'models/pyannote-community-1'],env=env)
            if self.cancel.is_set(): raise InterruptedError('Installation abgebrochen.')
            self.report('Konfiguration und Programme fertigstellen',85)
            self._activate(cfg,version,runtime,server,client)
            self.report('Alte Programmstände und Starter bereinigen',95)
            from installer.update_macos import complete_update
            complete_update(self.support,Path.home(),version,preserved=getattr(self,'_preserved_versions',{}),
                            keep_legacy_client=SEPARATE_CLIENT, expected_roles=(('record','connect') if client and not SEPARATE_CLIENT else ())+ (('commander',) if server else ()))
            if cfg['cleanup_models'] and cfg['cleanup_confirmed']:
                self.report('Bestätigte abgewählte Modelldateien prüfen und entfernen',98)
                mac_model_cleanup.remove_models(self.support/'models', CATALOG, cfg['selected_models'] if llm else [], cfg['cleanup_models'])
            self.report('Installation abgeschlossen',100)
            server_host='127.0.0.1'
            if cfg['network']=='lan':
                server_host=cfg['listen_host'] if cfg['listen_host'] not in ('0.0.0.0','::') else next(iter(self.hw.get('lan_addresses',[])),'RECHNER-IP')
            server_url='http://'+('['+server_host+']' if ':' in server_host else server_host)+':'+str(cfg['listen_port'])
            scheme='kienzledoku-record' if cfg['connection_mode']=='direct' else 'kienzledoku'
            launch_url=scheme+'://record?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}'
            if SEPARATE_CLIENT:
                try: (self.support/RESUME_FILE).unlink(missing_ok=True)
                except OSError: self.report('Gespeicherte Modellauswahl konnte nicht entfernt werden.')
            with self.lock: self.state.update(done=True,client_installed=client,commander_url=server_url if server else cfg['commander_url'],server_token=cfg['server_token'] if server and cfg['auth_enabled'] else '',launch_url=launch_url if client else '')
        except Exception as exc:
            # Exceptions deliberately omit dependency output and secret-bearing URLs.
            message=str(exc) if isinstance(exc,(ValueError,InterruptedError,RuntimeError)) else 'Installation fehlgeschlagen ('+type(exc).__name__+'). Bitte Verbindung und Schreibrechte prüfen.'
            with self.lock: self.state['error']=message
            self.report(message)
        finally:
            with self.lock: self.state['running']=False

    def _activate(self,cfg,version,runtime,server,client):
        if not getattr(self,'_update_guard_held',False):require_closed_record(self.support)
        import kienzledoku_config as record
        if client:
            client_cfg=record.load(self.support/'config.toml')
            client_cfg['connection'].update(mode=cfg['connection_mode'],target=cfg['t2med_url'],allow_insecure_tls=cfg['t2med_insecure'])
            client_cfg['commander'].update(enabled=True,url=local_commander_url(cfg['listen_host'] if cfg['network']=='lan' else '127.0.0.1', cfg['listen_port']) if server else cfg['commander_url'],token_file='')
            client_cfg['record']['diarization']=cfg['diarization']
        commander=self.support/'commander'; commander.mkdir(exist_ok=True,mode=0o700)
        credentials_path=commander/'credentials.json'
        credentials=json.loads(credentials_path.read_text()) if credentials_path.exists() else {}
        if server and cfg['auth_enabled']:
            cfg['server_token']=cfg['server_token'] or credentials.get('KIENZLEDOKU_COMMANDER_TOKEN') or secrets.token_urlsafe(32)
            credentials['KIENZLEDOKU_COMMANDER_TOKEN']=cfg['server_token']
        else: credentials.pop('KIENZLEDOKU_COMMANDER_TOKEN',None)
        previous=json.loads((self.support/'installer.json').read_text()) if (self.support/'installer.json').exists() else {}
        for role in ('llm','diar'):
            key='KIENZLEDOKU_REMOTE_'+role.upper()+'_TOKEN'
            if previous.get('remote_'+role+'_url')!=cfg['remote_'+role+'_url']: credentials.pop(key,None)
            if cfg['remote_'+role+'_token']: credentials[key]=cfg['remote_'+role+'_token']
            if not cfg['remote_'+role+'_url']: credentials.pop(key,None)
        if not cfg['remote_llm_url']: credentials.pop('KIENZLEDOKU_REMOTE_LLM_TOKEN',None)
        # Build apps before publishing new settings.
        pending=[]
        if client and not SEPARATE_CLIENT:
            for mode in ('record','connect'):
                pending.append(self._app(version,runtime,mode))
        candidate=version/'commander-candidate.toml'
        if server:
            control=commander/'run'
            control.mkdir(exist_ok=True,mode=0o700)
            os.chmod(control,0o700)
            atomic_write(candidate,commander_toml(cfg,version,self.support))
            # Validate without loading models or binding a service.
            self.run([runtime,version/'installer/service_main.py','--check-config',str(candidate),str(credentials_path)],env=dict(os.environ,**credentials))
        self.run([runtime,'-m','compileall','-q',str(version)])
        changed=[]; previous_plist=None; activated=False; published=[]
        label='de.kienzledoku.commander'; plist=Path.home()/'Library/LaunchAgents'/f'{label}.plist'; domain='gui/'+str(os.getuid())
        def replace(path,raw):
            changed.append((path,path.read_bytes() if path.exists() else None)); atomic_write(path,raw)
        try:
            if server:
                previous_plist=plist.read_bytes() if plist.exists() else None
                self._stop_commander(domain,label)
                replace(commander/'prompt.txt',cfg['prompt'])
                replace(commander/'prompt_multilingual.txt',cfg['multilingual_prompt'])
                replace(credentials_path,json.dumps(credentials))
                replace(commander/'config.toml',candidate.read_bytes())
                service={'Label':label,'ProgramArguments':[str(runtime),str(version/'installer/service_main.py'),str(commander/'config.toml'),str(credentials_path)],'RunAtLoad':True,'KeepAlive':{'SuccessfulExit':False},'WorkingDirectory':str(version),'EnvironmentVariables':{'PYTHONUNBUFFERED':'1','PYTHONDONTWRITEBYTECODE':'1'},'ThrottleInterval':10,'ProcessType':'Background','ExitTimeOut':120}
                replace(plist,plistlib.dumps(service))
            if client:
                changed.append((self.support/'config.toml',(self.support/'config.toml').read_bytes() if (self.support/'config.toml').exists() else None))
                record.save(client_cfg,self.support/'config.toml')
                token=cfg['server_token'] if server and cfg['auth_enabled'] else cfg['commander_token'] if not server else ''
                # Explicit empty value disables a previously stored Commander token.
                replace(self.support/'commander.token',token)
                for staged,destination in pending:
                    backup=version/(destination.stem+'-previous.app')
                    if destination.exists(): destination.rename(backup)
                    staged.rename(destination)
                    published.append(destination)
                    self.run(['/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister','-f',destination])
            if server:
                activated=True
                self.run(['/bin/launchctl','bootstrap',domain,plist])
                self.run(['/bin/launchctl','kickstart',domain+'/'+label])
                self._wait_commander()
            if server and local_role(cfg,'diar'):
                # Installation credential only: separate private file, never
                # in installer.json, Commander settings, plist or logs.
                replace(self.support/'huggingface.token',cfg['hf_token'])
            replace(self.support/'installer.json',json.dumps({k:v for k,v in cfg.items() if k not in (*SECRET_FIELDS, 'cleanup_models', 'cleanup_confirmed')},ensure_ascii=False,indent=2))
        except Exception:
            if activated:self._stop_commander(domain,label)
            for path,previous in reversed(changed):
                if previous is None: path.unlink(missing_ok=True)
                else: atomic_write(path,previous)
            for staged,destination in pending:
                backup=version/(destination.stem+'-previous.app')
                if backup.exists():
                    if destination.exists(): shutil.rmtree(destination)
                    backup.rename(destination)
                elif destination in published and destination.exists():
                    shutil.rmtree(destination)
            if server and previous_plist:
                result=subprocess.run(['/bin/launchctl','bootstrap',domain,plist],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if result.returncode:
                    raise RuntimeError('Vorherige Einstellungen wiederhergestellt, aber der Commander konnte nicht erneut gestartet werden.') from None
                # A cancelled new install still needs a working old service.
                cancelled=self.cancel.is_set();self.cancel.clear()
                try:self._wait_commander()
                finally:
                    if cancelled:self.cancel.set()
            raise

    def _app(self,version,runtime,mode):
        name='kienzledoku '+mode+'.app'; app=version/name
        contents=app/'Contents'; (contents/'MacOS').mkdir(parents=True); (contents/'Resources').mkdir()
        shutil.copy2(version/f'kienzledoku_{mode}_app',contents/'MacOS/kienzledoku')
        shutil.copy2(version/'assets/kienzledoku-record.icns',contents/'Resources/app.icns')
        info=dict(CFBundleIdentifier='de.kienzledoku.app' if mode=='record' else 'de.kienzledoku.connect',CFBundleName='kienzledoku '+mode,CFBundleExecutable='kienzledoku',CFBundlePackageType='APPL',CFBundleVersion=VERSION,CFBundleShortVersionString=VERSION,CFBundleIconFile='app.icns',LSUIElement=True,NSMicrophoneUsageDescription='kienzledoku record benötigt das Mikrofon für die Gesprächsaufzeichnung.',KienzledokuPython=str(runtime),KienzledokuRoot=str(version),KienzledokuMode=mode,CFBundleURLTypes=[dict(CFBundleURLSchemes=['kienzledoku-record' if mode=='record' else 'kienzledoku'])])
        info['NSLocalNetworkUsageDescription']='Kienzledoku verbindet sich mit T2med und Commander im Praxisnetz, um den geöffneten Patienten zu laden und Ihre Dokumentation zu übertragen.'
        info['KienzledokuUpdateLock']=str(self.support/'update.lock')
        atomic_write(contents/'Info.plist',plistlib.dumps(info),0o644)
        self.run(['/usr/bin/codesign','--force','--deep','--sign','-',app])
        self.run(['/usr/bin/codesign','--verify','--deep','--strict',app])
        destination=Path.home()/'Applications'/name; destination.parent.mkdir(exist_ok=True)
        return app,destination
