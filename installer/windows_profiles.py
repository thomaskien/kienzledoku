"""Portable, allow-listed preferences. Rebuild machine settings on the destination."""
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit
from installer.windows_suite import PORTS

from installer.options import SERVER_ROLES, asr_lead_label
from kienzledoku_document import validate_fields

# Keep the pending file names so 2.1 installations can resume in 2.2.
LEGACY_FORMAT = 'kienzledoku-windows-2.1'
FORMAT = 'kienzledoku-windows-2.2'
FLAGS = ('commander','record','diktat','sms','keep_downloads')
FIELDS = (*FLAGS,'mode','services','workstations','module_urls','t2med_url','cdn_port')
PENDING = 'auswahl-2.1.json'


def checked_url(text, fhir=False):
    if not text and not fhir and isinstance(text,str):
        return ''
    if (not isinstance(text,str) or not text.isascii() or len(text)>512 or
            any(ord(c)<33 or ord(c)==127 or c in '\\%?#@' for c in text)):
        raise ValueError
    parsed=urlsplit(text)
    host=parsed.hostname
    if (not host or parsed.scheme!='https' or parsed.netloc.endswith(':') or parsed.port==0
            or parsed.path not in (('/aps/fhir/api/r4','/aps/fhir/api/r4/') if fhir else ('','/'))):
        raise ValueError
    if '[' in parsed.netloc and not re.fullmatch(r'\[[0-9A-Fa-f:.]+\](?::[0-9]+)?',parsed.netloc):
        raise ValueError
    if ':' in host or re.fullmatch(r'[\d.]+',host):
        if ipaddress.ip_address(host).is_unspecified:
            raise ValueError
    elif len(host)>253 or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part)
                                for part in host.rstrip('.').split('.')):
        raise ValueError
    return text.rstrip('/')


def import_profile(profile):
    try:
        if (not isinstance(profile,dict) or set(profile)!={'format','selection'} or profile['format'] not in (FORMAT, LEGACY_FORMAT)):
            raise ValueError
        data=profile['selection']
        if (not isinstance(data,dict) or not set(FIELDS)<=set(data) or
                data['mode'] not in ('server','client','combined') or
                not all(type(data[k]) is bool for k in FLAGS) or
                type(data['cdn_port']) is not int or not 1<=data['cdn_port']<=65535 or
                not isinstance(data['module_urls'],dict) or set(data['module_urls'])!=set(PORTS)):
            raise ValueError
        result={k:data[k] for k in (*FLAGS,'mode','cdn_port')}
        if profile['format']==FORMAT and data['commander'] and data['mode'] in ('combined','server'):
            role=data['server_role']
            components=SERVER_ROLES[role]
            result['server_role']=role
            if 'asr' in components:
                asr_lead_label(data['asr_lead_ms'])
                result['asr_lead_ms']=data['asr_lead_ms']
            if 'llm' in components and 'fields' in data:
                if not isinstance(data['fields'],list):
                    raise ValueError
                result['fields']=list(validate_fields(data['fields']))
        if set(data)!=set(FIELDS).union(result):
            raise ValueError
        for role in ('services','workstations'):
            items=data[role]
            if not isinstance(items,list) or len(set(items))!=len(items) or not set(items)<=set(PORTS):
                raise ValueError
            result[role]=list(items)
        result['module_urls']={k:checked_url(data['module_urls'][k]) for k in PORTS}
        result['t2med_url']=checked_url(data['t2med_url'],True)
        return result
    except (ValueError,TypeError,KeyError):
        raise ValueError('Profil oder Serveradresse ungültig. Bitte ein Windows-Profil der Reihe 2.1 oder 2.2 verwenden.') from None


def export_profile(cfg):
    raw={'format':FORMAT,'selection':{k:cfg.get(k) for k in FIELDS}}
    if cfg.get('commander') and cfg.get('mode') in ('combined','server'):
        role=cfg.get('server_role','full')
        raw['selection']['server_role']=role
        components=SERVER_ROLES.get(role,())
        if 'asr' in components:
            raw['selection']['asr_lead_ms']=cfg.get('asr_lead_ms',4000)
        if 'llm' in components and not cfg.get('remote_llm_url') and 'fields' in cfg:
            raw['selection']['fields']=cfg['fields']
    return {'format':FORMAT,'selection':import_profile(raw)}


def checkpoint(folder,cfg):
    profile=export_profile(cfg)
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as out:
        path=Path(out.name)
        out.write(json.dumps(profile).encode())
    try:
        os.replace(path,folder/PENDING)
    finally:
        path.unlink(missing_ok=True)


def previous(folder):
    if not folder:
        return None
    path=folder/PENDING
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size<=16384:
            return import_profile(json.loads(path.read_bytes()))
    except (ValueError,OSError,RecursionError):
        pass
    return None


CURSOR='fortschritt-2.1.json'

def note(folder,stage,done):
    from installer.windows_diagnostics import STAGES
    data={'stage':stage,'completed':[v for v in done if v in STAGES]}
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as out:
        path=Path(out.name)
        out.write(json.dumps(data).encode())
    try:os.replace(path,folder/CURSOR)
    finally:path.unlink(missing_ok=True)


def progress(folder):
    from installer.windows_diagnostics import STAGES
    if not previous(folder):return None
    try:
        p=folder/CURSOR
        if not p.is_symlink() and p.stat().st_size<2048:
            value=json.loads(p.read_bytes())
            if value['stage'] in STAGES and isinstance(value['completed'],list):
                return dict(step=STAGES[value['stage']],completed=[STAGES[k] for k in value['completed'] if k in STAGES])
    except (OSError,ValueError,TypeError,KeyError):pass
    return dict(step='Bestand einer früheren Installation prüfen',completed=[])
