#!/usr/bin/env python3
"""Own-instance start, stop, status, verification and safe model removal."""
import argparse
import ipaddress
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from install_server import check_llama_builds,BASE,STATE,CONFIG,UNITS,local_role,selected_hardware,validate_config,check_memory,selected_units
from systemd_start import start_unit, unit_state

def wsl_listener(cfg, address, path=Path('/run/kienzledoku-wsl-lan.env')):
    # The Windows service authorizes the extra socket for this boot only.
    # An older controller starting a rolled-back installation passes no address.
    if not address:
        if path.exists():
            path.unlink()
            return True
        return False
    ip = ipaddress.IPv4Address(address)
    if (str(ip) != address or ip.is_loopback or ip.is_unspecified or ip.is_multicast or
            ip.is_reserved or cfg.get('NetworkMode') != 'lan' or
            cfg.get('NetworkAddress') != address or cfg.get('DirectCommanderAddress') != address or
            cfg.get('Commander') is not True):
        raise ValueError('Ungültige LAN-Adresse für den WSL-Commander.')
    value = f'KIENZLEDOKU_WSL_LAN={ip}\n'
    if path.exists() and path.read_text() == value:
        return False
    tmp = path.with_suffix('.tmp')
    tmp.write_text(value)
    tmp.replace(path)
    return True


def execute(action, wsl_lan=None):
    if os.geteuid()!=0 or ('WSL_DISTRO_NAME' in os.environ and not re.fullmatch(r'kienzledoku-server(?:-[0-9a-f]{32})?', os.environ.get('WSL_DISTRO_NAME', ''))):
        raise ValueError('Nur als root auf dem nativen Server oder in kienzledoku-server ausführen.')
    if action=='start':
        cfg=json.loads((STATE/'windows-config.json').read_text())
        hw=selected_hardware(cfg);validate_config(cfg,hw['vram_mib']);check_memory(cfg,hw)
        if local_role(cfg, 'llm'):
            check_llama_builds(cfg, hw)
        changed = wsl_listener(cfg, wsl_lan)
        start_unit(UNITS[0], restart=changed)
        token=(CONFIG/'token.env').read_text().splitlines()[0].split('=',1)[1]
        port=int(cfg.get('CommanderPort',8185))
        request=urllib.request.Request(f'http://127.0.0.1:{port}/v1/runtime/status',headers={'Authorization':'Bearer '+token})
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        next_probe=time.monotonic()+3
        deadline=time.monotonic()+600
        while time.monotonic()<deadline:
            try:
                with opener.open(request,timeout=5) as response: status=json.load(response)
                if (status.get('phase') in ('asr_ready','processing')
                    and (status['asr_ready'] or cfg.get('AsrOnDemand',False) or cfg.get('ServerRole','full') not in ('full','asr'))
                    and not status['transition_running'] and not status['last_error']):
                    break
            except (OSError,ValueError): pass
            if wsl_lan and time.monotonic() >= next_probe:
                state = unit_state(UNITS[0]) or {}
                if state.get('ActiveState') == 'failed' or state.get('SubState') == 'auto-restart':
                    raise RuntimeError('Commander in WSL beim Start abgebrochen. Gespiegeltes WSL-Netz, '
                                       f'gewählte IP {wsl_lan}, TCP 8185 und das Dienstprotokoll prüfen.')
                next_probe=time.monotonic()+3
            time.sleep(.5)
        else:
            raise ValueError('Server wird nicht bereit. Linux-Dienstprotokoll prüfen.')
        from managed_update import finalize
        finalize(BASE)
        print('SERVER_READY');return
    elif action=='stop':
        cfg=json.loads((STATE/'windows-config.json').read_text())
        units=selected_units(cfg)
        subprocess.run(['systemctl','stop',*units],check=True)
        for unit in units:
            if subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0:
                raise ValueError('Dienst blieb aktiv: '+unit)
        print('SERVER_STOPPED')
    elif action=='status':
        subprocess.run(['systemctl','--no-pager','--full','status',*UNITS],check=False)
    elif action=='state':
        print(json.dumps({'active':subprocess.run(['systemctl','is-active','--quiet',UNITS[0]]).returncode==0}))
    elif action=='token':
        # Called only by the local per-user Windows controller; never part of logs.
        cfg=json.loads((CONFIG/'installer.json').read_text())
        print((CONFIG/'token.env').read_text().splitlines()[0].split('=',1)[1] if cfg.get('auth_enabled',True) else '')
    elif action=='verify':
        subprocess.run([sys.executable,ROOT/'verify.py'],check=True)
        p=STATE/'installed.json';state=json.loads(p.read_text());state['verified']=True
        p.write_text(json.dumps(state,indent=2)+'\n')
    elif action=='remove-models':
        execute('stop')
        target=BASE/'models'
        if target.is_symlink(): raise ValueError('Unerwarteter Modellpfad.')
        if target.exists(): shutil.rmtree(target)
        print('Eigene Laufzeitmodelle entfernt. Downloadquellen bleiben erhalten.')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['start','stop','status','state','token','verify','remove-models'])
    parser.add_argument('--wsl-lan')
    args=parser.parse_args()
    try: execute(args.action, args.wsl_lan)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)
