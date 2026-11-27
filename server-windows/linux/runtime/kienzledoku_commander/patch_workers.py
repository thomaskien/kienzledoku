"""SHA-256-gesicherte, reversible Hooks für die geprüften Linux-Worker."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

HASHES = {
    "whisper": "bd80dddcffb1e24782508adeac17f1b91b3ef4b819a59035769985ae968f4412",
    "diar": "ff27f312c591b75e049f84fb658b384d3fb66ca6e7d5bd1fe1f7c1be5646a8bc",
}


PATCH_REVISION = "audit-20261116"
VAD_REVISION = "kienzlefon-vad-1"
VAD_BASE = "7f216db4a9e460c052a49ea58c8ce2a5a587693af6f7242d39a59eeef8870651"
VAD_HOOKED = "877c718f9fc7ceb0a25de8b30c009531fa0feae66edc818c6aeb44004d072787"
STOCK_HOOKED = "5d19d322ddf5ff3521b438f91a162681a77d5ef7c644e4172284a7d31c5de65d"
LEGACY_DIAR_HASH = "6385124b78bb24040f4238e4e4260079ee85e176c82b0422bb7ae245edcceed7"

LEGACY_DIAR_HASHES = {LEGACY_DIAR_HASH, "6385124b78bb24040f4238e4e4260079ee85e176c82b0422bb7ae245edcceed7"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def transform(role, raw):
    text = raw.decode("utf-8")
    if role == "diar" and "NamedTemporaryFile" in text:
        old, new, cleanup = "        tmp_name = None\n        try:\n            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:\n                tmp.write(body)\n                tmp_name = tmp.name\n\n            # Audio einmal in den Speicher laden. Pyannote empfiehlt diese\n            # Form für schnellere Verarbeitung und vermeidet wiederholtes\n            # Dateidecoding innerhalb der Pipeline.\n            waveform, sample_rate = torchaudio.load(tmp_name)\n", "        try:\n            # Record sends PCM16 mono/16 kHz. Decode directly from RAM, never a file.\n            with wave.open(io.BytesIO(body), 'rb') as audio:\n                if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(),\n                        audio.getcomptype()) != (1, 2, 16000, 'NONE'):\n                    raise ValueError('PCM-WAV mono/16-bit/16-kHz erforderlich.')\n                count = audio.getnframes()\n                if not 0 < count <= 16000 * 7200:\n                    raise ValueError('Ungültige Aufnahmedauer.')\n                frames = audio.readframes(count)\n                if len(frames) != count * 2:\n                    raise ValueError('Unvollständige WAV-Aufnahme.')\n            sample_rate = 16000\n            waveform = torch.frombuffer(bytearray(frames), dtype=torch.int16)\n            waveform = waveform.to(dtype=torch.float32).div_(32768.0).unsqueeze(0)\n", '        finally:\n            if tmp_name:\n                try:\n                    os.unlink(tmp_name)\n                except OSError:\n                    pass\n'
        if text.count(old) != 1 or text.count(cleanup) != 1:
            raise ValueError("Unbekannter temporärer Audiopfad")
        text = text.replace(old, new).replace(cleanup, "")
        text = text.replace("import tempfile\n", "import io\nimport wave\n")
    tree = ast.parse(text)
    if "kienzledoku_commander.worker" in text:
        raise ValueError("Hook bereits vorhanden; Manifest prüfen.")
    lines = text.splitlines(keepends=True)
    changes = []
    if role == "whisper":
        functions = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "lifespan"]
        apps = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "app" for t in n.targets)]
        if len(functions) != 1 or len(apps) != 1:
            raise ValueError("Unbekannte Whisper-Struktur")
        yields = [n for n in functions[0].body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Yield)]
        if len(yields) != 1 or yields[0] is not functions[0].body[-1]:
            raise ValueError("Unbekannter Worker-Lebenszyklus")
        y = yields[0]
        changes.append((y.lineno - 1, y.end_lineno,
            "    commander_control = start_whisper_control(app, transcription_engine)\n"
            "    try:\n        yield\n    finally:\n        close_control(commander_control)\n"))
        changes.append((apps[0].end_lineno, apps[0].end_lineno,
            "app.add_middleware(WhisperGateMiddleware)\n"))
        imports = "from kienzledoku_commander.worker import start_whisper_control, close_control, WhisperGateMiddleware\n"
    elif role == "diar":
        loads = [n for n in tree.body if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == 'pipeline' for t in n.targets)
            and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute)
            and n.value.func.attr == 'from_pretrained']
        if loads:
            if len(loads) != 1:
                raise ValueError('Unbekannter Pipeline-Lader')
            at = loads[0].lineno - 1
            changes.append((at,at,"kwargs['revision'] = '3533c8cf8e369892e6b79ff1bf80f7b0286a54ee'\n"))
        mains = [n for n in tree.body if isinstance(n, ast.If) and ast.unparse(n.test) in ("__name__ == '__main__'", "'__main__' == __name__")]
        if len(mains) != 1 or not mains[0].body:
            raise ValueError("Unbekannter Diarisierungsstart")
        at = mains[0].body[0].lineno - 1
        changes.append((at, at, "    commander_control = start_diar_control(globals())\n"))
        imports = "import os\nos.environ['PYANNOTE_METRICS_ENABLED'] = '0'\nfrom kienzledoku_commander.worker import start_diar_control\n"
    else:
        raise ValueError("Unbekannter Worker")
    # Preserve module docstring and mandatory future-import placement.
    at = 0
    for node in tree.body:
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)) or (isinstance(node, ast.ImportFrom) and node.module == "__future__"):
            at = node.end_lineno
        else:
            break
    changes.append((at, at, imports))
    for start, end, replacement in sorted(changes, reverse=True):
        lines[start:end] = [replacement]
    result = "".join(lines).encode()
    compile(result, "worker-with-commander", "exec")
    return result


def atomic_write(path, data, metadata):
    fd, temporary = tempfile.mkstemp(prefix=".commander-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(), metadata["mode"])
            if os.geteuid() == 0:
                os.fchown(f.fileno(), metadata["uid"], metadata["gid"])
        if "mtime_ns" in metadata:
            os.utime(temporary, ns=(metadata["atime_ns"], metadata["mtime_ns"]))
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def original_path(backup, role, item):
    if role == "whisper" and item["before"] == VAD_BASE:
        return backup / "whisper.vad.original"
    return backup / (role + ".original")


def vad_base(raw, patch):
    if digest(raw) == VAD_BASE:
        return raw
    if digest(raw) != HASHES["whisper"]:
        raise ValueError("Unbekannte Whisper-Ausgangsdatei für KienzleFon-VAD")
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "basic_server.py"
        source.write_bytes(raw)
        subprocess.run(["patch", "-s", "-f", "-F", "0", str(source)], cwd=directory,
                       input=Path(patch).read_bytes(), check=True)
        result = source.read_bytes()
    if digest(result) != VAD_BASE:
        raise ValueError("KienzleFon-VAD-Prüfsumme stimmt nicht")
    return result


def validate_manifest(backup):
    manifest = json.loads((backup / "manifest.json").read_text())
    if set(manifest) != {"whisper", "diar"}:
        raise ValueError("Unvollständiges Sicherungsmanifest")
    for role, item in manifest.items():
        original = original_path(backup, role, item).read_bytes()
        if digest(original) != item["before"]:
            raise ValueError("Sicherung ist beschädigt")
    return manifest


def rollback(backup):
    backup = Path(backup)
    manifest = validate_manifest(backup)
    # Validate every target before restoring any target.
    for item in manifest.values():
        p = Path(item["path"])
        if p.is_symlink() or digest(p.read_bytes()) not in (item["before"], item["after"]):
            raise ValueError("Worker wurde zwischenzeitlich verändert; Rollback abgebrochen.")
    for role, item in manifest.items():
        atomic_write(Path(item["path"]), original_path(backup, role, item).read_bytes(), item)


def apply(paths, backup, expected=None, check=False, vad_patch=None):
    expected = HASHES if expected is None else expected
    backup = Path(backup)
    if set(paths) != set(HASHES):
        raise ValueError("Beide Worker werden benötigt")
    previous_manifest = None
    adopt_vad = False
    revisions = dict.fromkeys(paths, PATCH_REVISION)
    if vad_patch:
        revisions["whisper"] = VAD_REVISION
    if (backup / "manifest.json").exists():
        previous_manifest = validate_manifest(backup)
        for role, item in previous_manifest.items():
            path = Path(paths[role])
            if path.is_symlink() or str(path.resolve()) != item["path"]:
                raise ValueError("Worker-Pfad geändert: " + role)
            live = digest(path.read_bytes())
            if live not in (item["before"], item["after"]):
                if not (vad_patch and role == "whisper" and live == VAD_HOOKED and
                        item["before"] == HASHES["whisper"] and item["after"] == STOCK_HOOKED and
                        item.get("patch_revision") == PATCH_REVISION):
                    raise ValueError("Worker weicht vom Sicherungsmanifest ab: " + role)
                adopt_vad = True
        if all(item.get("patch_revision") == revisions[r] and digest(Path(paths[r]).read_bytes()) == item["after"]
               for r, item in previous_manifest.items()):
            return "bereits installiert"
    plans, manifest, previous = {}, {}, {}
    for role, filename in paths.items():
        p = Path(filename)
        info = p.lstat()
        if not stat.S_ISREG(info.st_mode) or p.is_symlink():
            raise ValueError("Worker muss eine reguläre Datei sein")
        previous[role] = p.read_bytes()
        original = original_path(backup, role, previous_manifest[role]).read_bytes() if previous_manifest else previous[role]
        allowed = {expected[role]}
        if role == "diar":
            allowed.update(LEGACY_DIAR_HASHES)
        if role == "whisper" and vad_patch:
            allowed.add(VAD_BASE)
        if digest(original) not in allowed:
            raise ValueError("Unbekannte SHA-256-Ausgangsdatei: " + role)
        if role == "whisper" and vad_patch:
            with_vad = vad_base(original, vad_patch)
            patched = transform(role, with_vad)
            if digest(patched) != VAD_HOOKED:
                raise ValueError("Unerwartetes Ergebnis des Whisper-Worker-Patches")
            if adopt_vad:
                # Removing Commander later must preserve VAD installed independently.
                original = with_vad
        else:
            patched = transform(role, original)
        plans[role] = (original, patched)
        manifest[role] = {"path": str(p.resolve()), "before": digest(original), "after": digest(patched),
                          "patch_revision": revisions[role],
                          "mode": stat.S_IMODE(info.st_mode), "uid": info.st_uid, "gid": info.st_gid,
                          "atime_ns": info.st_atime_ns, "mtime_ns": info.st_mtime_ns}
    if check:
        return "beide Originaldateien geprüft"
    backup.mkdir(mode=0o700, parents=True, exist_ok=True)
    metadata = {"mode": 0o600, "uid": os.getuid(), "gid": os.getgid()}
    for role, (original, _) in plans.items():
        atomic_write(original_path(backup, role, manifest[role]), original, metadata)
    try:
        for role, (_, patched) in plans.items():
            if patched != previous[role]:
                atomic_write(Path(manifest[role]["path"]), patched, manifest[role])
        atomic_write(backup / "manifest.json", json.dumps(manifest, indent=2).encode(), metadata)
    except BaseException:
        for role, data in previous.items():
            atomic_write(Path(manifest[role]["path"]), data, manifest[role])
        if previous_manifest is not None:
            atomic_write(backup / "manifest.json", json.dumps(previous_manifest, indent=2).encode(), metadata)
        raise
    return "Hooks installiert; Worker noch nicht neu gestartet"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--whisper")
    parser.add_argument("--diar")
    parser.add_argument("--backup", required=True)
    parser.add_argument("--whisper-vad-patch", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    try:
        if args.rollback:
            rollback(args.backup)
            print("Originaldateien wiederhergestellt; Worker neu starten.")
        else:
            if not args.whisper or not args.diar:
                parser.error("--whisper und --diar sind erforderlich")
            print(apply({"whisper": args.whisper, "diar": args.diar}, args.backup, check=args.check,
                        vad_patch=args.whisper_vad_patch))
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Worker-Patch abgebrochen: {error}\n")


if __name__ == "__main__":
    main()
