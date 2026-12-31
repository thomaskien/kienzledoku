"""Verifizierte Linux-Pakete und JSON-Vertrag der Fachmodule."""

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tarfile

ACTIONS = {"detect", "plan", "apply", "check", "rollback", "remove"}
BUNDLES = {
    "ocr.server": "4.1.2",
    "befundwand.server": "1.6.4",
    "befundwand.workstation": "1.6.4",
    "sumup.server": "1.5.2",
    "datenpflege.server": "1.1.1",
    "sms.workstation": "2.1.2",
    "diktat.workstation": "1.0.1",
}
VERSIONS = {
    **{k.split(".")[0]: v for k, v in BUNDLES.items()},
    "connect": "2.2.0",
    "record": "2.2.3",
    "commander": "2.2.3",
    "bench": "1.4",
}
CATALOG_SHA = "DEVELOPMENT"


class PackageError(ValueError):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def strict(data):
    def pairs(items):
        d = dict(items)
        if len(d) != len(items):
            raise PackageError("Doppeltes JSON-Feld.")
        return d

    def invalid(_):
        raise PackageError("Ungültiger Zahlenwert.")

    try:
        return json.loads(data, object_pairs_hook=pairs, parse_constant=invalid)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise PackageError("Ungültiges JSON.") from None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_catalog(root, pinned=None):
    raw = (root / "modules/catalog.json").read_bytes()
    if sha(raw) != (pinned or CATALOG_SHA):
        raise PackageError("Linux-Katalog wurde verändert.")
    data = strict(raw)
    if (
        data["schema"] != 1
        or data["version"] != "2.2.3"
        or data["versions"] != VERSIONS
        or set(data["packages"]) != set(BUNDLES)
    ):
        raise PackageError("Unvollständiger oder falscher Linux-Katalog.")
    for name, digest in data["programs"].items():
        if (
            not (root / name).is_file()
            or (root / name).is_symlink()
            or sha((root / name).read_bytes()) != digest
        ):
            raise PackageError("Programmdatei verändert: " + name)
    return data["packages"]


def package(path, entry, dest=None):
    """Prüfung und Extraktion lesen dieselben Bytes. Ziel muss neu sein."""
    if (
        path.name != entry["file"]
        or path.is_symlink()
        or not path.is_file()
        or path.stat().st_size != entry["size"]
        or not 0 < entry["size"] <= 64 * 1024**2
    ):
        raise PackageError("Paketdatei oder Größe stimmt nicht.")
    data = path.read_bytes()
    if sha(data) != entry["sha256"]:
        raise PackageError("Paket-Prüfsumme stimmt nicht: " + path.name)
    files = {}
    seen = set()
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for i in archive:
            p = PurePosixPath(i.name)
            total += i.size
            if (
                not p.parts
                or p.is_absolute()
                or ".." in p.parts
                or "\\" in i.name
                or p in seen
                or not (i.isdir() or i.isreg())
                or i.size < 0
                or i.issparse()
                or total > 128 * 1024**2
                or len(seen) >= 5000
                or len(i.name) > 400
            ):
                raise PackageError("Unzulässiger Archiveintrag.")
            seen.add(p)
            if i.isfile():
                files[p] = (archive.extractfile(i).read(), bool(i.mode & 0o111))
    if any(parent in files for p in seen for parent in p.parents):
        raise PackageError("Verzeichnis mit Dateinamen verwechselt.")
    is_dictation = entry["id"] == "diktat"
    marker = "installieren" if is_dictation else "module.json"
    roots = [p.parent for p in files if p.name == marker]
    if len(roots) != 1 or len(roots[0].parts) > 1 or not all(p.is_relative_to(roots[0]) for p in seen):
        raise PackageError("Modulwurzel fehlt oder ist nicht eindeutig.")
    files = {p.relative_to(roots[0]): v for p, v in files.items()}
    if is_dictation:
        if files[PurePosixPath("VERSION")][0].decode().strip() != entry["version"]:
            raise PackageError("Diktat-Version passt nicht.")
        manifest = entry
    else:
        manifest = strict(files[PurePosixPath("module.json")][0])
        if (
            any(manifest.get(k) != entry[k] for k in ("id", "version", "schema", "arch", "os", "role"))
            or manifest.get("scope") != "system"
            or set(manifest.get("actions", [])) != ACTIONS
            or manifest.get("entrypoint") != ["bin/module-installer"]
            or not files.get(PurePosixPath("bin/module-installer"), (None, False))[1]
            or {item["id"] for item in manifest["requires"]} != {"connect"}
        ):
            raise PackageError("Modulvertrag passt nicht zum Katalog.")
    if dest is not None:
        dest.mkdir(mode=0o755)
        for rel, (content, executable) in files.items():
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(content)
                os.fchmod(f.fileno(), 0o755 if executable else 0o644)
    return manifest


def invoke(folder, action, request):
    manifest = strict((folder / "module.json").read_bytes())
    identity = {k: manifest[k] for k in ("schema", "id", "role")}
    if action not in ACTIONS or any(request.get(k) != v for k, v in identity.items()):
        raise PackageError("Unpassender Modulaufruf.")
    env = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/root" if os.geteuid() == 0 else str(Path.home()),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "DEBIAN_FRONTEND": "noninteractive",
    }
    p = subprocess.run(
        [folder / "bin/module-installer", action],
        cwd=folder,
        input=json.dumps(request, allow_nan=False).encode(),
        capture_output=True,
        env=env,
    )
    try:
        if len(p.stdout) > 4 * 1024**2:
            raise PackageError("Modulantwort zu groß.")
        result = strict(p.stdout)
        rc = {
            "absent": 0,
            "present": 0,
            "ready": 0,
            "unchanged": 0,
            "ok": 0,
            "blocked": 3,
            "needs_input": 2,
            "failed": 1,
        }
        if (
            not isinstance(result, dict)
            or any(result.get(k) != v for k, v in identity.items())
            or type(result.get("changed")) != bool
            or rc.get(result.get("status")) != p.returncode
            or action in ("detect", "plan", "check")
            and result["changed"]
        ):
            raise PackageError("Ungültiger Modulstatus.")
    except (TypeError, ValueError):
        raise PackageError(
            f"{identity['id']} • {action} lieferte kein gültiges Ergebnis (Exit {p.returncode})."
        ) from None
    if p.returncode:
        # Never pass the module's original exception text, URLs, or secret values to logs.
        import re

        hints = [result.get("code", "")]
        if isinstance(result.get("missing"), list):
            hints.extend(result["missing"])
        fields = ", ".join(
            x for x in hints if isinstance(x, str) and re.fullmatch(r"[a-zA-Z0-9._-]{1,80}", x)
        )
        descriptions = {
            "ADOPTION_REQUIRED": "Einzelinstallation erkannt. Zur Übernahme die Aktualisierung wählen.",
            "unmanaged": "Einzelinstallation erkannt. Nur bekannte, unveränderte Versionen können übernommen werden.",
            "HOST_CHANGE": "Die Serveradresse hat sich geändert. Zertifikat und Bindung vor der Übernahme prüfen.",
            "LEGACY_UNITS": "Dienstdateien der Altinstallation weichen ab. Vor einer Übernahme prüfen.",
            "LEGACY_FILES": "Alte Installation erkannt. Übernahme nicht möglich. Das iPad muss bei einer Neueinrichtung neu eingerichtet werden.",
            "LEGACY_BINARY": "Unbekannte private Connect-Version. Altbestand bleibt erhalten.",
            "certificate_mismatch": "SumUp-Zertifikat passt nicht zur angegebenen Serveradresse.",
            "certificate_missing": "Bestandszertifikat fehlt. Zertifikat und Schlüssel gemeinsam aus der Sicherung wiederherstellen.",
            "foreign_file": "Abweichende Programmdateien. Altbestand bleibt erhalten.",
            "foreign_service": "Fremde Dienstdefinition erkannt. Altbestand bleibt erhalten.",
            "linux_window": "Das SMS-Fenster kann nicht starten. GTK 4, WebKitGTK 6 und die Ubuntu-Pakete prüfen.",
            "apparmor": "AppArmor für das SMS-Fenster prüfen und SMS reparieren.",
            "apparmor_changed": "Das AppArmor-Profil wurde geändert. Installation erneut planen.",
            "apparmor_conflict": "Fremdes AppArmor-Profil am Ziel. Die vorhandene Datei bleibt erhalten.",
            "connect_missing": "Connect fehlt. Connect zuerst installieren und einrichten.",
            "connect_version": "Connect aktualisieren und die Installation erneut starten.",
            "connect_setup": "Die lokale Freigabe und den Modulstarter in Connect prüfen.",
            "connect_invalid": "Die Konfiguration mit kienzleconnect --check prüfen.",
            "connect_path": "Connect muss in einem administrativ geschützten Pfad liegen.",
            "busy": "Ein anderer Installationsvorgang läuft. Bitte später erneut versuchen.",
            "missing_settings": "Die aufgeführten Einstellungen ergänzen.",
        }
        code = result.get("code")
        hint = descriptions.get(code) if isinstance(code, str) else None
        if not hint:
            hint = {"needs_input": "Eingaben ergänzen.", "blocked": "Voraussetzungen und Bestandskonflikte prüfen."}.get(
                result["status"], "Modulschritt fehlgeschlagen. Installation und Dienststatus prüfen."
            )
        raise PackageError(f"{identity['id']} ({identity['role']}) • {action} • {hint} {fields}".rstrip(), code)
    if action == "plan" and result["status"] != "unchanged" and not result.get("revision"):
        raise PackageError("Modulplan ohne Revision.")
    return result
