"""Installation and service logs only. No raw configs, request files, general logs or credentials."""
import json
import os
from pathlib import Path
import re
import stat

_rules = Path(__file__).with_name('LogRules.json')
if not _rules.is_file():
    _rules = Path(__file__).resolve().parents[1] / 'server-windows/windows/LogRules.json'
RULES = tuple(re.compile(rx) for rx in json.loads(_rules.read_text(encoding='utf-8-sig')))
MASK = '[geschützt]'


def machine_root():
    """Also available after a restart, before the next installation starts."""
    if os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\KienzleDoku\Server',
                                0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                value, kind = winreg.QueryValueEx(key, 'Root')
            if kind == winreg.REG_SZ and re.fullmatch(r'(?i)[a-z]:\\kienzledoku', value):
                return Path(value)
        except OSError:
            pass
    return None


def _check(path, folder=False):
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400:
        raise ValueError('link')
    if not (stat.S_ISDIR(st.st_mode) if folder else stat.S_ISREG(st.st_mode) and st.st_nlink == 1):
        raise ValueError('type')
    return st


def _open(root, folder, name):
    _check(root, True)
    directory = root / folder
    _check(directory, True)
    path = directory / name
    before = _check(path)
    f = path.open('rb')
    try:
        # Windows lstat and fstat may report different st_dev. Check the
        # directory entry again as well as the actual opened handle.
        after = _check(path)
        handle = os.fstat(f.fileno())
        if (not os.path.samestat(before, after) or handle.st_nlink != 1
                or (handle.st_ino and before.st_ino and handle.st_ino != before.st_ino)):
            raise ValueError('changed')
        return f
    except BaseException:
        f.close()
        raise


def _sanitize(stream):
    private = False
    for i, raw in enumerate(stream):
        body = raw.rstrip(b'\r\n')
        ending = raw[len(body):]
        line = body.decode('utf-8-sig' if i == 0 else 'utf-8', errors='replace')
        if '-----BEGIN ' in line and 'PRIVATE KEY-----' in line:
            private = True
        if private:
            if '-----END ' in line and 'PRIVATE KEY-----' in line:
                private = False
            line = MASK
        else:
            for rule in RULES:
                line = rule.sub(MASK, line)
        yield line.encode('utf-8') + ending


def clean_text(text):
    return b''.join(_sanitize(text.encode('utf-8').splitlines(keepends=True))).decode('utf-8')


def add_logs(z, root):
    status = {}
    targets = []
    if root:
        targets.extend((root, folder, name) for folder, name in (
            ('Logs', 'installation.log'), ('Logs', 'service.log'), ('Config', 'installation.log')))
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        targets.append((Path(os.environ['LOCALAPPDATA']), 'kienzledoku-server', 'installation.log'))
    for base, folder, name in targets:
        member = f'{folder}/{name}'
        try:
            with _open(base, folder, name) as log:
                with z.open(member, 'w') as dst:
                    for part in _sanitize(log):
                        dst.write(part)
            status[member] = 'vollständig, gefiltert'
        except FileNotFoundError:
            status[member] = 'nicht vorhanden'
        except (OSError, ValueError):
            status[member] = 'nicht lesbar oder unsicher'
    if status:
        z.writestr('Protokolle.json', json.dumps(status, ensure_ascii=False, indent=2))
    return status
