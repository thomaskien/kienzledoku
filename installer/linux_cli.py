#!/usr/bin/env python3
"""KienzleDoku Linux suite for Ubuntu 24.04 and 26.04 x86_64."""
import argparse
import hashlib
import getpass
import json
import os
from pathlib import Path
import platform  # noqa: F401 - exposed to the Linux platform checks
import shlex
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import kienzledoku_config as client_config
from kienzledoku_document import (DEFAULT_DOCUMENT_FIELDS, DOCUMENT_FIELDS, DOCUMENT_LABELS,
                                   multilingual_template, upgrade_default_prompt)
from kienzledoku_product_key import production_build
from installer.linux_uninstall import Uninstaller
from kienzledoku_linux_runtime import ubuntu_version as ubuntu_version
sys.path.insert(0, str(ROOT/'server-windows/linux'))
from model_cleanup import cleanup_prompt
from installer import linux_terminal as ui
from native_gpu import gpu_inventory, local_role, native_catalog, primary_gpu

VERSION=(ROOT/'linux/VERSION').read_text().strip()
VRAM_CALCULATOR='https://kienzledoku.de/benchmarks.html#vram'
GPU_ROLES={'asr':'Whisper', 'diar':'pyannote', 'llm':'LLM'}
GRADES=('basis','gruendlich','sehr_gruendlich')
GRADE_LABELS={'basis':'Basis','gruendlich':'Gründlich','sehr_gruendlich':'Sehr gründlich'}
DIARIZATION_MODES={'resident':'Immer im Grafikspeicher halten','with_asr':'Gemeinsam mit Whisper laden und entladen','serial':'Nur zur Sprechertrennung laden'}
DEFAULTS=dict(basis='qwen4-q4',gruendlich='gemma12-q8',sehr_gruendlich='27b-q4')
FIELDS=DOCUMENT_FIELDS
DOCS='https://github.com/thomaskien/kienzledoku#t2med-einrichten-und-verwenden'
SERVER_STATE=Path('/var/lib/kienzledoku-server/windows-config.json')
SERVER_TOKENS=Path('/etc/kienzledoku-server/token.env')

def read_server_file(path):
    if not path.exists(): return ''
    try:
        return path.read_text()
    except PermissionError:
        # The server installer already requires sudo; capture its private state
        # without exposing the contents in terminal output or command arguments.
        return subprocess.check_output(['sudo',sys.executable,'-c',
            'from pathlib import Path;import sys;print(Path(sys.argv[1]).read_text())',str(path)],text=True)

def previous_server_settings():
    raw=read_server_file(SERVER_STATE)
    if not raw:return {}
    try:
        value=json.loads(raw)
        if not isinstance(value,dict): raise ValueError()
        return value
    except ValueError:
        raise ValueError('Vorhandene Servereinstellungen konnten nicht gelesen werden; sie werden nicht durch Standardwerte ersetzt.') from None

def previous_server_tokens():
    tokens={}
    for line in read_server_file(SERVER_TOKENS).splitlines():
        key,separator,value=line.partition('=')
        if separator and key in ('KIENZLEDOKU_COMMANDER_TOKEN','KIENZLEDOKU_REMOTE_LLM_TOKEN','KIENZLEDOKU_REMOTE_DIAR_TOKEN'):
            if len(value)>4096 or any(c.isspace() for c in value):
                raise ValueError('Vorhandene Token-Datei enthält eine ungültige Einstellung.')
            tokens[key]=value
    return tokens

def token_answer(label,existing='',optional=False):
    if existing:print('Vorhandener '+label+' erkannt (Wert bleibt verborgen).')
    hint='Enter = übernehmen' if existing else 'leer = optional' if optional else 'leer = automatisch erzeugen'
    value=secret_input(label+' (unsichtbar; '+hint+('; - = entfernen' if optional and existing else '')+'): ')
    if value=='-' and optional:return ''
    return value or existing

def gpu_choices(cfg, previous):
    roles = [key for key in GPU_ROLES if local_role(cfg, key)]
    if not roles:
        return {}, {}
    cards = gpu_inventory()
    by_index = {str(card['index']): uid for uid, card in cards.items()}
    for card in cards.values():
        print(f"GPU {card['index']} — {card['name']} ({card['total']} MiB physisch)")
    chosen = {}
    for role in roles:
        saved = previous.get('GpuUuids', {}).get(role)
        default = by_index.get(str(previous.get('GpuIndex'))) if saved is None else saved
        missing = (saved is not None and saved not in cards) or (saved is None and 'GpuIndex' in previous and default is None)
        if missing:
            print(f'Bisherige GPU für {GPU_ROLES[role]} fehlt. Bitte neu zuordnen.')
        if len(cards) == 1 and not missing:
            chosen[role] = next(iter(cards))
        else:
            index = str(cards[default]['index']) if default in cards else ''
            while True:
                answer = (pick("Grafikkarte für "+GPU_ROLES[role],
                               {i:f"GPU {i} · {cards[u]['name']}" for i,u in by_index.items()},index)
                          if ui.interactive() else ask('GPU-Index für '+GPU_ROLES[role], index))
                if answer in by_index:
                    chosen[role] = by_index[answer]
                    break
                print('Bitte einen angezeigten GPU-Index eingeben.')
        print(f"{GPU_ROLES[role]} auf GPU {cards[chosen[role]]['index']} — {cards[chosen[role]]['name']}")
    return cards, chosen


def vram_hint(reference, model, card):
    peak = reference.get(model)
    if peak is None:
        return 'VRAM-Bedarf unbestätigt'
    message = f"gemessene Prozessspitze {peak} MiB · GPU {card['index']}: {card['total']} MiB physisch"
    if peak > card['total']:
        message += ' — ÜBERSTEIGT den physischen VRAM; weiterhin auswählbar'
    return message


def operating_answers(catalog, selected, previous):
    if not selected:
        return ''
    saved = previous.get('ParallelModel')
    if saved is None:
        saved = next((key for key, profile in previous.get('Profiles', {}).items()
                      if profile.get('Mode') == 'parallel'), '')
    while True:
        mode = ask('Modellbetrieb: seriell / parallel', 'parallel' if saved in selected else 'seriell').lower()
        if mode in ('seriell', 'serial'):
            return ''
        if mode == 'parallel':
            if len(selected) == 1:
                return selected[0]
            for key in selected:
                print(key+' — '+catalog[key]['label'])
            while True:
                model = (pick('Parallel vorgehaltenes Modell',{k:catalog[k]['label'] for k in selected},saved)
                         if ui.interactive() else ask('Parallel vorgehaltenes Modell', saved if saved in selected else ''))
                if model in selected:
                    return model
                print('Bitte ein ausgewähltes Modell eingeben.')
        print('Bitte seriell oder parallel wählen.')


def remote_address(label, previous):
    from urllib.parse import urlsplit
    while True:
        value = ask(label + ' (optional, - = entfernen)', previous)
        if value in ('', '-'):
            return ''
        try:
            url = urlsplit(value)
            if (url.scheme in ('http','https') and url.hostname and url.port
                    and url.username is None and url.password is None and url.path in ('','/')
                    and not url.query and not url.fragment and not any(c.isspace() for c in value)):
                return value
        except ValueError:
            pass
        print('Bitte eine Commander-Adresse mit Port wie http://10.1.1.3:8185 eingeben.')


def ask(label,default=''):
    if ui.interactive():
        choices = None
        if label.startswith("Serverdienste:"):
            choices = dict(full="Alle Dienste", asr="Whisper", llm="LLM", llm_diar="LLM und pyannote", diar="pyannote")
        elif label.startswith("Sprechertrennung:"):
            choices = DIARIZATION_MODES
        elif label.startswith("Modellbetrieb:"):
            choices = dict(seriell="Seriell", parallel="Parallel")
        elif label.startswith("Whisper-Modell:"):
            choices = {"large-v3":"Whisper Large v3", "turbo-int8":"Whisper Large v3 Turbo"}
        elif label.startswith("Prompt:"):
            choices = {"übernehmen":"Übernehmen","bearbeiten":"Im Editor bearbeiten","standard":"Standard wiederherstellen"}
        if choices:
            return pick(label,choices,default)
    value = ui.ask(label,default)
    if value == '0' and not label.startswith('GPU-Index'):
        raise ui.Cancel()
    return value


def pick(label,choices,default=''):
    selected = list(choices).index(default)+1 if default in choices else None
    return ui.choose(label,choices,selected)


def yes(label,default=False):
    return ui.yes(label,default)


def secret_input(label):
    return ui.read(label,secret=True) if ui.interactive() else getpass.getpass(label)


def private_write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(path,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f: f.write(value)
    os.chmod(path,0o600)

def migrate_prompt(previous):
    default = (ROOT/'prompt_documentation.txt').read_text(encoding='utf-8')
    if not previous or hashlib.sha256(previous.replace('\r\n','\n').encode()).hexdigest() == '09d490f880398b780ad3bc25c77cd201f7c87a379646e43ce71ad01eb47d306b':
        return default
    return upgrade_default_prompt(previous, default)


def prompt_edit(value, multilingual=False):
    while True:
        print('\n' + ('Mehrsprachige Gespräche' if multilingual else 'Commander-Prompt') + '\n' + value)
        action=ask('Prompt: übernehmen / bearbeiten / standard','übernehmen').lower()
        if action in ('übernehmen','uebernehmen'): return value
        if action=='standard':
            default = (ROOT/'prompt_documentation.txt').read_text()
            value = multilingual_template(default) if multilingual else default
            continue
        if action=='bearbeiten':
            with tempfile.TemporaryDirectory(prefix='kienzledoku-prompt-') as temp:
                p=Path(temp)/'prompt.txt';private_write(p,value)
                subprocess.run(shlex.split(os.environ.get('EDITOR','nano'))+[str(p)],check=True)
                changed=p.read_text()
                if changed.strip() and len(changed)<200000: value=changed
                else: print('Der Prompt darf nicht leer oder größer als 200000 Zeichen sein.')

def server_answers(previous=None):
    if previous is None: previous=previous_server_settings()
    catalog=native_catalog(ROOT/'server-windows')
    reference=json.loads((ROOT/'server-windows/linux/vram-reference.json').read_text())
    print('\nLokaler Server: NVIDIA Turing (GTX 16 / RTX 20) oder neuer, ab 4 GB VRAM.')
    while True:
        role=ask('Serverdienste: full / asr / llm / llm_diar / diar',previous.get('ServerRole','full'))
        if role in ('full','asr','llm','llm_diar','diar'): break
        print('Ungültige Serverrolle.')
    print('Commander-Adressen beispielsweise http://10.0.83.140:8185')
    remote=remote_address('Anderer Commander für LLM', previous.get('RemoteLlmUrl',''))
    remote_diar=remote_address('Anderer Commander für Sprechertrennung', previous.get('RemoteDiarUrl',''))
    location = dict(ServerRole=role, RemoteLlmUrl=remote, RemoteDiarUrl=remote_diar)
    ui.section('Commander · Grafik und Modelle', 'Wählen Sie für jeden lokalen Dienst die passende GPU und die gewünschten Modelle.')
    cards, assignments = gpu_choices(location, previous)
    device = primary_gpu({'GpuUuids':assignments})
    gpu_index = cards[device]['index'] if device else 0
    print('VRAM-Rechner: '+VRAM_CALCULATOR)
    print('Referenzwerte je Modell bei angegebenem Kontext. Gemeinsam geladene Dienste und der Desktop benötigen zusätzlich Speicher.')
    selected=[];mapping={}
    if 'llm' in assignments:
        card = cards[assignments['llm']]
        labels = {key:f"{key} — {model['label']} ({GRADE_LABELS[model['grade']]}, {model['profile']['context']} Token) · {vram_hint(reference,key,card)}" for key,model in catalog.items()}
        if not ui.interactive():
            print(*labels.values(),sep='\n')
        selected_default=','.join(k for k in previous.get('Models', []) if k in catalog)
        while True:
            if ui.interactive():
                indices = ','.join(str(list(catalog).index(k)+1) for k in selected_default.split(',') if k)
                selected = ui.choose('Zu installierende Modelle', labels, indices, multiple=True)
            else:
                selected=[k.strip() for k in ask('Zu installierende Modelle, durch Komma getrennt',selected_default).split(',')]
            if selected and len(set(selected))==len(selected) and all(k in catalog for k in selected): break
            print('Bitte eindeutige Modell-IDs aus der Liste wählen.')
        print('\nModelle den Verarbeitungsstufen zuordnen:')
        print('Enter übernimmt das angezeigte Modell. Weitere installierte Modelle bleiben zum späteren Umschalten verfügbar.')
        mapping={}
        for grade in GRADES:
            label=GRADE_LABELS[grade]
            options=[k for k in selected if catalog[k]['grade']==grade]
            if not options:
                print(label+': nicht verfügbar — kein Modell dieser Stufe ausgewählt.')
                continue
            for key in options:print('  '+label+': '+key+' — '+catalog[key]['label'])
            while True:
                saved=previous.get('QualityModels',{}).get(grade,DEFAULTS[grade])
                if ui.interactive():
                    mapping[grade]=pick(label+' · Aktives Modell',{k:catalog[k]['label'] for k in options},saved if saved in options else options[0])
                    break
                chosen=ask(label+' — aktives Modell ('+', '.join(options)+')',saved if saved in options else options[0])
                if chosen in options: mapping[grade]=chosen;break
                print('Bitte eine der oben für '+label+' angezeigten Modell-IDs wählen.')
    remove = cleanup_prompt(Path('/opt/kienzledoku-server/models'), catalog, selected, yes)
    parallel=operating_answers(catalog,selected,previous)
    reanalysis = previous.get('ReanalysisUnload', 'if_needed')
    if 'llm' in assignments and ('asr' in assignments or 'diar' in assignments):
        always = yes('Bei jeder Nachanalyse mit einem anderen LLM Audio-Modelle gemäß Betriebsart entladen? '
                     '(Nein = nur bei knappem Grafikspeicher)', reanalysis == 'always')
        reanalysis = 'always' if always else 'if_needed'
    on_demand=previous.get('AsrOnDemand',True)
    if 'asr' in assignments:
        on_demand=yes('Whisper erst bei Bedarf laden?',on_demand)
    old_fields=previous.get('EnabledFields',DEFAULT_DOCUMENT_FIELDS)
    ui.section('Commander · Dokumentation', 'Diese Felder werden für die Dokumentation angeboten.')
    while True:
        fields=[]
        for field in FIELDS:
            label = DOCUMENT_LABELS[field] + (' (SOZ)' if field == 'sozialanamnese' else '')
            if yes('Feld '+label+' verwenden?', field in old_fields):
                fields.append(field)
        if fields: break
        if not ui.interactive(): raise ValueError('Mindestens ein Feld auswählen.')
        print('Mindestens ein Feld auswählen.')
    diarization_mode = previous.get('DiarizationMode') or 'serial'
    if 'diar' in assignments:
        print('pyannote Community-1 · '+vram_hint(reference,'pyannote',cards[assignments['diar']]))
        for key,label in DIARIZATION_MODES.items():
            print(key+' — '+label)
        while True:
            diarization_mode=ask('Sprechertrennung: resident / with_asr / serial',diarization_mode)
            if diarization_mode in DIARIZATION_MODES: break
            print('Bitte resident, with_asr oder serial wählen.')
    asr_lead_ms = previous.get('AsrLeadMs', 4000)
    asr_model = previous.get('AsrModel', '')
    if 'asr' in assignments:
        for key, label in [('large-v3','Whisper Large v3'), ('turbo-int8','Whisper Large v3 Turbo')]:
            print(f"{key} — {label} INT8/FP32 · {vram_hint(reference,key,cards[assignments['asr']])}")
        while True:
            asr_model=ask('Whisper-Modell: large-v3 / turbo-int8',previous.get('AsrModel',''))
            if asr_model in ('large-v3','turbo-int8'): break
            print('Bitte large-v3 oder turbo-int8 wählen.')
        choices = {'0,7': 700, '2': 2000, '4': 4000, '6': 6000, '8': 8000}
        default = next((s for s, ms in choices.items() if ms == asr_lead_ms), '4')
        print('Whisper-Vorlauf für Deutsch an allen Record-Arbeitsplätzen. Mehrsprachig bleibt bei 0,7 s.')
        print('0,7 s sparsam für schwache Hardware oder viele Aufnahmen, 2 s reduziert, '
              '4 s ausgewogen (empfohlen), 6 s erweitert, 8 s maximal.')
        while True:
            lead = ask('Whisper-Vorlauf in Sekunden (0,7 / 2 / 4 / 6 / 8)', default).replace('.', ',')
            if lead in choices:
                asr_lead_ms = choices[lead]
                break
            print('Bitte 0,7, 2, 4, 6 oder 8 wählen.')
    standard = (ROOT/'prompt_documentation.txt').read_text()
    prompt = migrate_prompt(previous.get('PromptText'))
    second = previous.get('MultilingualPromptText')
    if second:
        second = upgrade_default_prompt(second, multilingual_template(standard), multilingual=True)
    if 'llm' in assignments:
        prompt = prompt_edit(prompt)
        second = prompt_edit(second or multilingual_template(prompt), multilingual=True)
    ui.section('Commander · Zugriff', 'Legen Sie fest, welche Anwendungen den Server nutzen dürfen.')
    print('Der Token schützt auch /universal/v1. Ohne Token können alle erreichbaren Geräte Anfragen stellen.')
    auth=yes('Commander-Zugang mit Token schützen?',previous.get('AuthEnabled',False))
    old_tokens=previous_server_tokens() if auth or remote or remote_diar else {}
    token=token_answer('Commander-Token',old_tokens.get('KIENZLEDOKU_COMMANDER_TOKEN','')) if auth else ''
    old_remote=old_tokens.get('KIENZLEDOKU_REMOTE_LLM_TOKEN','') if remote==previous.get('RemoteLlmUrl') else ''
    remote_token=token_answer('LLM-Commander-Token',old_remote,optional=True) if remote else ''
    old_diar_token=old_tokens.get('KIENZLEDOKU_REMOTE_DIAR_TOKEN','') if remote_diar==previous.get('RemoteDiarUrl') else ''
    remote_diar_token=token_answer('Diarisierungs-Commander-Token',old_diar_token,optional=True) if remote_diar else ''
    for secret in (token,remote_token,remote_diar_token):
        if len(secret)>4096 or any(c.isspace() for c in secret): raise ValueError('Token darf keine Leerzeichen enthalten.')
    hf=os.environ.get('HF_TOKEN','')
    if not hf:
        for p in (client_config.config_dir()/'huggingface.token',Path.home()/'.cache/huggingface/token'):
            if p.is_file(): hf=p.read_text().strip();break
    if hf:
        print('Vorhandener Hugging-Face-Token erkannt (Wert bleibt verborgen).')
        if yes('Vorhandenen Hugging-Face-Token verwenden?',True): pass
        else: hf=secret_input('Hugging-Face-Read-Token (unsichtbar): ')
    else: hf=secret_input('Hugging-Face-Read-Token (Whisper/pyannote, unsichtbar): ')
    # Cached models or ungated ASR/LLM downloads do not require a token.

    memory=os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')
    budget=max((n for n in (16,24,28,32) if memory/1024**3>=n+1),default=0)
    if not budget: raise ValueError('Für diesen Server mindestens 20 GiB Arbeitsspeicher einplanen.')
    if previous.get('WslRamGiB') in (16,24,28,32) and previous['WslRamGiB']<=budget:
        budget=previous['WslRamGiB']
    default_model=previous.get('DefaultModel')
    if default_model not in mapping.values():default_model=next(iter(mapping.values()),'')
    cfg=dict(Version=VERSION,ServerRole=role,AsrLeadMs=asr_lead_ms,AsrModel=asr_model or 'large-v3',RemoteDiarUrl=remote_diar,Models=selected,DefaultModel=default_model,QualityModels=mapping,
        Profiles={k:dict(Mode='parallel' if k==parallel else 'serial') for k in selected},ParallelModel=parallel,AudioCache=previous.get('AudioCache','ram'),WslRamGiB=budget,
        ReanalysisUnload=reanalysis,GpuUuids=assignments,GpuIndex=gpu_index,EnabledFields=fields,PromptText=prompt,MultilingualPromptText=second,AuthEnabled=auth,AsrOnDemand=on_demand,DiarizationMode=diarization_mode,RemoteLlmUrl=remote,
        VerifyModelFiles=previous.get('VerifyModelFiles',True),ForceModelVerification=False)
    if remove:
        cfg['RemoveModels'] = remove
    for key in selected:
        if budget<catalog[key].get('ram_audio_min_wsl_gib',0): cfg['AudioCache']='disk'
    cfg['NativeBind']='0.0.0.0' if yes('Commander im lokalen Netzwerk anbieten?',previous.get('NativeBind')=='0.0.0.0') else '127.0.0.1'
    if 'llm' in assignments:
        print('\nModellbetrieb: '+('parallel — '+catalog[parallel]['label'] if parallel else 'seriell'))
    for role_id, uid in assignments.items():
        card = cards[uid]
        print(f"{GPU_ROLES[role_id]}: GPU {card['index']} — {card['name']} ({card['total']} MiB)")
    if 'asr' in assignments:
        print('Whisper-Vorlauf für Deutsch · '+lead+' s')
        print('Whisper: '+asr_model+' INT8/FP32 · '+('erst bei Bedarf laden' if on_demand else 'beim Dienststart laden'))
    if 'diar' in assignments:
        print('Sprechertrennung: '+DIARIZATION_MODES[diarization_mode])
    for grade,key in mapping.items():print(GRADE_LABELS[grade]+': '+catalog[key]['label'])
    return cfg,hf,token,remote_token,remote_diar_token

def configure_client(local,token):
    cfg=client_config.load()
    cfg['connection']['mode']=ask('FHIR-Verbindung direct oder connect',cfg['connection']['mode'])
    cfg['connection']['target']=ask('T2med-FHIR-Adresse',cfg['connection']['target'])
    cfg['connection']['ca_file']=ask('CA-Zertifikat, optional',cfg['connection']['ca_file'])
    cfg['connection']['allow_insecure_tls']=yes('Lokales T2med-Zertifikat ohne Prüfung akzeptieren?',cfg['connection']['allow_insecure_tls'])
    cfg['commander']['enabled']=True
    cfg['commander']['url']='http://127.0.0.1:8185' if local else ask('Commander-Adresse (z. B. http://10.0.83.140:8185)',cfg['commander']['url'])
    if not local:
        print('Ein leerer Token lässt einen vorhandenen privaten Token unverändert.')
        token=secret_input('Commander-Token (optional, unsichtbar): ')
    client_config.validate(cfg)
    return cfg,token

def self_test():
    required=['kienzledoku.py','installer/linux_server.py','installer/linux_uninstall.py','linux/install_client.sh','server-windows/linux/install_server.py','server-windows/models.json','prompt_documentation.txt','native/KienzledokuWindowLinux.c','build_native_window_linux.sh']
    required += ['server-windows/linux/native-models.json','server-windows/linux/native_gpu.py',
                 'server-windows/linux/vram-reference.json','server-windows/linux/runtime/turbo_asr.py']
    for name in required:
        if not (ROOT/name).is_file(): raise ValueError('Datei fehlt: '+name)
    for path in [ROOT/'installer/linux_cli.py',ROOT/'installer/linux_server.py',ROOT/'installer/linux_uninstall.py']:
        compile(path.read_bytes(),str(path),'exec')
    subprocess.run(['bash','-n',str(ROOT/'linux/install_client.sh')],check=True)
    profile=(ROOT/'linux/kienzledoku.apparmor').read_text()
    assert 'userns,' in profile and 'apparmor_restrict_unprivileged_userns=0' not in profile
    print(f'SELF-TEST OK — kienzledoku {VERSION} Linux, ohne Systemänderungen')

def uninstall(choice,remove_models,remove_settings):
    Uninstaller.options(choice,remove_models,remove_settings)
    client=choice in ('client','both');server=choice in ('server','both')
    helper=[sys.executable,'-I','-B',str(ROOT/'installer/linux_uninstall.py'),'--components','server']
    if remove_models: helper.append('--remove-models')
    if remove_settings: helper.append('--remove-settings')
    local=Uninstaller()
    if client: local.plan(Uninstaller.options('client',False,remove_settings))
    if server and os.geteuid()!=0:
        if client: subprocess.run(['sudo',*helper,'--preflight'],check=True)
    if client: local.execute(Uninstaller.options('client',False,remove_settings))
    if server:
        if os.geteuid()==0: local.execute(Uninstaller.options('server',remove_models,remove_settings))
        else: subprocess.run(['sudo',*helper],check=True)
    owners = ([f'client-{os.getuid()}'] if client else []) + (['server'] if server else [])
    for owner in owners:
        if (Path('/usr/local/lib/kienzledoku-bench/components')/owner).is_file():
            privilege = [] if os.geteuid() == 0 else ['sudo']
            subprocess.run([*privilege,'/usr/bin/python3',str(ROOT/'linux/install_bench.py'),'remove',owner],check=True)
    print(f'\nKienzledoku {VERSION} deinstalliert. Modelle: '+
          ('entfernt' if remove_models else 'beibehalten')+'; Einstellungen: '+
          ('entfernt.' if remove_settings else 'beibehalten.'))

def previous_components():
    state = client_config.config_dir()/'installer.json'
    if state.is_file():
        try:
            choice = json.loads(state.read_text()).get('components')
            if isinstance(choice,list):
                choice='both' if set(choice)=={'client','server'} else choice[0] if len(choice)==1 else None
            if choice in ('client','server','both'): return 'server' if os.geteuid()==0 else choice
            raise ValueError()
        except (ValueError,TypeError,AttributeError):
            raise ValueError('Gespeicherte Komponentenauswahl ist ungültig; Einstellungen werden nicht ersetzt.') from None
    server = SERVER_STATE.is_file()
    client = (client_config.config_dir()/'config.toml').is_file() and os.geteuid()!=0
    return 'both' if server and client else 'server' if server or os.geteuid()==0 else 'client'

CENTRAL_CONNECT=Path('/usr/local/bin/kienzleconnect')


def connect_roles(source, plan_only):
    """Plan all four module roles together against the central Connect installation."""
    binary=CENTRAL_CONNECT
    if not binary.is_file() or not os.access(binary,os.X_OK):
        raise ValueError('Zuerst das zentrale KienzleDoku Connect 2.1 einrichten.')
    if os.geteuid()==0:
        resolved=binary.resolve(strict=True)
        for part in (binary,*binary.parents,resolved,*resolved.parents):
            if part.stat().st_uid or part.stat().st_mode & 0o022:
                raise ValueError('Der zentrale Connect-Pfad muss administrativ geschützt sein.')
    with source.open('rb') as f:
        raw=f.read(131073)
    if len(raw)>131072: raise ValueError('Rollenplan zu groß.')
    request=json.loads(raw)
    if not isinstance(request,dict) or set(request)!={'changes'} or not isinstance(request['changes'],list):
        raise ValueError('Rollenplan mit einer Liste changes erwartet.')
    def invoke(verb):
        result=subprocess.run([binary,verb],input=json.dumps(request,ensure_ascii=False),text=True,
                              capture_output=True,timeout=30)
        if result.returncode:
            raise ValueError('Connect-Rollen konnten nicht übernommen werden. '+result.stderr.strip())
        return json.loads(result.stdout)
    plan=invoke('--plan-roles')
    if plan_only:
        print(json.dumps(plan,ensure_ascii=False))
        return
    if not plan['changes']:
        print('Die Connect-Rollen sind bereits eingerichtet.')
        return
    print('KienzleDoku Connect 2.1 · geplante Änderungen')
    for item in request['changes']:
        role='Dienst' if item['role']=='service' else 'Arbeitsplatz'
        state='aktivieren' if item['enabled'] else 'deaktivieren'
        print('  '+item['module']+' · '+role+' · '+state)
        for key in ('mode','url','ca_file','adapter','account','workstation','default_device','default_tablet','devices'):
            if key in item: print('    '+key+' = '+json.dumps(item[key],ensure_ascii=False))
    if not yes('Diese Rollen gemeinsam in Connect speichern?',False): return
    request['revision']=plan['revision']
    invoke('--apply-roles')
    print('Connect-Rollen gespeichert. Dienste und Programmdateien bleiben unverändert.')


def install_selected(choice,answers,skip_packages,t2med,root,tid,record=None):
    server=choice in ('server','both')
    client=choice in ('client','both')
    cfg,hf,token,remote_token,remote_diar_token=answers or (None,'','','','')
    if client:
        client_cfg=client_config.load()
        client_cfg['connection'].update(mode='connect',target=t2med['target'],ca_file=t2med.get('ca_file',''),allow_insecure_tls=False)
        client_token=token
        client_cfg['commander']['enabled']=True
        if server:
            client_cfg['commander']['url']='http://127.0.0.1:'+str(cfg.get('CommanderPort',8185))
        elif record is not None:
            client_cfg['commander']['url'],client_token=record
        else:
            client_cfg['commander']['url']=ask('Commander-Adresse',client_cfg['commander']['url'])
            client_token=secret_input('Commander-Token (leer behält bisherigen Wert): ')
        client_config.validate(client_cfg)
    if server:
        with tempfile.TemporaryDirectory(prefix='kienzledoku-install-') as temp:
            td=Path(temp);private_write(td/'config.json',json.dumps(cfg));private_write(td/'hf.token',hf)
            private_write(td/'commander.token',token);private_write(td/'remote.token',remote_token);private_write(td/'remote-diar.token',remote_diar_token)
            privilege=[] if os.geteuid()==0 else ['sudo']
            subprocess.run([*privilege,sys.executable,'-I','-B',str(root/'installer/linux_server.py'),'--source',str(root),'--config',str(td/'config.json'),'--hf-token-file',str(td/'hf.token'),'--token-file',str(td/'commander.token'),'--remote-token-file',str(td/'remote.token'),'--remote-diar-token-file',str(td/'remote-diar.token')],check=True)
            # Generated tokens are read through sudo, never passed on the command line.
            if cfg['AuthEnabled'] and not token:
                client_token=subprocess.check_output([*privilege,sys.executable,'-c',"from pathlib import Path;print(Path('/etc/kienzledoku-server/token.env').read_text().splitlines()[0].split('=',1)[1])"],text=True).strip()
        private_write(client_config.config_dir()/'huggingface.token',hf)
    if client:
        cmd=['bash',str(root/'linux/install_client.sh'),'--non-interactive']
        if skip_packages: cmd.append('--skip-packages')
        subprocess.run(cmd,check=True,env=dict(os.environ,KIENZLEDOKU_SUITE='1',KIENZLEDOKU_SUITE_TX=tid,PYTHONDONTWRITEBYTECODE='1'))
        client_config.save(client_cfg)
        if client_token: client_config.store_commander_token(client_token)
        elif server: (client_config.config_dir()/'commander.token').unlink(missing_ok=True)
        scheme='kienzledoku' if client_cfg['connection']['mode']=='connect' else 'kienzledoku-record'
        print('\nT2med: nach dritt suchen → Drittanbieter-Zugriffe verwalten.')
        print('Per Produktcode aktivieren → Produktcode kienzledoku eingeben und bestätigen.')
        print('Dr. Thomas Kienzle - KienzleDoku erscheint mit einem grünen Statuspunkt.')
        if production_build(ROOT): print('Für die URL den aktivierten Eintrag KienzleDoku verwenden.')
        else: print('Aktueller Teststand mit Demo-Key: für die URL weiter T2med-Demo → Bearbeiten wählen.')
        print('Bezeichnung: kienzledoku record. Vollständige Adresse kopieren:\n')
        print(scheme+'://record?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}')
        print('\nAusführliche Anleitung: '+DOCS)
    if client: private_write(client_config.config_dir()/'installer.json',json.dumps({'components':choice}))
    print(f'\nkienzledoku {VERSION} installiert.')


def main():
    from installer import linux_suite
    from installer.linux_plan import INTENTS
    parser=argparse.ArgumentParser(description='KienzleDoku 2.2.3 • Linux-Komplettpaket für Ubuntu x86_64')
    parser.add_argument('--self-test',action='store_true',help='Integrität und Modulkatalog prüfen')
    parser.add_argument('--plan',action='store_true',help='Auswahl ohne Systemänderungen prüfen')
    parser.add_argument('--components',choices=('client','server','both'),help='Voreinstellungen für Record und Commander')
    parser.add_argument('--modules',help='Arbeitsplatzmodule, mit Komma getrennt')
    parser.add_argument('--services',help='Serverdienste, mit Komma getrennt')
    parser.add_argument('--tools',choices=('bench',))
    parser.add_argument('--suite',type=Path,metavar='DATEI',help='Modulauswahl und Einstellungen als JSON')
    parser.add_argument('--action',choices=INTENTS)
    parser.add_argument('--list-modules',action='store_true')
    parser.add_argument('--status',action='store_true')
    parser.add_argument('--rollback',metavar='VORGANG',help='Connect, Desktop-Zuordnung und Fachmodule zurücknehmen')
    parser.add_argument('--skip-packages',action='store_true')
    parser.add_argument('--uninstall',action='store_true')
    parser.add_argument('--system-step',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--connect-roles',type=Path,metavar='JSON',help='Connect-Rollen separat verwalten')
    args=parser.parse_args()
    if args.uninstall and args.action and args.action!='remove':
        parser.error('Widersprüchliche Aktionen.')
    if args.system_step:
        from installer.linux_system import main as admin
        admin();return
    if args.connect_roles:
        if any(v for k,v in vars(args).items() if k not in ('connect_roles','plan')):
            parser.error('--connect-roles kann nur mit --plan kombiniert werden.')
        connect_roles(args.connect_roles,args.plan);return
    if args.self_test:
        if (ROOT/'files.json').exists():
            linux_suite.verify(ROOT)
            linux_suite.validate_packages(ROOT)
            print('SHA-256 und 7 Linux-Modulpakete geprüft.')
        self_test();return
    linux_suite.run(args,sys.modules[__name__])


if __name__=='__main__':
    try: main()
    except (ui.Cancel,ui.Back):
        print('\nVorgang abgebrochen.');sys.exit(130 if '--system-step' in sys.argv else 0)
    except (ValueError,OSError) as exc:
        print('Vorgang nicht abgeschlossen • '+str(exc),file=sys.stderr);sys.exit(1)
    except (KeyboardInterrupt,EOFError):
        print('Abgebrochen.',file=sys.stderr);sys.exit(130)
    except (subprocess.SubprocessError,KeyError,TypeError):
        print('Vorgang nicht abgeschlossen. Installationsschritt, Eingaben oder Systemdienst prüfen.',file=sys.stderr);sys.exit(1)
