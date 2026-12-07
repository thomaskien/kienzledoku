"""Register the system command for a server or a specific desktop client."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile

NAME = 'Kienzlebench-1.4-Linux'
SHA256 = '0f44d1b4aaa7a27390f4ed98b94b9b446d9b7d1d2dfd5cc3bd417addb25c7589'
PREFIX = Path('/usr/local')


def install_file(source, target, checksum=None):
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        shutil.copyfile(source, temp)
        if checksum and hashlib.sha256(temp.read_bytes()).hexdigest() != checksum:
            raise ValueError('Die KienzleBench-Prüfsumme stimmt nicht.')
        temp.chmod(0o755)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def register(action, owner, source, prefix=PREFIX):
    if not re.fullmatch(r'server|client-[0-9]+', owner):
        raise ValueError('Unbekannte KienzleBench-Komponente.')
    library = prefix/'lib'
    folder = library/'kienzledoku-bench'
    launcher = folder/'run'
    program = folder/'Kienzlebench'
    command = prefix/'bin/kienzlebench'
    owners = folder/'components'
    library.mkdir(parents=True, exist_ok=True)
    lock = os.open(library, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if folder.is_symlink() or owners.is_symlink():
            raise ValueError('Unsicherer KienzleBench-Installationspfad.')
        if folder.exists() and not owners.is_dir():
            raise ValueError('Unbekanntes KienzleBench-Installationsverzeichnis.')
        if (command.is_symlink() and os.readlink(command) != str(launcher)
                or command.exists() and not command.is_symlink()):
            raise ValueError(f'Fremder Befehl unter {command}.')
        marker = owners/owner
        if action == 'remove':
            if not marker.exists():
                return
            marker.unlink()
            if not any(owners.iterdir()):
                if command.is_symlink():
                    command.unlink()
                launcher.unlink(missing_ok=True)
                program.unlink(missing_ok=True)
                owners.rmdir()
                folder.rmdir()
            return
        binary = source/NAME
        if not binary.is_file():
            binary = source/'bundled/kienzlebench/linux'/NAME
        owners.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o755)
        owners.chmod(0o755)
        install_file(binary, program, SHA256)
        install_file(source/'linux/kienzlebench', launcher)
        command.parent.mkdir(parents=True, exist_ok=True)
        if not command.is_symlink():
            command.symlink_to(launcher)
        marker.touch()
    finally:
        os.close(lock)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('install', 'remove'))
    parser.add_argument('owner')
    args = parser.parse_args()
    register(args.action, args.owner, Path(__file__).resolve().parents[1])
