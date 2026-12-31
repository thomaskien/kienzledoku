"""Collect the supplied Linux modules without rebuilding independent projects."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def supplied_module(catalog, module, version, expected):
    info = json.loads(catalog.read_bytes())
    if (info["id"], info["version"], info["role"], info["os"], info["arch"], info["schema"]) != (
        module, version, "server", "linux", "x86_64", 1
    ):
        raise ValueError("Unpassender Modulkatalog für " + module)
    items = info["packages"] if module == "ocr" else info["artifacts"]
    entry, = [item for item in items if item["kind"] == "module"]
    name = entry["file"]
    if Path(name).name != name or not name.endswith(".tar.gz"):
        raise ValueError("Ungültiger Archivname für " + module)
    path = catalog.parent / name
    if (path.is_symlink() or entry["sha256"] != expected or path.stat().st_size != entry["size"]
            or digest(path) != expected):
        raise ValueError("Modulprüfung fehlgeschlagen für " + module)
    return path, expected


def build(base, out):
    ocr = base.parent / "kienzledoku-ocr/dist/kienzledoku-ocr-4.1.2-linux.json"
    dp = (base.parent / "t2med-self-checkin/kienzledoku-datenpflege/dist/datenpflege-1.1.1"
          / "KienzleDoku-Datenpflege-1.1.1-Linux-x86_64.module.catalog.json")
    sources = [
        supplied_module(ocr, "ocr", "4.1.2", "1a5c8dfce0df49953d6385f75930c59ceb7213c2e96ce2c4281159697ee26498"),
        supplied_module(dp, "datenpflege", "1.1.1", "e2e3550936e9fb2e32c0b1f484b3f1a688f2d0979e1cba27fc290a6b529e5608"),
    ]
    previous = base / "dist/linux-2.1.5"
    old = json.loads((previous / "build-2.1.5.json").read_bytes())
    if old["version"] != "2.1.5" or old["sha256"] != digest(previous / old["archive"]):
        raise ValueError("Früheren Linux-Stand prüfen.")
    for name in (
        "KienzleDoku-Diktat-1.0.1-Linux.tar.gz",
        "kienzledoku-befundwand-1.6.4-linux-x86_64-server.tar.gz",
        "kienzledoku-befundwand-1.6.4-linux-x86_64-workstation.tar.gz",
        "kienzledoku-sms-2.1.2-linux-x86_64-workstation.tar.gz",
        "sumup-1.5.2-linux-x86_64-server.tar.gz",
    ):
        sources.append((previous / "modules" / name, old["files"]["modules/" + name]))
    modules = out / "modules"
    modules.mkdir(parents=True, exist_ok=False)
    for path, expected in sources:
        if path.is_symlink() or digest(path) != expected:
            raise ValueError("Falscher Lieferstand für " + path.name)
        target = modules / path.name
        with path.open("rb") as source, target.open("xb") as destination:
            shutil.copyfileobj(source, destination)
        if digest(target) != expected:
            raise ValueError("Fehler beim Kopieren von " + path.name)
    prov = out / "provenance"
    prov.mkdir(exist_ok=True)
    for source in (ocr, dp):
        shutil.copyfile(source, prov / source.name)
    print("Geprüfte Linux-Module:", len(sources))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.base.resolve(), args.output.resolve())
