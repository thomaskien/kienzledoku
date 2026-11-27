"""Describe a loaded Whisper architecture or an installer-verified CT2 weight file."""
from pathlib import Path
import json


def whisper_architecture(model):
    dims = getattr(model, 'dims', None)
    if dims is None:
        return None
    shape = tuple(getattr(dims, key, None) for key in ('n_mels','n_audio_layer','n_text_layer','n_text_state'))
    return {(128,32,32,1280):'large-v3',(128,32,4,1280):'large-v3-turbo'}.get(shape)


def weight_fingerprint(path):
    s = path.stat()
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]


def verified_whisper(directory):
    weights = Path(directory) / 'model.bin'
    try:
        proof = json.loads((weights.parent / '.kienzledoku-verified.json').read_text())
        if proof['fingerprint'] == weight_fingerprint(weights):
            return {'69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1':'large-v3',
                    'e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da':'large-v3-turbo'}.get(proof['sha256'])
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return None


def package_version(name):
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version(name)
    except PackageNotFoundError:
        return None
