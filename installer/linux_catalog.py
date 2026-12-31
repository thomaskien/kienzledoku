"""Generate and freeze the Linux module catalogue in a staged payload."""

import json
import shutil
import tarfile
from installer.linux_package import BUNDLES, VERSIONS, package, sha, strict


BEFUNDWAND_164 = {
    "server": "adbb4283308ed5bb8ba35ddd8d5b590bf9a4c47ed66fec733eb8e615572b7772",
    "workstation": "4083c9d66eeddcd02a32ea8d63dd1c5c022a62af57141170696ff7704b50b1d1",
}


def freeze(payload, modules):
    dest = payload / "modules"
    dest.mkdir()
    entries = {}
    for path in sorted(modules.glob("*.tar.gz")):
        with tarfile.open(path, "r:gz") as t:
            if path.name == "KienzleDoku-Diktat-1.0.1-Linux.tar.gz":
                meta = dict(
                    id="diktat", role="workstation", version="1.0.1", schema=1, os="linux", arch="x86_64"
                )
            else:
                candidates = [i for i in t if i.isfile() and i.name.split("/")[-1] == "module.json"]
                if len(candidates) != 1 or candidates[0].size > 1024 * 1024:
                    raise ValueError("Fehlendes oder mehrdeutiges Modulmanifest: " + path.name)
                meta = strict(t.extractfile(candidates[0]).read())
        key = meta["id"] + "." + meta["role"]
        if (
            key in entries
            or BUNDLES.get(key) != meta["version"]
            or meta["schema"] != 1
            or meta["os"] != "linux"
            or meta["arch"] != "x86_64"
        ):
            raise ValueError("Unbekannter oder doppelter Stand: " + key)
        item = {k: meta[k] for k in ("id", "role", "version", "schema", "os", "arch")}
        item.update(file=path.name, size=path.stat().st_size, sha256=sha(path.read_bytes()))
        if item["id"] == "datenpflege":
            with tarfile.open(path) as dp:
                for filename in ("packaging/module_backend.py", "install_linux.sh"):
                    code = dp.extractfile(filename).read()
                    if b"core.restrict_management" not in code or b"core.NO_IP_RESTRICTION" not in code:
                        raise ValueError("Für Datenpflege fehlt die optionale IP-Beschränkung der iPad-Verwaltung.")
        if item["id"] == "befundwand" and item["sha256"] != BEFUNDWAND_164[item["role"]]:
            raise ValueError("Für 2.2.3 wird das aktualisierte Befundwand-Paket 1.6.4 benötigt.")
        shutil.copyfile(path, dest / path.name)
        package(dest / path.name, item)
        entries[key] = item
    if set(entries) != set(BUNDLES):
        raise ValueError("Fehlende Module: " + str(set(BUNDLES) - set(entries)))
    programs = {
        str(p.relative_to(payload)): sha(p.read_bytes())
        for p in [
            payload / "kienzleconnect",
            *payload.glob("Kienzlebench-*-Linux"),
            *payload.glob("libkienzledoku_product.so"),
        ]
    }
    cat = dict(schema=1, version="2.2.3", versions=VERSIONS, packages=entries, programs=programs)
    path = dest / "catalog.json"
    path.write_text(json.dumps(cat, sort_keys=True, indent=2) + "\n")
    module = payload / "installer/linux_package.py"
    import re

    source, n = re.subn(
        r"(?m)^CATALOG_SHA = .+$", f"CATALOG_SHA = '{sha(path.read_bytes())}'", module.read_text()
    )
    if n != 1:
        raise ValueError("Katalogbindung fehlt.")
    module.write_text(source)


def seal(payload):
    files = {}
    for p in sorted(payload.rglob("*")):
        if p.is_symlink():
            raise ValueError("Verknüpfung im Paket")
        if p.is_file() and p != payload / "files.json":
            files[str(p.relative_to(payload))] = [sha(p.read_bytes()), bool(p.stat().st_mode & 0o111)]
    (payload / "files.json").write_text(json.dumps(files, sort_keys=True, indent=2) + "\n")
