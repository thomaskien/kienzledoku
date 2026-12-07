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
    except OSError as error:
        if error.errno not in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
            raise
    return 0


def cleanup_files(catalog, selected, remove):
    if (not isinstance(remove, list) or any(not isinstance(key, str) or key not in catalog for key in remove)
            or set(selected).intersection(remove)):
        raise ValueError('Ungültige Modellauswahl zum Entfernen.')
    keep = {f['path'] for key, model in catalog.items() if key not in remove for f in model['files']}
    return {f['path']: f for key in remove for f in catalog[key]['files'] if f['path'] not in keep}


def catalog_entries(catalog):
    return {m['id']: {'files': [dict(part, path=m['id']+'/'+part['filename'])
                                for part in m.get('files', [m])]} for m in catalog}


def candidates(root, catalog, selected):
    sizes = {key: sum(file_size(root, f) for f in model['files'])
             for key, model in catalog_entries(catalog).items() if key not in selected}
    return {key: size for key, size in sizes.items() if size}


def remove_models(root, catalog, selected, remove):
    for entry in cleanup_files(catalog_entries(catalog), selected, remove).values():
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
