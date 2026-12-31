"""Pack a local Linux test candidate. This never approves a release or uploads files."""

import hashlib
import json
import os
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile


def fingerprints(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def local_package(stage, output):
    info = json.loads(stage.read_bytes())
    payload = Path(info["stage"])
    if (
        info["version"] != "2.2.3"
        or info["files"] != fingerprints(payload)
        or not info.get("plaintext_scan")
    ):
        raise ValueError("Ungeprüfter oder geänderter Stand.")
    output.mkdir(parents=True, exist_ok=True)
    name = payload.name + ".tar.gz"
    with tempfile.TemporaryDirectory() as t:
        temp = Path(t)
        path = temp / name
        with tarfile.open(path, "w:gz") as tar:
            for file in sorted(payload.rglob("*")):
                if file.is_symlink() or file.suffix.lower() in (
                    ".exe",
                    ".msi",
                    ".dmg",
                    ".ps1",
                    ".command",
                ):
                    raise ValueError("Unerwartete Beilage.")
                if file.is_file():
                    tar.add(
                        file,
                        arcname=payload.name + "/" + str(file.relative_to(payload)),
                        recursive=False,
                    )
        with tarfile.open(path) as tar:
            if len(tar.getmembers()) != len(info["files"]) or not all(i.isfile() for i in tar):
                raise ValueError("Ungültiger Archivaufbau.")
            tar.extractall(temp, filter="data")
        root = temp / payload.name
        assert fingerprints(root) == info["files"]

        def execute(*args, code=0):
            p = subprocess.run(
                [root / "install_linux.sh", *args],
                cwd=root,
                capture_output=True,
                text=True,
                env=dict(
                    os.environ,
                    HOME=t,
                    XDG_DATA_HOME=t,
                    XDG_CONFIG_HOME=t,
                    XDG_STATE_HOME=t,
                    PYTHONDONTWRITEBYTECODE="1",
                ),
            )
            if p.returncode != code:
                raise RuntimeError(f"{args} • {p.returncode} • {p.stderr[:220]}")
            return p.stdout

        checks = []
        assert "SELF-TEST OK" in execute("--self-test")
        checks.append("self-test")
        # Simulate the two imports that used to leave unindexed files in the release tree.
        subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             "import sys; sys.path[:0]=['.', 'server-windows/linux']; "
             "import kienzledoku_linux_runtime, managed_update"],
            check=True, cwd=root,
        )
        assert "SELF-TEST OK" in execute("--self-test")
        assert fingerprints(root) == info["files"]
        checks.append("repeated-start-after-server-imports")
        assert len(json.loads(execute("--list-modules"))) == 10
        checks.append("inventory")
        catalog = json.loads((root / "modules/catalog.json").read_bytes())
        for role in ("server", "workstation"):
            entry = catalog["packages"]["befundwand." + role]
            assert entry["version"] == "1.6.4"
            with tarfile.open(root / "modules" / entry["file"]) as module:
                manifest, = (m for m in module if Path(m.name).name == "module.json")
                metadata = json.load(module.extractfile(manifest))
            assert metadata["role"] == role and metadata["version"] == entry["version"]
            if role == "server":
                assert "kienzledoku-befundwand-apache.service" in metadata["services"]
                assert "apache2.service" not in metadata["services"]
            checks.append("befundwand-1.6.4-" + role)
        assert catalog["versions"]["connect"] == "2.2.0"
        assert catalog["versions"]["datenpflege"] == "1.1.1"
        assert catalog["versions"]["ocr"] == "4.1.2"
        assert catalog["versions"]["record"] == catalog["versions"]["commander"] == info["version"]
        dp = catalog["packages"]["datenpflege.server"]
        with tarfile.open(root / "modules" / dp["file"]) as module:
            assert "server/public/devices.php" in module.getnames()
            assert "kienzleconnect" not in module.getnames()
            for filename in ("install_linux.sh", "packaging/module_backend.py"):
                code = module.extractfile(filename).read()
                assert b"core.restrict_management" in code and b"core.NO_IP_RESTRICTION" in code
        checks.append("datenpflege-1.1-optional-management-restriction")
        assert "datenpflege.key" not in (root / "installer/linux_suite.py").read_text()
        assert "--device-key" not in execute("--help")
        checks.append("connect-2.2-no-key")
        runtime = root / "server-windows/linux/runtime"
        prompt = (root / "prompt_documentation.txt").read_bytes()
        assert (runtime / "prompt_documentation.txt").read_bytes() == prompt
        assert "Wirkstärke und Einnahmehäufigkeit" not in prompt.decode()
        assert (root / "kienzledoku_document.py").read_bytes() == (runtime / "kienzledoku_document.py").read_bytes()
        document = runpy.run_path(str(root / "kienzledoku_document.py"))
        assert "sozialanamnese" in document["DOCUMENT_FIELDS"]
        assert "sozialanamnese" not in document["DEFAULT_DOCUMENT_FIELDS"]
        assert document["DOCUMENT_CODES"]["sozialanamnese"] == "SOZ"
        checks.append("optional-sozialanamnese")
        assert "asr_lead_ms" in (runtime / "kienzledoku_commander/api.py").read_text()
        assert "LiveCorrections" in (root / "kienzledoku_speech.py").read_text()
        checks.append("record-local-corrections-whisper-lead")
        assert (root / "docs/universal.md").is_file()
        assert (runtime / "kienzledoku_commander/universal.py").is_file()
        assert "universal.dispatch(" in (runtime / "kienzledoku_commander/api.py").read_text()
        assert 'id="multilingual"' in (root / "kienzledoku.py").read_text()
        assert "multilingual_pause_ms" in (root / "kienzledoku_speech.py").read_text()
        assert "prompt_multilingual.txt" in (runtime.parent / "install_server.py").read_text()
        checks.extend(["universal", "multilingual", "prompt"])
        for flag, module in (("--modules", "record"), ("--services", "commander"), ("--modules", "sms")):
            p = json.loads(execute("--plan", flag, module))
            assert p["version"] == info["version"]
            assert [c["name"] for c in p["components"]].count("bench") == int(module != "sms")
            if module == "sms":
                assert not p["gpu"] and next(c for c in p["components"] if c["name"] == module)["version"] == "2.1.2"
            checks.append("selection-" + module)
        for variant in ("client", "server", "both"):
            p = json.loads(execute("--plan", "--components", variant))
            assert p["components"] == variant and not p["changes"] and p["gpu"] == (variant != "client")
            assert [c["name"] for c in p["selection"]].count("bench") == 1
            checks.append(variant)
        for example in sorted((root / "examples").glob("*.json")):
            p = json.loads(execute("--plan", "--suite", example))
            assert p["version"] == info["version"]
            assert not p["gpu"] and not p["changes"]
            checks.append(example.name)
        assert info["files"] == fingerprints(root)
        pkg = next((root / "modules").glob("*ocr-*.tar.gz"))
        pkg.write_bytes(pkg.read_bytes()[:-2] + b"xx")
        execute("--self-test", code=1)
        checks.append("tamper-rejected")
        dst = output / name
        with dst.open("xb") as f, path.open("rb") as src:
            shutil.copyfileobj(src, f)
        digest = hashlib.sha256(dst.read_bytes()).hexdigest()
        (output / (name + ".sha256")).write_text(digest + "  " + name + "\n")
        info.pop("stage")
        info.update(
            sha256=digest,
            bytes=dst.stat().st_size,
            localChecks=checks,
            platform="linux-x86_64",
            archive=name,
            nativeUbuntuVerified=False,
            releaseApproved=False,
        )
        (output / f"build-{info['version']}.json").write_text(json.dumps(info, indent=2) + "\n")
        print(name, digest, len(info["files"]), checks)
