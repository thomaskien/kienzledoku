"""Copy only the pinned portable KienzleBench executable for the requested platform."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile


def include(platform, directory):
    source = Path(__file__).resolve().parents[1] / 'bundled/kienzlebench'
    if platform in ('linux', 'windows', 'darwin'):
        source = source / platform
    manifest = json.loads((source / 'build-manifest.json').read_text())
    binary, = (item for item in manifest['files'] if item['os'] == platform)
    name = binary['file']
    if Path(name).name != name:
        raise ValueError('Ungültiger KienzleBench-Dateiname')
    directory = Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory,delete=False) as out:
        stage = Path(out.name)
    try:
        shutil.copyfile(source / name, stage)
        if hashlib.sha256(stage.read_bytes()).hexdigest() != binary['sha256']:
            raise ValueError('KienzleBench-Prüfsumme weicht ab: '+name)
        stage.chmod(0o755)
        stage.replace(directory / name)
    finally:
        stage.unlink(missing_ok=True)
    return directory / name
