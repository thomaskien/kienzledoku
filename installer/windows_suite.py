"""Windows 2.2.3 selection and module contract. No secrets in summaries."""
import copy
import json
import ipaddress
import re
from urllib.parse import urlsplit

PORTS = dict(ocr=8443, datenpflege=8444, befundwand=8445, sumup=8446)
LABELS = dict(ocr='OCR 4.1.2', datenpflege='Datenpflege 1.1.1', befundwand='Befundwand 1.6.4', sumup='SumUp 1.5.2')


def networks(rows):
    results=[]
    for row in rows:
        try:
            ip=ipaddress.IPv4Address(row['IPAddress'])
            if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
                continue
            prefix=row.get('PrefixLength')
            if prefix is not None and int(prefix) in (0,32):
                continue
            cidr=str(ipaddress.IPv4Network((str(ip),int(prefix)),strict=False)) if prefix is not None else ''
        except (ValueError,TypeError,KeyError):
            continue
        results.append(dict(ip=str(ip),network=cidr,interface=row.get('InterfaceAlias','')))
    return sorted(results,key=lambda row:not ipaddress.IPv4Address(row['ip']).is_private)


def check_ports(data,hw,old,settings):
    if data['mode']=='client':
        return
    planned={service_port(k,v):k for k,v in settings.items()}
    if data['commander']:
        planned[8185]='Commander'
    if 'befundwand' in settings:
        port=settings['befundwand'].get('listenPort',18765)
        if type(port) is not int or not 1<=port<=65535 or port in set(PORTS.values())|set(planned)|{8185}:
            raise ValueError('Befundwand benötigt einen eigenen freien internen Port.')
        planned[port]='befundwand'
    for row in hw['info'].get('listeners') or []:
        port=row['LocalPort']
        if port not in planned:
            continue
        role=planned[port]
        # WSL also checks live listeners against its own service inventory.
        if role=='Commander' and old and old.get('Commander',True):
            continue
        previous=(old.get('Services') or {}).get(role)
        if previous is not None and (port==service_port(role,previous) or
                (role=='befundwand' and port==previous.get('listenPort',18765))):
            continue
        if row['LocalAddress'] in ('::','0.0.0.0','127.0.0.1','::1',data['listen_host']):
            raise ValueError(f'Port {port} für {LABELS.get(role,role)} ist bereits belegt. Bitte den laufenden Dienst prüfen.')


def check_options(obj):
    if isinstance(obj,dict):
        for name,value in obj.items():
            if name=='secretRefs':
                if (not isinstance(value,dict) or not set(value)<= {'sumup.api_key','sumup.affiliate_key'}
                    or any(not isinstance(v,str) or not re.fullmatch('[a-zA-Z0-9._-]{1,80}',v) for v in value.values())):
                    raise ValueError('Ungültige SumUp-Zugangsreferenz.')
            elif re.search(r'password|token|api_key|affiliate_key|secret|patient|deeplink|pin|credential',name,re.I):
                raise ValueError('Zugänge und Zertifikatsfreigaben bitte nur in den vorgesehenen Feldern eingeben.')
            else:
                check_options(value)
    elif isinstance(obj,list):
        for item in obj:
            check_options(item)


def installed_roles(old, previous):
    ws = list(previous.get('workstations') or [])
    ws += [k for k in ('record','sms','diktat') if previous.get(k)]
    return dict(workstations=list(dict.fromkeys(ws + list(previous.get('disabled') or []))),
                services=list(old.get('Services') or {}))


def additional(old, hw):
    previous = hw['info'].get('workstation') or {}
    server = old.get('Services', {})
    urls = dict(previous.get('urls') or {})
    for key, value in server.items():
        urls[key] = value.get('publicUrl', '')
    folder = old.get('Base') or r'C:\kienzledoku'
    installed=installed_roles(old,previous)
    saved=options(previous.get('settings') or '{}')
    for key,value in server.items():
        # Keep each service's durable settings, never request old credentials again.
        if key in PORTS and isinstance(value,dict):
            base={k:v for k,v in value.items() if k not in ('secretRefs','publicUrl','bindAddress')}
            if base:
                saved.setdefault('server',{})[key]=base
    for group,keys in [('server',('workstations',)),('workstation',('workstation','devices','default_device','default_tablet'))]:
        for key in keys:
            saved.get(group,{}).get('datenpflege',{}).pop(key,None)
    return dict(tls_review=None,role_actions={g:{k:'keep' for k in keys} for g,keys in installed.items()},
                commander=old.get('Commander', True), record=previous.get('record', True),
                diktat=previous.get('diktat', False), sms=previous.get('sms', False),
                workstations=previous.get('workstations', []), services=[k for k in server if k not in (old.get('DisabledServices') or [])],
                module_urls={k: urls.get(k, '') for k in PORTS},
                module_settings=json.dumps(saved,ensure_ascii=False,indent=2), module_keys='',
                cdn_port=previous.get('cdn_port', 16570), ca_file=previous.get('ca_file', ''),
                keep_downloads=old.get('KeepDownloads', True), install_directory=folder,
                cache_directory=folder + r'\Modelle', autostart=True)


def administration_ips(value):
    try:
        # Only an explicit empty string removes a previous restriction.
        if value == '':
            return ''
        if not isinstance(value, str):
            raise ValueError
        nets=[ipaddress.IPv4Network(x.strip(),strict=False) for x in value.split(',')]
        if not all(any(n.subnet_of(ipaddress.IPv4Network(group)) for group in
                       ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','100.64.0.0/10','127.0.0.0/8')) for n in nets):
            raise ValueError
        return ','.join(dict.fromkeys(map(str,nets)))
    except (ValueError,AttributeError):
        raise ValueError('Für die iPad-Verwaltung private IPv4-Adressen oder Praxisnetze eintragen.') from None


def service_port(name, entry):
    if name=='datenpflege':
        return urlsplit(entry.get('publicUrl','')).port or PORTS[name]
    return PORTS[name]


def options(text):
    try:
        value = json.loads(text or '{}')
    except (TypeError, ValueError):
        raise ValueError('Moduleinstellungen bitte als gültiges JSON eingeben.') from None
    if not isinstance(value, dict):
        raise ValueError('Moduleinstellungen müssen ein JSON-Objekt sein.')
    return value


def prepare(cfg, hw):
    data = copy.deepcopy(cfg)
    local = data['mode'] != 'client'
    ws = data['mode'] != 'server'
    for key in ('commander', 'record', 'sms', 'diktat', 'keep_downloads'):
        if type(data[key]) is not bool:
            raise ValueError('Ungültige Komponentenauswahl.')
    if not isinstance(data['module_urls'], dict) or set(data['module_urls']) != set(PORTS):
        raise ValueError('Ungültige Moduladresse.')
    for group in ('workstations', 'services'):
        ids = data[group]
        if not isinstance(ids, list) or not all(isinstance(k, str) and k in PORTS for k in ids) or len(set(ids)) != len(ids):
            raise ValueError('Ungültige Modulauswahl.')
    old = hw['info'].get('previous') or {}
    previous = hw['info'].get('workstation') or {}
    installed = installed_roles(old,previous)
    actions = data['role_actions']
    if not isinstance(actions,dict) or set(actions)!=set(installed):
        raise ValueError('Unvollständige Rollenübersicht.')
    if data['diktat']:
        data['record'] = True
    for group, keys in installed.items():
        choices = actions[group]
        if not isinstance(choices,dict) or set(choices)!=set(keys):
            raise ValueError('Die installierten Rollen haben sich geändert.')
        for name, action in choices.items():
            if name not in PORTS and not (group=='workstations' and name in ('record','sms','diktat')):
                raise ValueError('Unbekannte installierte Rolle.')
            selected = name in data[group] if name in PORTS else data[name]
            if action not in ('keep','disable','remove') or (name=='diktat' and action=='disable'):
                raise ValueError('Ungültige Rollenaktion.')
            if action!='keep' and (selected or not (local if group=='services' else ws)):
                raise ValueError('Bitte zuerst die betreffende Rolle abwählen.')
    if actions['workstations'].get('record') in ('remove','disable') and previous.get('diktat') and actions['workstations'].get('diktat')!='remove':
        raise ValueError('Diktat benötigt Record. Bitte zuerst Diktat entfernen oder beide entfernen.')
    if not ws:
        data.update(workstations=[], sms=False, diktat=False, record=False)
    if not local:
        data.update(services=[], commander=False)
    elif not data['commander'] and not data['services'] and not any(a!='keep' for a in actions['services'].values()):
        raise ValueError('Bitte mindestens einen Serverdienst wählen.')
    if local and not re.fullmatch(r'[A-Za-z]:\\kienzledoku', data['install_directory'], re.I):
        raise ValueError(r'Lokales Laufwerk mit Zielordner wählen, z. B. C:\kienzledoku.')
    if local:
        data['cache_directory']=data['install_directory']+r'\Modelle'
    if data['diktat']:
        data['record'] = True
    data.pop('device_key',None)
    data.pop('key_payload',None)
    if type(data['cdn_port']) is not int or not 1 <= data['cdn_port'] <= 65535:
        raise ValueError('Ungültiger CDN-Port.')
    advanced = options(data.pop('module_settings'))
    keys = options(data.pop('module_keys'))
    if set(advanced) - {'server','workstation'} or not all(isinstance(v,dict) and set(v)<=set(PORTS) and all(isinstance(t,dict) for t in v.values()) for v in advanced.values()):
        raise ValueError('Moduloptionen bitte nach server und workstation gliedern.')
    dp=advanced.get('workstation',{}).get('datenpflege',{})
    for k in ('workstation','devices','default_device','default_tablet'):
        dp.pop(k,None)
    if set(dp)-{'ca_file'} or not isinstance(dp.get('ca_file',''),str):
        raise ValueError('Datenpflege benötigt am Arbeitsplatz nur HTTPS-Adresse und gegebenenfalls eine CA-Datei.')
    advanced.get('server',{}).get('datenpflege',{}).pop('workstations',None)
    check_options(advanced)
    if set(keys)-{'sumup.api_key','sumup.affiliate_key'} or any(not isinstance(s,str) or not s.strip() or len(s)>4096 for s in keys.values()):
        raise ValueError('SumUp-Zugänge als JSON-Objekt mit Textwerten eingeben.')
    data['module_options']=advanced
    data['module_secrets']=keys
    settings = {}
    if data['services']:
        if hw['info']['hardware'].get('Build', 0) < 22621:
            raise ValueError('Die Fachdienste benötigen Windows 11 ab 22H2 mit gespiegeltem WSL-Netzwerk.')
        if data['listen_host'] not in hw['lan_addresses']:
            raise ValueError('Für Fachdienste die lokale Praxis-IP auswählen.')
    old = hw['info'].get('previous') or {}
    if local and old and old.get('Commander', True) and not data['commander']:
        raise ValueError('Bei einer Aktualisierung des Dienstes den installierten Commander mit auswählen.')
    for name in set(data['services'] + data['workstations']):
        url = data['module_urls'][name].strip().rstrip('/')
        from installer.windows_profiles import checked_url
        try:
            url=checked_url(url)
        except ValueError:
            raise ValueError(f'{LABELS[name]} benötigt eine gültige HTTPS-Adresse ohne Pfad.') from None
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None or parsed.path or parsed.query or parsed.fragment or any(c.isspace() for c in url):
            raise ValueError(f'{LABELS[name]} benötigt eine HTTPS-Serveradresse ohne Pfad.')
        if parsed.port is None:
            url += ':' + str(PORTS[name])
        data['module_urls'][name] = url
        if name in data['services']:
            if name=='datenpflege':
                dp_port=urlsplit(url).port
                if dp_port in (8185,8443,8445,8446,18765):
                    raise ValueError('Datenpflege benötigt einen eigenen freien HTTPS-Port.')
            elif urlsplit(url).port != PORTS[name]:
                raise ValueError(f'{LABELS[name]} benötigt lokal Port {PORTS[name]}.')
            entry = dict(advanced.get('server',{}).get(name,{}), publicUrl=url)
            if name == 'datenpflege':
                if set(entry)-{'publicUrl','listenAddress','allowedNetworks'}:
                    raise ValueError('Datenpflege-Einstellungen prüfen. Geräte werden in Connect eingerichtet.')
                entry['listenAddress']=data['listen_host']
                existing=(old.get('Services') or {}).get(name,{})
                entry['allowedNetworks']=administration_ips(entry.get('allowedNetworks',existing.get('allowedNetworks','')))
                advanced.setdefault('server',{}).setdefault(name,{})['allowedNetworks']=entry['allowedNetworks']
            if name == 'befundwand':
                entry.update(bindAddress=data['listen_host'])
                if not entry.get('allowedNetworks') and name not in old.get('Services', {}):
                    raise ValueError('Für die Befundwand das erlaubte Praxisnetz in allowedNetworks eintragen.')
                if entry.get('allowedNetworks'):
                    try:
                        allowed=[ipaddress.IPv4Network(net.strip()) for net in entry['allowedNetworks'].split(',')]
                        if not all(any(net.subnet_of(ipaddress.IPv4Network(group)) for group in
                            ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','100.64.0.0/10','127.0.0.0/8')) for net in allowed):
                            raise ValueError
                        entry['allowedNetworks']=','.join(map(str,allowed))
                    except (ValueError,AttributeError):
                        raise ValueError('Befundwand benötigt ein privates Praxisnetz mit Präfix, z. B. 192.168.1.0/24.') from None
            if name == 'sumup' and entry.get('sumup'):
                account=entry['sumup']
                if not isinstance(account,dict) or account.get('mode') not in ('live','mock'):
                    raise ValueError('SumUp-Betriebsart prüfen.')
                if account['mode']=='live':
                    for field,label in [('merchant_code','Händlercode'),('reader_id','Terminal-ID'),('app_id','App-ID')]:
                        if not isinstance(account.get(field),str) or not re.fullmatch(r'\S+',account[field]):
                            raise ValueError('SumUp benötigt '+label+' ohne Leerzeichen.')
                    if 'sumup' not in old.get('Services',{}) and set(entry.get('secretRefs',{}))!={'sumup.api_key','sumup.affiliate_key'}:
                        raise ValueError('Für den SumUp-Livebetrieb beide Schlüssel eingeben.')
            if name == 'sumup' and not set(entry.get('secretRefs',{})) <= set(keys):
                raise ValueError('Die in secretRefs angegebenen SumUp-Zugänge fehlen.')
            settings[name] = entry
    check_ports(data,hw,old,settings)
    data['modules'] = dict(schema=1, server=settings, t2med=dict(target=data['t2med_url'], cdn_port=data['cdn_port']))
    active = (set(old.get('Services') or {}) - set(old.get('DisabledServices') or [])) | set(settings)
    active -= {k for k, action in actions['services'].items() if action!='keep'}
    current={**(old.get('Services') or {}),**settings}
    data['ports']=[service_port(k,current[k]) for k in sorted(active)]
    if len(set(data['ports']))!=len(data['ports']) or 8185 in data['ports']:
        raise ValueError('Die gewählten Dienste benötigen unterschiedliche Ports.')
    if not settings and active and old.get('ModuleAddress'):
        data['listen_host']=old['ModuleAddress']
    hidden = set(previous.get('disabled') or [])
    ws_settings = data['module_options'].get('workstation', {})
    for name in installed['workstations']:
        action = actions['workstations'][name]
        enabled = name in data['workstations'] if name in PORTS else data[name]
        if action=='disable':
            hidden.add(name)
        elif action=='remove' or enabled:
            hidden.discard(name)
        if action=='remove':
            ws_settings.pop(name,None)
            if name in PORTS:
                data['module_urls'][name]=''
        elif action=='keep' and not enabled and name not in hidden and ws:
            if name in PORTS: data.setdefault('kept_workstations',[]).append(name)
            else: data['keep_'+name]=True
    data['disabled_workstations']=sorted(hidden)
    data['bench']=bool(data['record'] or data['commander'])
    return data


def summary(cfg, hw):
    data = prepare(cfg,hw)
    lines = []
    if data['mode'] != 'server':
        lines.append('Arbeitsplatz mit Connect 2.2.0 und T2med ' + data['t2med_url'])
        if data['diktat']: lines.append('Diktat 1.1 mit Record')
        if data['sms']: lines.append('SMS 2.1.2 mit Python und PHP für Direktversand')
    for key in data['workstations']:
        lines.append('Arbeitsplatz • ' + LABELS[key] + ' • ' + data['module_urls'][key])
    if data['mode'] != 'client':
        lines.append('Automatischer Windows-Dienst • '+data['install_directory']+' • eigenes Konto KDService')
        if hw['info'].get('previous') and not hw['info']['previous'].get('Base'):
            lines.append('Migration mit gesicherter WSL-Kopie. Altinstallation bleibt für die Rückkehr erhalten.')
        if data['commander']:
            lines.append('Modelle zusätzlich unter '+data['cache_directory']+' behalten' if data['keep_downloads'] else 'Neue Downloads nach SHA-256-Prüfung nur in WSL behalten.')
    for key in data['services']:
        lines.append('Dienst • ' + LABELS[key] + ' • ' + data['module_urls'][key])
        if key == 'sumup':
            mode=data['modules']['server'][key].get('sumup',{}).get('mode')
            lines.append('SumUp • '+{'mock':'Simulation ohne Zahlung und T2med-Eintrag','live':'Livebetrieb mit Terminal'}.get(mode,'Bisherige Einstellungen'))
        if key=='befundwand':
            lines.append('Praxisnetz • '+data['modules']['server'][key].get('allowedNetworks','Bestand'))
        if key=='datenpflege':
            allowed=data['modules']['server'][key]['allowedNetworks']
            lines.append('iPads ohne PIN hinzufügen und löschen • nur von '+allowed if allowed else
                         'Keine IP-Beschränkung • Alle Rechner mit Zugriff auf den Datenpflege-Dienst können ohne PIN praxisweit iPads hinzufügen oder löschen.')
        if key == 'ocr':
            mode = data['modules']['server'][key].get('writeEnabled')
            lines.append('OCR • '+('nur Lesen' if mode is False else 'Schreiben mit Einzelbestätigung' if mode else 'Neu mit Einzelbestätigung, bei Updates bisherige Betriebsart'))
    for group,label in [('services','Dienst'),('workstations','Arbeitsplatz')]:
        for key,action in data['role_actions'][group].items():
            if action!='keep':
                verb='Connect-Freigabe deaktivieren, Einstellungen behalten' if action=='disable' else 'Rolle entfernen'
                lines.append(f'{label} • {LABELS.get(key,key)} • {verb}')
    if data['bench']: lines.append('KienzleBench 1.4 im Startmenü')
    return lines
