"""Physical NVIDIA adapters selected by the native Ubuntu installer."""
import csv
import json
import re
import subprocess
from pathlib import Path


def enabled_roles(cfg):
    roles = list({'full': ('asr', 'diar', 'llm'), 'asr': ('asr', 'diar'),
                  'llm': ('llm',), 'llm_diar': ('llm', 'diar'),
                  'diar': ('diar',)}[cfg.get('ServerRole', 'full')])
    if not cfg.get('Diarization', True) and 'diar' in roles:
        roles.remove('diar')
    if cfg.get('RemoteLlmUrl') and 'llm' not in roles:
        roles.append('llm')
    return roles


def local_role(cfg, role):
    remote = {'llm': 'RemoteLlmUrl', 'diar': 'RemoteDiarUrl'}
    return role in enabled_roles(cfg) and not cfg.get(remote.get(role))


def valid_uuid(value):
    return isinstance(value, str) and re.fullmatch(
        r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', value) is not None


def gpu_inventory():
    output = subprocess.check_output([
        'nvidia-smi', '--query-gpu=index,uuid,name,memory.total',
        '--format=csv,noheader,nounits'], text=True)
    cards = {}
    for index, uuid, name, total in csv.reader(output.splitlines(), skipinitialspace=True):
        if not valid_uuid(uuid) or int(total) <= 0 or uuid in cards:
            raise ValueError('Ungültige NVIDIA-Geräteinformationen.')
        cards[uuid] = dict(index=int(index), name=name, total=int(total))
    if not cards:
        raise ValueError('Keine NVIDIA-GPU für die lokalen Dienste gefunden.')
    return cards


def primary_gpu(cfg):
    mapping = cfg.get('GpuUuids', {})
    return next((mapping[r] for r in ('llm', 'asr', 'diar') if r in mapping), None)


def native_catalog(root):
    return {**json.loads((root/'models.json').read_text()),
            **json.loads((Path(__file__).with_name('native-models.json')).read_text())}
