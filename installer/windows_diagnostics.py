"""Local diagnostics and filtered Windows installer logs. Never include request or credential files."""
from datetime import datetime
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import uuid
import zipfile
from installer import windows_logs

STAGES={'prepare':'Vorbereitung','cleanup':'Server bereinigen','windows':'Windows und WSL','service':'Serverdienst',
        'firewall':'Firewall der Fachdienste','network':'Commander im Netzwerk',
        'workstation':'Connect und Arbeitsplatz','desktop':'Anwendungen und Startmenü'}
PHASES={'migration','features','wsl','modules','start','verify','network','download','models','server',
        'ready','error','initializing','admin_wait','admin_prompt','install','storage'}
CODES=('E_ACCESSDENIED','ConnectionRefused','ConnectionClosed','TimedOut','Timeout','ConnectFailure','NameResolutionFailure',
       'ReceiveFailure','UnauthorizedAccessException','AccessDenied','WebException',
       'PermissionDenied','SocketException','NoApplicablePorts','AddressAlreadyInUse','TimeoutException')
EVENTS=('Windows-Endpunkt lokal geprüft','Windows-Dienst und ausgewählte Server sind bereit.',
        'SERVER_STOPPED','SERVER_READY','SERVER_INSTALL_OK','Firewallregel aktiv',
        'Synthetische Audiokette','Server starten und Bereitschaft prüfen','WSL2-Voraussetzungen',
        'Fachdienste mit Connect einrichten','Weiterleitung','Modelldatei wiederverwenden')
DIALOG=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
$d=New-Object Windows.Forms.SaveFileDialog
$d.Title='KienzleDoku-Diagnose speichern'
$d.Filter='ZIP-Archiv (*.zip)|*.zip'
$d.DefaultExt='zip';$d.AddExtension=$true;$d.OverwritePrompt=$true;$d.RestoreDirectory=$true
$d.FileName='KienzleDoku-Diagnose-VERSION-'+(Get-Date -Format 'yyyy-MM-dd-HHmmss-fff')+'.zip'
try{if($d.ShowDialog() -eq 'OK'){[Console]::Write($d.FileName)}}finally{$d.Dispose()}
"""
NETWORK=r"""
$ErrorActionPreference='Stop'
$s=@{}
foreach($name in 'KienzleDoku','iphlpsvc','WslService'){
  try{$s[$name]=(Get-Service $name).Status.ToString()}catch{$s[$name]='unknown'}
}
try{$s.Listen=@(Get-NetTCPConnection -State Listen | ForEach-Object {$_.LocalPort} | Sort-Object -Unique)}catch{}
try{$s.Rule=[string](Get-NetFirewallRule -Name 'kienzledoku-server-8185' -PolicyStore ActiveStore).Enabled}catch{}
try{$s.WslRule=[string](Get-NetFirewallRule -Name 'KienzleDoku-WSL-8185' -PolicyStore ActiveStore -ErrorAction Stop).Enabled}catch{}
try{$s.WslHyperV=[string](Get-NetFirewallHyperVRule -Name 'KienzleDoku-WSL-HV-8185' -PolicyStore ActiveStore -ErrorAction Stop).Enabled}catch{}
try{$s.Proxy=[bool]([Net.WebRequest]::DefaultWebProxy -and ![Net.WebRequest]::DefaultWebProxy.IsBypassed([uri]('http://'+$env:KD_DIAG_IP+':8185/')))}catch{}
$s | ConvertTo-Json -Compress
"""

def shell(exe, script, seconds=None, ip='127.0.0.1'):
    return subprocess.run([exe,'-NoLogo','-NoProfile','-STA','-NonInteractive','-Command',script],
        capture_output=True,check=True,timeout=seconds,env=dict(os.environ,KD_DIAG_IP=ip),
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout.decode('utf-8-sig').strip()

# Positive lists only. Do not copy raw CLI/exception text or free-form rule names.
FIREWALL_STATES = frozenset("""
    Enforced Full ProfileInactive InactiveProfile OK Error Unknown Invalid
    NoApplicablePorts PartiallyEnforced NotEnforced NotApplicable
    FirewallOffInProfile FirewallOff CategoryOff DisabledObject Disabled
    LocalAddressResolutionEmpty RemoteAddressResolutionEmpty
    LocalPortResolutionEmpty RemotePortResolutionEmpty InterfaceResolutionEmpty
    ApplicationResolutionEmpty RemoteMachineEmpty RemoteUserEmpty
    LocalGlobalOpenPortsDisallowed LocalAuthorizedApplicationsDisallowed
    LocalFirewallRulesDisallowed LocalConsecRulesDisallowed NotTargetPlatform
    OptimizedOut LocalUserEmpty TransportMachinesEmpty TunnelMachinesEmpty
    TupleResolutionEmpty
""".split())
FIREWALL_RESULTS = {'active':'wirksam','missing':'fehlt','mismatch':'abweichend',
                    'restricted':'deaktiviert oder eingeschränkt','unconfirmed':'Wirkung nicht bestätigt'}


def firewall_details(status):
    checks=status.get('firewall_checks')
    if not isinstance(checks,list):checks=[]
    result=[]
    for row in checks[:16]:
        if not isinstance(row,dict):continue
        layer=row.get('layer')
        port=row.get('port')
        decision=row.get('result')
        if (layer not in ('Windows','Hyper-V') or type(port) is not int or not 1<=port<=65535
                or not isinstance(decision,str) or decision not in FIREWALL_RESULTS):
            continue
        states=row.get('states')
        if not isinstance(states,list):states=[]
        safe=[s if isinstance(s,str) and (s in FIREWALL_STATES or re.fullmatch(r'[0-9]{1,3}',s))
              else 'Unknown' for s in states[:16]]
        result.append({'Firewall':layer,'TCP-Port':port,'Ergebnis':FIREWALL_RESULTS[decision],
                       'Status':safe,'Abfrage':'Get-NetFirewallHyperVRule' if layer=='Hyper-V' else 'Get-NetFirewallRule'})
    return sorted(result,key=lambda r:(r['TCP-Port'],r['Firewall']))


def code(text):
    if text=='Status':return 'Status'
    http = re.search(r'\bHTTP(?: Error)?[ :]+([1-5]\d\d)\b', str(text), re.I)
    if http:return 'HTTP '+http[1]
    match=re.search(r'\b(?:HTTP [1-5]\d\d|'+ '|'.join(CODES)+r')\b',str(text))
    return match.group(0) if match else ''

def limited(path,n=65536):
    try:
        if path.is_symlink() or not path.is_file():return ''
        with path.open('rb') as f:
            f.seek(max(0,path.stat().st_size-n))
            return f.read(n).decode('utf-8-sig',errors='replace')
    except OSError:return ''

def events(log):
    for line in log.splitlines():
        stamp=re.match(r'^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\]',line)
        if not stamp:continue
        marker=next((x for x in EVENTS if x in line),None)
        if not marker:
            match=re.search(r'netsh.exe interface portproxy (add|delete|show) v4tov4',line)
            marker=('portproxy '+match[1]) if match else code(line)
        if marker:yield stamp[1]+' '+marker

def migration_details(root):
    """Only constrained enums and booleans. Exclude paths, file IDs, SIDs and hashes."""
    try:
        raw=json.loads(limited(root/'Logs'/'migration.json',8192))
    except (ValueError,TypeError,RecursionError):
        return {}
    if not isinstance(raw,dict):return {}
    result={}
    for key,allowed in {
        'Lock':('waiting','held','timeout','failed','pending'),
        'Copy':('pending','space','copying','recovered','copied','refreshed','reuse','registered'),
        'Check':('pending','source','mismatch','verified','comparison','journal'),
        'Registration':('unknown','absent','existing','imported'),
        'Code':('E_ACCESSDENIED','IMPORT_FAILED','MIGRATION_FAILED','DISK_IO','BUSY')
    }.items():
        if raw.get(key) in allowed:result[key]=raw[key]
    for key in ('PreviousOwner','PreviousModify','PreviousWriteDac','Owner','Modify','WriteDac',
                'Admins','System','Private','Remainder','Ready'):
        if type(raw.get(key)) is bool:result[key]=raw[key]
    value=raw.get('Version')
    if isinstance(value,str) and re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,5}){2,3}',value):
        result['WSL']=value
    return result


# The error can contain an entire embedded Python command, paths, credentials,
# HTTP bodies or document text. Extract evidence, never archive that string.
CAUSES = {
    'CLEANUP_PENDING': ('Die Bereinigung wurde unterbrochen','Bitte auf der Startseite die begonnene Bereinigung fortsetzen.'),
    'CLEANUP_CHANGED': ('Der Serverzustand hat sich seit der Vorschau geändert','Der Server wurde nach der Vorschau geändert. Erneut prüfen.'),
    'CLEANUP_OWNER': ('Dienstkonto oder ursprünglicher Benutzer stimmt nicht überein','Benutzerkonto oder Dienstkonto weicht ab. Die Bereinigung bleibt gesperrt.'),
    'CLEANUP_FOLDER': ('Verknüpfter oder ungültiger Serverordner','Keine Bereinigung bei verknüpften Ordnern.'),
    'SERVICE_INCOMPLETE': ('Der eingerichtete Dienst ist unvollständig', 'Die frühere Einrichtung ist registriert. Mindestens ein Bestandteil fehlt. Keine alte WSL-Platte wurde zurückgespielt.'),
    'TLS_REVIEW': ('Zertifikatsprüfung ist nicht mehr aktuell', 'Connect hat die Zertifikatsprüfung zurückgewiesen. FHIR und CDN erneut prüfen und die Fingerabdrücke bestätigen.'),
    'CONNECT_CONFLICT': ('Die Konfiguration wurde inzwischen geändert', 'Die Connect-Konfiguration hat sich seit der Prüfung geändert.'),
    'CONNECT_BUSY': ('Konfiguration wird gerade bearbeitet', 'Connect konnte die Konfiguration wegen einer Schreibsperre nicht ändern.'),
    'CONNECT_WRITE': ('Keine Schreibrechte im Konfigurationsordner', 'Connect hat keine Schreibrechte im Konfigurationsordner.'),
    'CONNECT_SAVE': ('Konfiguration kann nicht gespeichert werden', 'Connect konnte die Konfiguration nicht speichern.'),
    'CONNECT_RENAME': ('Speichern der Systemkonfiguration fehlgeschlagen', 'Connect konnte die Systemkonfiguration nicht ersetzen.'),
    'CONNECT_READ': ('Systemkonfiguration ist nicht lesbar', 'Connect kann die Systemkonfiguration nicht lesen.'),
    'CONNECT_TEMP': ('Temporäre Datei konnte nicht erstellt werden', 'Connect konnte die temporäre Datei nicht anlegen.'),
    'CONNECT_INPUT': ('Ungültige Suite-Einstellungen', 'Connect hat die übergebenen Einstellungen abgewiesen.'),
    'CONNECT_ROLE': ('Doppelte oder unvollständige Rolle', 'Connect meldet eine doppelte oder unvollständige Rolle.'),
    'CONNECT_CHECK': ('--check fehlgeschlagen', 'Die abschließende Connect-Prüfung ist fehlgeschlagen.'),
    'CONNECT_CONFIG': ('Ungültige kienzledoku.toml', 'Connect kann die bestehende Konfiguration nicht verarbeiten.'),
    'CONNECT_CERT': ('Abweichendes T2med-Zertifikat in WSL', 'Die Zertifikatsbindung in WSL weicht von der bestätigten Bindung ab.'),
    'CONNECT_APPLY': ('--suite-apply fehlgeschlagen', 'Connect konnte die geplanten Einstellungen nicht anwenden. Der Aufruf meldet keinen genaueren Grund.'),
    'CONNECT_PLAN': ('--suite-plan fehlgeschlagen', 'Connect konnte die Einstellungen nicht prüfen.'),
    'MIGRATION_SPACE': ('fehlt Speicherplatz auf dem Ziellaufwerk', 'Für die WSL-Übernahme fehlt freier Speicherplatz auf dem Ziellaufwerk.'),
    'MIGRATION_HASH': ('Prüfsumme der WSL-Migrationskopie', 'Die Prüfsumme der WSL-Kopie stimmt nicht überein.'),
    'NO_LOCAL_ADDRESS': ('Get-NetIPAddress fehlgeschlagen', 'Die gewählte lokale IP-Adresse konnte nicht bestätigt werden.'),
    'FIREWALL_STATUS': ('Get-NetFirewallRule (ActiveStore)', 'Windows hat den erwarteten Status der Firewallregel nicht bestätigt.'),
    'NO_FORWARDING': ('Keine Windows-Portweiterleitung aktiv', 'Commander ist lokal erreichbar. Die Windows-Portweiterleitung fehlt.'),
    'LAN_REFUSED': ('ConnectionRefused', 'Die Verbindung zum Netzwerkanschluss wurde abgelehnt.'),
    'ACCESS_DENIED': ('Zugriff verweigert', 'Windows hat den Zugriff verweigert.'),
    'REMOTE_UNREACHABLE': ('Verbindung mit dem Remoteserver kann nicht hergestellt werden', 'Die Verbindung zum Remoteserver ist fehlgeschlagen.'),
    'BRIDGE_EXIT': ('Installationshelfer unerwartet beendet', 'Der Installationshelfer wurde ohne abschließende Rückmeldung beendet.'),
}
FILES = ('Admin.ps1','WizardBridge.ps1','Migration.ps1','Engine.ps1','Service.ps1','ServerReset.ps1',
         'CommanderNetwork.ps1','ModuleFirewall.ps1','SetupProgress.ps1','Core.psm1',
         'SetupUninstall.ps1','WizardConfig.psm1','windows_core.py','suite_wsl.py','linux_system.py')
KINDS = ('RuntimeException','IOException','UnauthorizedAccessException','FileNotFoundException',
         'DirectoryNotFoundException','CommandNotFoundException','InvalidOperationException',
         'ArgumentException','ParameterBindingException','Win32Exception','WebException',
         'PermissionError','FileNotFoundError','OSError','ValueError','TypeError','KeyError','TimeoutExpired')
PARTS = {'service':'Windows-Dienst KienzleDoku','config':r'Config\service.json','disk':r'WSL\ext4.vhdx'}
ID = re.compile(r'[0-9a-f]{32}')
VERIFY_STEPS = ('Whisper','Sprechertrennung','Dokumentation','Bereitschaft','Modellübersicht')
VERIFY_REASONS = ('template','context','memory','load','http','connection','timeout',
                  'response','incomplete','document','backend','transport')
VERIFY_MODELS = {'large-v3','large-v3-turbo','Whisper','Remote','pyannote-community-1','Commander'}
for _catalog in (Path(__file__).resolve().parents[2]/'server/models.json',
                 Path(__file__).resolve().parents[1]/'server-windows/models.json'):
    if _catalog.is_file():
        VERIFY_MODELS.update(json.loads(_catalog.read_text(encoding='utf-8-sig')))
        break


def _filtered(record):
    """Revalidate even our own local records on every export."""
    data={}
    for field, pattern in {
        'Vorgang':ID, 'Version':r'[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}',
        'Zeit':r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.+Z-]{8,26}',
        'HRESULT':r'0x[0-9a-fA-F]{8}',
    }.items():
        value=record.get(field)
        if isinstance(value,str) and re.fullmatch(pattern,value):data[field]=value
    for field, allowed in (
        ('Schritt',STAGES.values()),('Phase',PHASES|set(STAGES)),('Datei',FILES),
        ('Typ',KINDS),('Connect',('--suite-plan','--suite-apply','--suite-certificates','--check')),
        ('Quelle',('Installer','Systemeinrichtung','Systemeinrichtung (Dateizeit)')),
        ('Prüfung',VERIFY_STEPS),('Ursache',VERIFY_REASONS),('Modell',VERIFY_MODELS),
        ('Fehlercode',set(CAUSES)|set(CODES)|{'INSTALLER_ERROR','Status'}),
    ):
        value=record.get(field)
        if isinstance(value,str) and value in allowed:data[field]=value
    if code(record.get('Fehlercode',''))==record.get('Fehlercode') and record.get('Fehlercode'):
        data['Fehlercode']=record['Fehlercode']
    for field in ('Zeile','Exitcode','Connect-Exitcode','Helfer-Exitcode','WizardBridge-Zeile','suite_wsl.py','linux_system.py','Durchlauf','Backend-HTTP','verify.py'):
        value=record.get(field)
        if type(value) is int and -2**31<=value<2**32:data[field]=value
    usage=record.get('VRAM')
    if isinstance(usage,list):
        data['VRAM']=[row for row in usage[:16] if isinstance(row,str) and
                      re.fullmatch(r'GPU[0-9]{1,3}=[0-9]{1,7}/[0-9]{1,7}MiB',row)]
    inventory=record.get('Bestand')
    if isinstance(inventory,dict):
        data['Bestand']={k:inventory[k] for k in (*PARTS,'temporary','running','managed','user_disk')
                         if type(inventory.get(k)) is bool}
    fault=data.get('Fehlercode','INSTALLER_ERROR')
    if fault in CAUSES:
        data['Meldung']=CAUSES[fault][1]
    if fault=='SERVICE_INCOMPLETE':
        missing=[label for k,label in PARTS.items() if data.get('Bestand',{}).get(k) is False]
        if missing:data['Fehlt']=missing
    return data


def failure_record(status,version,attempt,stamp,source='Installer'):
    meta=status.get('diagnostic')
    if not isinstance(meta,dict):meta={}
    message=str(status.get('error') or '')[:65536]
    detail=str(status.get('details') or '')[:8192]
    cause=next((k for k,(needle,_) in CAUSES.items() if needle in message),None)
    fault=cause or code(message) or 'INSTALLER_ERROR'
    stage=status.get('stage')
    phase=status.get('phase')
    if cause and cause.startswith('MIGRATION_'):phase='migration'
    elif cause=='SERVICE_INCOMPLETE':phase='windows'
    elif '--suite-' in message:phase='modules'
    elif stage in ('firewall','network') or phase not in PHASES or phase=='ready':phase=stage
    line=meta.get('line') or status.get('line')
    where=re.search(r'Systemeinrichtung, Zeile ([0-9]{1,6})\b',message)
    if not line and where:line=int(where[1])
    data={'Vorgang':attempt,'Version':meta.get('version') or version,'Zeit':meta.get('time') or stamp,
          'Quelle':source,'Datei':meta.get('file'),'Zeile':line,'Typ':meta.get('kind'),
          'HRESULT':meta.get('hresult'),'Bestand':meta.get('inventory'),'Schritt':STAGES.get(stage),
          'Phase':phase,'Fehlercode':fault,'Helfer-Exitcode':status.get('helper_exit')}
    for key,pattern,text in (
        ('Exitcode',r'(?<!Connect-)\bExitcode (-?[0-9]{1,10})\b',message),
        ('Connect-Exitcode',r'Connect-Exitcode (-?[0-9]{1,10})\b',message),
        ('WizardBridge-Zeile',r'WizardBridge\.ps1 \(Zeile ([0-9]{1,6})\)',detail),
        ('verify.py',r'/verify\.py", line ([0-9]{1,6}), in main',message),
        ('Backend-HTTP',r'Backend HTTP ([45][0-9]{2})\b',message),
        ('suite_wsl.py',r'/suite_wsl\.py", line ([0-9]{1,6})',message),
        ('linux_system.py',r'/linux_system\.py", line ([0-9]{1,6})',message)):
        match=re.findall(pattern,text)
        if match:data[key]=int(match[0] if key=='Exitcode' else match[-1])
    command=re.search(r'--(?:suite-(?:apply|plan|certificates)|check)\b',message)
    if command:data['Connect']=command[0]
    check=re.search(r'Prüfung (\w+) • Modell ([@a-zA-Z0-9._-]{1,60}) • Durchlauf (\d{1,5})',message)
    if check:
        data.update({'Prüfung':check[1],'Modell':check[2],'Durchlauf':int(check[3])})
        reason=re.search(r'Ursache=([a-z]+)',message)
        if reason:data['Ursache']=reason[1]
        data['VRAM']=re.findall(r'GPU[0-9]{1,3}=[0-9]{1,7}/[0-9]{1,7}MiB',message)
    return _filtered(data)


def _ordinary(path,folder=False):
    # Avoid following junctions, symbolic links or linked copies of unrelated files.
    st=path.lstat()
    if path.is_symlink() or getattr(st,'st_file_attributes',0)&0x400:return False
    return path.is_dir() if folder else path.is_file() and st.st_nlink==1 and st.st_size<=131072


def remember(support,version,status):
    folder=support/'Fehler'
    folder.mkdir(exist_ok=True,parents=True)
    if not _ordinary(folder,True):raise OSError('Ungültiger Diagnoseordner')
    attempt=status.get('attempt')
    if not isinstance(attempt,str) or not ID.fullmatch(attempt):attempt=uuid.uuid4().hex
    record=failure_record(status,version,attempt,datetime.now().astimezone().isoformat(timespec='seconds'))
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
        temp=Path(f.name)
        try:
            f.write(json.dumps(record,ensure_ascii=False).encode())
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:os.replace(temp,folder/(attempt+'.json'))
    finally:temp.unlink(missing_ok=True)
    return record


def history(support,public=None):
    """Prefer the wizard result. Recover older UAC errors even after loss of AppData."""
    records={}
    if public is None and os.name=='nt' and os.environ.get('ProgramData'):
        public=Path(os.environ['ProgramData'])/'KienzleDoku'
    for folder,system in ((support/'Fehler',False),(public,True)):
        try:
            if not folder or not _ordinary(folder,True):continue
            entries=list(folder.iterdir())
        except OSError:continue
        for path in entries:
            attempt=path.name if system else path.stem
            if not ID.fullmatch(attempt) or attempt in records:continue
            try:
                if system:
                    if not _ordinary(path,True):continue
                    path=path/'result.json'
                elif path.suffix!='.json':continue
                if not _ordinary(path):continue
                raw=json.loads(limited(path,131072))
                if not isinstance(raw,dict):continue
                if system:
                    if raw.get('ok') is not False or not isinstance(raw.get('error'),str):continue
                    stamp=datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec='seconds')
                    src='Systemeinrichtung' if isinstance(raw.get('diagnostic'),dict) else 'Systemeinrichtung (Dateizeit)'
                    record=failure_record(raw,None,attempt,stamp,src)
                else:
                    record=_filtered(raw)
                    if record.get('Vorgang')!=attempt or not record.get('Fehlercode'):continue
                records[attempt]=record
            except (OSError,ValueError,TypeError,OverflowError,RecursionError):continue
    return sorted(records.values(),key=lambda row:row.get('Zeit',''),reverse=True)[:64]


def archive(version, root, status, network, ports, previous=()):
    info={'Version':version,'Windows':re.sub(r'[^.0-9]','',platform.version())[:32],
          'Zeit':datetime.now().astimezone().isoformat(timespec='seconds'),
          'Schritt':STAGES.get(status.get('stage'),'Vorbereitung'),
          'Abgeschlossen':[STAGES[k] for k in status.get('completed',[]) if k in STAGES],
          'Phase':status['phase'] if status.get('phase') in PHASES else 'unbekannt',
          'Fehlercode':code(status.get('error','')),'Erfolg':status.get('done') is True}
    net={k:network[k] for k in ('KienzleDoku','iphlpsvc','WslService','Rule','WslRule','WslHyperV') if network.get(k) in
         ('Running','Stopped','StartPending','StopPending','Paused','True','False','unknown')}
    if isinstance(network.get('Listen'),list):
        net['Aktive Ports']=sorted(set(ports).intersection(x for x in network['Listen'] if type(x) is int))
    if type(network.get('Proxy')) is bool:net['Windows-Proxy für LAN']=network['Proxy']
    data={'Setup.json':info,'Netzwerk.json':net}
    checks=firewall_details(status)
    if checks:data['Firewall.json']=checks
    if status.get('stage')=='firewall' and not info['Erfolg']:
        info['Phase']='firewall'
        failure=next((x for x in checks if x['Ergebnis']!='wirksam'),None)
        if failure:
            detail=', '.join(failure['Status']) or failure['Ergebnis']
            info['Fehlercode']=f"{failure['Firewall']} TCP {failure['TCP-Port']} / {detail}"
        else:
            # Even an error before rule enumeration can identify a port.
            match=re.search(r'Firewall für TCP ([0-9]{1,5}(?:, [0-9]{1,5}){0,7})\b',str(status.get('error','')))
            if match:info['Firewall-Ports']=match[1]
            if not info['Fehlercode']:info['Fehlercode']='Firewallprüfung'

    if root:
        migration=migration_details(root)
        if migration:
            data['WSL-Migration.json']=migration
            if (status.get('stage')=='service' and not info['Erfolg'] and
                    (info['Phase']=='migration' or info['Fehlercode']=='E_ACCESSDENIED' or
                     ('WSL' in str(status.get('error','')) and migration.get('Code')))):
                info['Phase']='migration'
                if not info['Fehlercode']:info['Fehlercode']=migration.get('Code','')
        for name in ('Lokal','LAN'):
            try:
                raw=json.loads(limited(root/'Logs'/('commander-'+name+'.json')))
                if not isinstance(raw,dict):continue
                result={k:raw[k] for k in ('Listener','Http') if type(raw.get(k)) is bool}
                result['Code']=code(raw.get('Code'))
                if name=='LAN':
                    if raw.get('Mode') in ('mirrored','portproxy'):
                        result['Verbindung']=raw['Mode']
                    if raw.get('Repair') in ('none','rebuilt','failed'):
                        result['Reparatur']=raw['Repair']
                    result['Erster Fehler']=code(raw.get('FirstCode'))
                if type(raw.get('Attempts')) is int:result['Versuche']=min(1000,max(0,raw['Attempts']))
                if raw.get('Result') in ('ok','failed'):result['Ergebnis']=raw['Result']
                if re.fullmatch(r'[0-9T.:+-]{19,36}',str(raw.get('Time',''))):result['Zeit']=raw['Time']
                data['Commander-'+name+'.json']=result
            except (OSError,ValueError,TypeError):pass
        for folder in ('Config','Logs'):
            data[folder+'-Ereignisse.txt']='\n'.join(list(events(limited(root/folder/'installation.log',524288)))[-150:]) or 'Keine lesbaren Ereignisse'
    if status.get('stage')=='network' and not info['Erfolg']:
        info['Phase']='network'
        if not info['Fehlercode']:
            info['Fehlercode']='Commander-Netzwerkprüfung'
    if status.get('error') and not info['Erfolg']:
        failure=failure_record(status,version,status.get('attempt'),status.get('failure_time') or info['Zeit'])
        if info['Fehlercode'] in ('','Firewallprüfung','Commander-Netzwerkprüfung'):
            info['Fehlercode']=failure['Fehlercode']
        if failure.get('Phase') and info['Phase']!='migration':info['Phase']=failure['Phase']
        data['Fehler.json']=failure
    if status.get('history_only'):
        data['Setup.json']={'Version':version,'Windows':info['Windows'],'Zeit':info['Zeit'],
                            'Export':'Fehlerverlauf früherer Versuche'}
    if previous:
        data['Fehlerverlauf.json']=[_filtered(r) for r in previous if isinstance(r,dict)]
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        windows_logs.add_logs(z,root)
        for name,obj in data.items():
            z.writestr(name,obj if isinstance(obj,str) else json.dumps(obj,ensure_ascii=False,indent=2))
    return out.getvalue()

def save(exe,version,status,root,ip,ports,support=None):
    try:
        dest=shell(exe,DIALOG.replace('VERSION',version))
        if not dest:return {'cancelled':True}
        target=Path(dest)
        if target.suffix.lower()!='.zip' or not target.is_absolute() or target.is_symlink():
            raise ValueError('Bitte eine ZIP-Datei auswählen.')
        try:network=json.loads(shell(exe,NETWORK,20,ip))
        except (ValueError,OSError,subprocess.SubprocessError):network={}
        records=history(support) if support else []
        if root is None and (status.get('history_only') or status.get('stage')=='cleanup'):
            root=windows_logs.machine_root()
        if status.get('history_only') and not records and root is None:
            raise ValueError('Es sind keine gespeicherten Installationsfehler verfügbar.')
        payload=archive(version,root,status,network,ports,records)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                temp=Path(f.name);f.write(payload)
            os.replace(temp,target)
        finally:
            if temp:temp.unlink(missing_ok=True)
        return {'path':str(target)}
    except (OSError,subprocess.SubprocessError):
        raise ValueError('Diagnose konnte nicht gespeichert werden. Speicherort und Zugriffsrechte prüfen.') from None
