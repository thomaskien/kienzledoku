"""Remove only explicitly selected, verified LLM files from the native model store."""
from contextlib import contextmanager
import errno
import hashlib
import os
from pathlib import Path
import stat


@contextmanager
def model_parent(root, relative):
    parts = Path(relative).parts
    if len(parts) < 2 or Path(relative).is_absolute() or '..' in parts or parts[0] in ('pyannote', 'huggingface', 'whisper', 'whisper-turbo'):
        raise ValueError('Ungültiger LLM-Pfad im Modellkatalog.')
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    fd = os.open(root, flags)
    try:
        for folder in parts[:-1]:
            child = os.open(folder, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd, parts[-1]
    finally:
        os.close(fd)


def file_size(root, entry):
    try:
        with model_parent(root, entry['path']) as (folder, name):
            info = os.stat(name, dir_fd=folder, follow_symlinks=False)
            if stat.S_ISREG(info.st_mode) and info.st_size == entry['bytes']:
                return info.st_size
    except (FileNotFoundError, NotADirectoryError):
        pass
    return 0


def cleanup_files(catalog, selected, remove):
    if (not isinstance(remove, list) or any(not isinstance(key, str) or key not in catalog for key in remove)
            or set(selected).intersection(remove)):
        raise ValueError('Ungültige Modellauswahl zum Entfernen.')
    keep = {f['path'] for key, model in catalog.items() if key not in remove for f in model['files']}
    return {f['path']: f for key in remove for f in catalog[key]['files'] if f['path'] not in keep}


def cleanup_prompt(root, catalog, selected, yes):
    candidates = {}
    for key, model in catalog.items():
        if key in selected:
            continue
        size = sum(file_size(root, f) for f in model['files'])
        if size:
            candidates[key] = size
    if not candidates or not yes('Nicht mehr ausgewählte Modelle von der Festplatte entfernen …?', False):
        return []
    chosen = [key for key, size in candidates.items()
              if yes(f"{catalog[key]['label']} ({size / 1024**3:.2f} GiB) entfernen?", False)]
    files = cleanup_files(catalog, selected, chosen)
    total = sum(file_size(root, f) for f in files.values())
    if total and yes(f'{total / 1024**3:.2f} GiB nach erfolgreicher Konfiguration endgültig freigeben?', False):
        return chosen
    return []


def remove_models(root, catalog, selected, remove):
    for entry in cleanup_files(catalog, selected, remove).values():
        try:
            with model_parent(root, entry['path']) as (folder, name):
                fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=folder)
                with os.fdopen(fd, 'rb') as stream:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_size != entry['bytes']:
                        continue
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != entry['sha256']:
                        print('Geänderte Modelldatei bleibt erhalten: ' + entry['path'])
                        continue
                    current = os.stat(name, dir_fd=folder, follow_symlinks=False)
                    if os.path.samestat(info, current) and current.st_ctime_ns == info.st_ctime_ns:
                        os.unlink(name, dir_fd=folder)
                        print('Modelldatei entfernt: ' + entry['path'])
        except OSError as error:
            if error.errno not in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
                raise


def windows_store(action, ids):
    import fcntl
    import json

    if not Path('/etc/kienzledoku-server/windows-installer-owned').is_file():
        raise ValueError('Die WSL-Umgebung gehört nicht zu diesem Installer.')
    root = Path('/opt/kienzledoku-server/models')
    if action == 'inventory' and not ids:
        catalog = json.loads(Path('models.json').read_text(encoding='utf-8-sig'))
        sizes = {key: sum(file_size(root, f) for f in model['files']) for key, model in catalog.items()}
        print(json.dumps({key: size for key, size in sizes.items() if size}))
    elif action == 'remove' and ids:
        state = Path('/var/lib/kienzledoku-server')
        catalog = json.loads(Path(__file__).with_name('models.json').read_text())
        with (state/'install.lock').open('r') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            selected = json.loads((state/'windows-config.json').read_text())['Models']
            remove_models(root, catalog, selected, ids)
    else:
        raise ValueError('Ungültiger Auftrag für den WSL-Modellspeicher.')


if __name__ == '__main__':
    import sys
    windows_store(sys.argv[1], sys.argv[2:])
