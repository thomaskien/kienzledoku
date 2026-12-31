"""Run the pinned Linux module transactions in the service distribution."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import uuid


def module_requests(payload):
    install = payload['install']
    changes = payload['changes']
    if set(changes) - {'ocr','datenpflege','befundwand','sumup'} or any(
            action not in ('keep','disable','remove') or (action != 'keep' and name in install['server'])
            for name,action in changes.items()):
        raise ValueError('Ungültiger WSL-Rollenwechsel')
    if install['server']:
        yield install
    for action in ('disable','remove'):
        modules={k:{} for k,v in changes.items() if v==action}
        if modules:
            yield dict(schema=1, intent=action, server=modules)


LEGACY_SITE = Path('/etc/apache2/sites-enabled/kienzledoku-befundwand.conf')


def apply(root, payload, secrets):
    # Report even a dangling link before any WSL module transaction.
    if 'befundwand' in payload['install']['server'] and os.path.lexists(LEGACY_SITE):
        raise ValueError(f'Ältere Befundwand-Site im System-Apache von WSL gefunden. '
                         f'Vor dem Wechsel separat prüfen und das Setup wiederholen. Pfad {LEGACY_SITE}')
    for request in module_requests(payload):
        install='intent' not in request
        transaction(root,request,secrets if install else {},payload.get('pins',[]) if install else [])


def service_pins(target,settings,approved,revision):
    if not approved:
        return []
    # Linux and Windows have separate Connect files. Do not copy trust stores or
    # overwrite an unseen WSL binding. Recheck the exact leaf on the WSL side.
    query=subprocess.run([target/'kienzleconnect','--suite-certificates'],
                         input=json.dumps({'t2med':settings}).encode(),
                         capture_output=True,timeout=30,check=True)
    data=json.loads(query.stdout)
    if data['revision']!=(revision or ''):
        raise ValueError('Connect wurde in WSL geändert. Bitte neu prüfen.')
    reports={r['module']:r for r in data['reports']}
    pins=[]
    for pin in approved:
        r=reports[pin['module']]
        old=r.get('previous','')
        if (r.get('error') or r['address']!=pin['address'] or r['sha256']!=pin['sha256']
                or old not in ('',pin['previous'],pin['sha256'])):
            raise ValueError('Abweichendes T2med-Zertifikat in WSL. Bitte die Bindungen prüfen.')
        if old==pin['sha256'] and r.get('allowed'):
            continue
        if not r.get('can_pin'):
            raise ValueError('Das Zertifikat ist für die Freigabe im Dienst nicht geeignet.')
        pins.append(dict(pin,previous=old))
    return pins


def transaction(root, request, secrets, approved):
    sys.path.insert(0, str(root))
    from installer import linux_suite as suite
    from installer.linux_plan import live_listeners
    if set(request.get('server', {})) - {'ocr', 'datenpflege', 'befundwand', 'sumup'}:
        raise ValueError('Unbekannter WSL-Fachdienst')
    inv = suite.inventory()
    p = suite.plan(request, inv)
    if p['desktop'] or p['commander'] or p['intent'] not in ('install','disable','remove'):
        raise ValueError('Nur Einrichtung ausgewählter Fachdienste zulässig.')
    active = []
    for path in (Path('/proc/net/tcp'), Path('/proc/net/tcp6')):
        if path.is_file():
            active.extend(live_listeners(path.read_text()))
    suite.preflight_ports(p, inv, active)
    if p['intent']=='install':
        suite.prerequisites(p, False)
    target = suite.stage()
    revision=suite.sha(suite.CONFIG.read_bytes()) if suite.CONFIG.is_file() else None
    if approved:
        p['pins']=service_pins(target,p['t2med'],approved,revision)
    # Only the Windows review page may authorize the specific planned module set.
    # Do not implicitly approve replacing unmanaged Connect or device keys.
    program = """
import sys, json, os, subprocess
sys.path.insert(0, sys.argv[1])
from installer import linux_system as system
# The bundled system.connect drops stderr. Keep the same stdin, revision
# checks and strict response parser. Only these literal messages may escape.
def connect(args, request=None):
    p = subprocess.run([system.CONNECT, *args], capture_output=True,
        input=json.dumps(request).encode() if request is not None else b'')
    if p.returncode:
        known = (
            'Die Zertifikatsprüfung ist nicht mehr aktuell. Bitte Verbindung erneut prüfen.',
            'Die Konfiguration wurde inzwischen geändert. Bitte neu laden.',
            'Konfiguration wird gerade bearbeitet. Bitte später erneut versuchen.',
            'Keine Schreibrechte im Konfigurationsordner. Administratorrechte prüfen.',
            'Konfiguration kann nicht gespeichert werden.',
            'Speichern der Systemkonfiguration fehlgeschlagen.',
            'Ungültige kienzledoku.toml. Schema 2 und Abschnittsnamen prüfen.',
            'Systemkonfiguration ist nicht lesbar.',
            'Temporäre Datei konnte nicht erstellt werden.',
            'Ungültige Suite-Einstellungen.',
            'Doppelte oder unvollständige Rolle.',
        )
        reason = next((msg for msg in known if msg.encode() in p.stderr), '')
        raise ValueError(f'Connect in WSL • {args[0]} fehlgeschlagen (Connect-Exitcode {p.returncode}). {reason}')
    return system.strict(p.stdout) if request is not None else p.stdout.decode().strip()
system.connect = connect
system.tty_confirm = lambda question: question == 'Diesen Modulplan ausführen?'
secrets = json.loads(os.environ.pop('KD_SUMUP_INPUT'))
def get(prompt):
    key = prompt.split(' • ')[1].split(' (')[0]
    if not secrets.get(key):
        raise ValueError('SumUp-Zugang fehlt: ' + key)
    return secrets.pop(key)
system.hidden_value = get
system.main()
"""
    msg = dict(plan=p, id='kd'+uuid.uuid4().hex[:24],
               inventoryHash=suite.sha(json.dumps(suite.read_inventory(), sort_keys=True).encode()),
               configHash=revision)
    try:
        subprocess.run([suite.PY, '-I', '-B', '-c', program, str(target)], check=True,
                       env=dict(os.environ, KD_SUMUP_INPUT=json.dumps(secrets)), input=json.dumps(msg).encode())
    except subprocess.CalledProcessError as exc:
        # Keep the actual cause in the last lines of the service log. Printing
        # the Python command would hide it and include unrelated error strings.
        raise SystemExit(f'WSL-Modulschritt beendet (Exitcode {exc.returncode}).') from None


if __name__ == '__main__':
    if os.geteuid() or not re.fullmatch(r'kienzledoku-server(?:-[0-9a-f]{32})?', os.environ.get('WSL_DISTRO_NAME', '')):
        raise SystemExit('Nur im Windows-Dienst ausführen.')
    apply(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding='utf-8-sig')),
          json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig')))
