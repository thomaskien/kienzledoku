#!/usr/bin/env python3
"""Text installer for Ubuntu 24.04/26.04: client, local Commander, or both."""
import argparse
import getpass
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import kienzledoku_config as client_config
from kienzledoku_document import DOCUMENT_LABELS
from kienzledoku_product_key import production_build
from installer.linux_uninstall import Uninstaller
from kienzledoku_linux_runtime import ubuntu_version
sys.path.insert(0, str(ROOT/'server-windows/linux'))
from model_cleanup import cleanup_prompt
from native_gpu import gpu_inventory, local_role, native_catalog, primary_gpu

VERSION=(ROOT/'linux/VERSION').read_text().strip()
VRAM_CALCULATOR='https://kienzledoku.de/benchmarks.html#vram'
GPU_ROLES={'asr':'Whisper', 'diar':'pyannote', 'llm':'LLM'}
GRADES=('basis','gruendlich','sehr_gruendlich')
GRADE_LABELS={'basis':'Basis','gruendlich':'Gründlich','sehr_gruendlich':'Sehr gründlich'}
DIARIZATION_MODES={'resident':'Immer im Grafikspeicher halten','with_asr':'Gemeinsam mit Whisper laden und entladen','serial':'Nur zur Sprechertrennung laden'}
DEFAULTS=dict(basis='qwen4-q4',gruendlich='gemma12-q8',sehr_gruendlich='27b-q4')
FIELDS=('anamnese','befund','ekg','sonografie','therapie','prozedere','notiz')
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
    value=getpass.getpass(label+' (unsichtbar; '+hint+('; - = entfernen' if optional and existing else '')+'): ')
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
                answer = ask('GPU-Index für '+GPU_ROLES[role], index)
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
                model = ask('Parallel vorgehaltenes Modell', saved if saved in selected else '')
                if model in selected:
                    return model
                print('Bitte ein ausgewähltes Modell eingeben.')
        print('Bitte seriell oder parallel wählen.')


def remote_address(label, previous):
    from urllib.parse import urlsplit
    value = ask(label + ' (optional; - = entfernen)', previous)
    if value in ('', '-'):
        return ''
    url = urlsplit(value)
    if (url.scheme not in ('http','https') or not url.hostname or not url.port
            or url.username or url.password or url.path not in ('','/') or url.query or url.fragment):
        raise ValueError('Ungültige Commander-Adresse.')
    return value


def ask(label,default=''):
    value=input(label+(' ['+str(default)+']' if default!='' else '')+': ').strip()
    return value or str(default)

def yes(label,default=False):
    while True:
        v=ask(label+' (j/n)','j' if default else 'n').lower()
        if v in ('j','ja','y','yes'): return True
        if v in ('n','nein','no'): return False

def private_write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(path,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f: f.write(value)
    os.chmod(path,0o600)

def prompt_edit(value):
    while True:
        print('\nCommander-Prompt:\n'+value)
        action=ask('Prompt: übernehmen / bearbeiten / standard','übernehmen').lower()
        if action in ('übernehmen','uebernehmen'): return value
        if action=='standard': value=(ROOT/'prompt_documentation.txt').read_text();continue
        if action=='bearbeiten':
            with tempfile.TemporaryDirectory(prefix='kienzledoku-prompt-') as temp:
                p=Path(temp)/'prompt.txt';private_write(p,value)
                subprocess.run(shlex.split(os.environ.get('EDITOR','nano'))+[str(p)],check=True)
                changed=p.read_text()
                if changed.strip() and len(changed)<200000: value=changed
                else: print('Der Prompt darf nicht leer oder größer als 200000 Zeichen sein.')

def server_answers():
    previous=previous_server_settings()
    catalog=native_catalog(ROOT/'server-windows')
    reference=json.loads((ROOT/'server-windows/linux/vram-reference.json').read_text())
    print('\nLokaler Server: NVIDIA Turing (GTX 16 / RTX 20) oder neuer, ab 4 GB VRAM.')
    role=ask('Serverdienste: full / asr / llm / llm_diar / diar',previous.get('ServerRole','full'))
    if role not in ('full','asr','llm','llm_diar','diar'): raise ValueError('Ungültige Serverrolle.')
    print('Commander-Adressen beispielsweise http://10.0.83.140:8185')
    remote=remote_address('Anderer Commander für LLM', previous.get('RemoteLlmUrl',''))
    remote_diar=remote_address('Anderer Commander für Sprechertrennung', previous.get('RemoteDiarUrl',''))
    location = dict(ServerRole=role, RemoteLlmUrl=remote, RemoteDiarUrl=remote_diar)
    cards, assignments = gpu_choices(location, previous)
    device = primary_gpu({'GpuUuids':assignments})
    gpu_index = cards[device]['index'] if device else 0
    print('VRAM-Rechner: '+VRAM_CALCULATOR)
    print('Referenzwerte je Modell bei angegebenem Kontext. Gemeinsam geladene Dienste und der Desktop benötigen zusätzlich Speicher.')
    selected=[];mapping={}
    if 'llm' in assignments:
        card = cards[assignments['llm']]
        for key, model in catalog.items():
            print(f"{key} — {model['label']} ({GRADE_LABELS[model['grade']]}, {model['profile']['context']} Token) · {vram_hint(reference,key,card)}")
        selected_default=','.join(k for k in previous.get('Models', []) if k in catalog)
        while True:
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
    old_fields=previous.get('EnabledFields',('anamnese','befund','therapie','prozedere'))
    fields=[f for f in FIELDS if yes('Feld '+DOCUMENT_LABELS[f]+' verwenden?',f in old_fields)]
    if not fields: raise ValueError('Mindestens ein Feld auswählen.')
    diarization_mode = previous.get('DiarizationMode') or 'serial'
    if 'diar' in assignments:
        print('pyannote Community-1 · '+vram_hint(reference,'pyannote',cards[assignments['diar']]))
        for key,label in DIARIZATION_MODES.items():
            print(key+' — '+label)
        while True:
            diarization_mode=ask('Sprechertrennung: resident / with_asr / serial',diarization_mode)
            if diarization_mode in DIARIZATION_MODES: break
            print('Bitte resident, with_asr oder serial wählen.')
    asr_model = previous.get('AsrModel', '')
    if 'asr' in assignments:
        for key, label in [('large-v3','Whisper Large v3'), ('turbo-int8','Whisper Large v3 Turbo')]:
            print(f"{key} — {label} INT8/FP32 · {vram_hint(reference,key,cards[assignments['asr']])}")
        while True:
            asr_model=ask('Whisper-Modell: large-v3 / turbo-int8',previous.get('AsrModel',''))
            if asr_model in ('large-v3','turbo-int8'): break
            print('Bitte large-v3 oder turbo-int8 wählen.')
    prompt=prompt_edit(previous.get('PromptText') or (ROOT/'prompt_documentation.txt').read_text())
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
        else: hf=getpass.getpass('Hugging-Face-Read-Token (unsichtbar): ')
    else: hf=getpass.getpass('Hugging-Face-Read-Token (Whisper/pyannote, unsichtbar): ')
    # Cached models or ungated ASR/LLM downloads do not require a token.

    memory=os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')
    budget=max((n for n in (16,24,28,32) if memory/1024**3>=n+1),default=0)
    if not budget: raise ValueError('Für diesen Server mindestens 20 GiB Arbeitsspeicher einplanen.')
    if previous.get('WslRamGiB') in (16,24,28,32) and previous['WslRamGiB']<=budget:
        budget=previous['WslRamGiB']
    default_model=previous.get('DefaultModel')
    if default_model not in mapping.values():default_model=next(iter(mapping.values()),'')
    cfg=dict(Version=VERSION,ServerRole=role,AsrModel=asr_model or 'large-v3',RemoteDiarUrl=remote_diar,Models=selected,DefaultModel=default_model,QualityModels=mapping,
        Profiles={k:dict(Mode='parallel' if k==parallel else 'serial') for k in selected},ParallelModel=parallel,AudioCache=previous.get('AudioCache','ram'),WslRamGiB=budget,
        ReanalysisUnload=reanalysis,GpuUuids=assignments,GpuIndex=gpu_index,EnabledFields=fields,PromptText=prompt,AuthEnabled=auth,AsrOnDemand=on_demand,DiarizationMode=diarization_mode,RemoteLlmUrl=remote,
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
        token=getpass.getpass('Commander-Token (optional, unsichtbar): ')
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
    options=Uninstaller.options(choice,remove_models,remove_settings)
    client=choice in ('client','both');server=choice in ('server','both')
    helper=[sys.executable,str(ROOT/'installer/linux_uninstall.py'),'--components','server']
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

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test',action='store_true');parser.add_argument('--plan',action='store_true')
    parser.add_argument('--components',choices=('client','server','both'));parser.add_argument('--skip-packages',action='store_true')
    parser.add_argument('--uninstall',action='store_true')
    args=parser.parse_args()
    if args.self_test: self_test();return
    if not args.plan:
        release=Path('/etc/os-release').read_text() if Path('/etc/os-release').exists() else ''
        ubuntu_version(release, platform.machine())
    action='deinstallieren' if args.uninstall else ('installieren' if args.components or args.plan else ask('Aktion: installieren / deinstallieren','installieren').lower())
    if action not in ('installieren','deinstallieren'): raise ValueError('Ungültige Aktion.')
    choice=args.components or ask('Komponenten: client / server / both',previous_components())
    if choice not in ('client','server','both'): raise ValueError('Ungültige Komponentenauswahl.')
    if args.plan:
        print(json.dumps(dict(version=VERSION,action=action,components=choice,server='Commander / GPU je Komponente / frei wählbare Modelle',client='Record + Connect / GTK4',changes=False),ensure_ascii=False,indent=2));return
    if os.geteuid()==0 and choice in ('client','both'):
        raise ValueError('Den Desktop-Client als angemeldeter Desktop-Benutzer ausführen; root ist nur für den Server vorgesehen.')
    server=choice in ('server','both');client=choice in ('client','both')
    if action=='deinstallieren':
        remove_models=yes('Heruntergeladene Kienzledoku-Modelle ebenfalls entfernen?',False) if server else False
        remove_settings=yes('Technische Einstellungen und Protokolle ebenfalls entfernen?',False)
        print('\nZusammenfassung: '+choice+' deinstallieren; Modelle: '+('entfernen' if remove_models else 'behalten')+
              '; Einstellungen: '+('entfernen' if remove_settings else 'behalten')+'.')
        if not yes('Auswahl jetzt deinstallieren?',False): return
        uninstall(choice,remove_models,remove_settings);return
    cfg=hf=token=remote_token=remote_diar_token=None
    if server: cfg,hf,token,remote_token,remote_diar_token=server_answers()
    if client: client_cfg,client_token=configure_client(server,token or '')
    if not yes('Auswahl jetzt installieren?',True): return
    if server:
        with tempfile.TemporaryDirectory(prefix='kienzledoku-install-') as temp:
            td=Path(temp);private_write(td/'config.json',json.dumps(cfg));private_write(td/'hf.token',hf)
            private_write(td/'commander.token',token);private_write(td/'remote.token',remote_token);private_write(td/'remote-diar.token',remote_diar_token)
            privilege=[] if os.geteuid()==0 else ['sudo']
            subprocess.run([*privilege,sys.executable,str(ROOT/'installer/linux_server.py'),'--source',str(ROOT),'--config',str(td/'config.json'),'--hf-token-file',str(td/'hf.token'),'--token-file',str(td/'commander.token'),'--remote-token-file',str(td/'remote.token'),'--remote-diar-token-file',str(td/'remote-diar.token')],check=True)
            # Generated tokens are read through sudo, never passed on the command line.
            if cfg['AuthEnabled'] and not token:
                client_token=subprocess.check_output([*privilege,sys.executable,'-c',"from pathlib import Path;print(Path('/etc/kienzledoku-server/token.env').read_text().splitlines()[0].split('=',1)[1])"],text=True).strip()
        private_write(client_config.config_dir()/'huggingface.token',hf)
    if client:
        cmd=['bash',str(ROOT/'linux/install_client.sh'),'--non-interactive']
        if args.skip_packages: cmd.append('--skip-packages')
        subprocess.run(cmd,check=True)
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
    private_write(client_config.config_dir()/'installer.json',json.dumps({'components':choice}))
    print(f'\nkienzledoku {VERSION} installiert.')
if __name__=='__main__':
    try: main()
    except ValueError as exc:
        print('Vorgang nicht abgeschlossen: '+str(exc),file=sys.stderr);sys.exit(1)
    except subprocess.CalledProcessError:
        print('Vorgang nicht abgeschlossen: Ein Installations- oder Systemdienstschritt ist fehlgeschlagen.',file=sys.stderr);sys.exit(1)
    except OSError:
        print('Vorgang nicht abgeschlossen: Dateien, Pfade und Berechtigungen prüfen.',file=sys.stderr);sys.exit(1)
    except (KeyboardInterrupt,EOFError):
        print('\nVorgang abgebrochen.',file=sys.stderr);sys.exit(130)
