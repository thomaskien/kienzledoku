"""Verify the WSL side of each managed download before allowing Windows cleanup."""
import hashlib
import os
import re
from pathlib import Path
import shutil
import sys
import tempfile


def transfer(root, relative, source, expected):
    target = root / relative
    if not relative or Path(relative).is_absolute() or '..' in Path(relative).parts or not target.resolve().is_relative_to(root.resolve()):
        raise ValueError('Ungültiger Modellpfad')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
        stage = Path(out.name)
    try:
        shutil.copyfile(source, stage)
        with stage.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                raise ValueError('SHA-256 der WSL-Kopie stimmt nicht. Die Windows-Datei bleibt erhalten.')
        stage.chmod(0o644)
        stage.replace(target)
    finally:
        stage.unlink(missing_ok=True)
    return expected


if __name__ == '__main__':
    if not re.fullmatch(r'kienzledoku-server(?:-[0-9a-f]{32})?', os.environ.get('WSL_DISTRO_NAME', '')) or not Path('/etc/kienzledoku-server/windows-installer-owned').is_file():
        raise SystemExit('Falsche WSL-Instanz')
    print(transfer(Path('/opt/kienzledoku-server/models'), *sys.argv[1:]))
