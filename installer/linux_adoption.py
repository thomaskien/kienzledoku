"""Confirm adoption. The module checks file ownership and known versions."""

import ipaddress
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import tomllib
from urllib.parse import urlsplit

from installer.linux_plan import require, url

SUMUP = Path("/etc/kienzle-sumup")


def old_port(name):
    """Use only the listener port. Never copy or display legacy settings."""
    try:
        if name == "sumup":
            path = SUMUP / "kienzle-sumup.toml"
            if path.resolve() != path or not path.is_file() or path.stat().st_size > 1048576:
                return None
            value = tomllib.loads(path.read_text())["app"]["port"]
        else:
            path = Path("/etc/kienzledoku-datenpflege/web-settings")
            if path.resolve() != path or not path.is_file() or path.stat().st_size > 4096:
                return None
            value = int(path.read_text().splitlines()[1])
            if value == 8445:
                bootstrap = Path("/opt/kienzledoku-datenpflege/src/bootstrap.php")
                if bootstrap.is_file() and "const VERSION = '1.0';" in bootstrap.read_text().splitlines():
                    return 8444
        if type(value) is int and 1024 <= value <= 65535:
            return value
    except (OSError, ValueError, IndexError, TypeError, KeyError):
        pass
    return None


def adoption(info, name, intent, settings, confirm):
    if (name not in ("sumup", "datenpflege") or info["status"] != "present"
            or info.get("managed") or intent not in ("update", "install")):
        return intent, settings
    version = info.get("installedVersion")
    if name == "sumup":
        require(version in ("1.4.1", "1.5") and info.get("configured"),
                "Unbekannte SumUp-Installation. Konfiguration und Version prüfen.")
        flag, label = "adoptExisting", "SumUp"
    else:
        require(info.get("installation") == "standalone" and version in ("1.0", "1.0.1", "1.0.2", "1.1.0", "1.1.1"),
                "Datenpflege • Alte Installation erkannt. Übernahme nicht möglich. Das iPad muss bei einer Neueinrichtung neu eingerichtet werden.")
        flag, label = "migrateStandalone", "Datenpflege"
    require(confirm(f"{label} {version} ist einzeln installiert. Bestand prüfen, sichern und übernehmen?"),
            f"{label} bleibt unverändert.")
    return "update", dict(settings, **{flag: True})


def renew_sumup(settings, tx, confirm):
    """Only rotate a proven self-signed leaf, retaining the local key and a rollback copy."""
    target = settings.get("publicUrl")
    require(target, "SumUp • Bitte unter Erweitert die gewünschte HTTPS-Adresse eintragen.")
    host = urlsplit(url(target, "sumup")).hostname
    try:
        san = "IP:" + str(ipaddress.ip_address(host))
    except ValueError:
        san = "DNS:" + host
    cert, key = SUMUP / "server.crt", SUMUP / "server.key"
    for path in (cert, key):
        require(path.resolve() == path and path.is_file() and path.stat().st_uid == os.geteuid()
                and not path.stat().st_mode & 0o022 and path.stat().st_nlink == 1,
                "SumUp • Besitz und Dateirechte des Zertifikats prüfen.")
    require(not key.stat().st_mode & 0o007, "SumUp • Privaten Schlüssel schützen.")
    tx.watch(cert)
    original = cert.read_bytes()
    meta = ssl._ssl._test_decode_cert(str(cert))
    require(meta["issuer"] == meta["subject"] and original.count(b"BEGIN CERTIFICATE") == 1,
            "SumUp • Eigenes CA-Zertifikat für die neue Adresse bereitstellen. Bestand bleibt erhalten.")

    def openssl(*args):
        p = subprocess.run(["openssl", *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
        require(not p.returncode, "SumUp • Zertifikat konnte nicht geprüft oder ausgestellt werden.")
        return p.stdout

    openssl("verify", "-check_ss_sig", "-CAfile", cert, cert)
    mode = cert.stat().st_mode & 0o777
    print(f"SumUp • Das selbstsignierte Zertifikat passt nicht zu {host}.")
    print("  Das bisherige Zertifikat wird gesichert. Danach den neuen Fingerabdruck in Connect prüfen.")
    require(confirm(f"Neues SumUp-Serverzertifikat für {host} ausstellen?"), "Zertifikat bleibt erhalten.")
    with tempfile.TemporaryDirectory(dir=tx.base) as tmp:
        staged = Path(tmp) / "server.crt"
        openssl("req", "-new", "-x509", "-key", key, "-sha256", "-days", "365",
                "-subj", "/CN=" + host, "-addext", "subjectAltName=" + san,
                "-addext", "basicConstraints=critical,CA:FALSE", "-addext", "extendedKeyUsage=serverAuth",
                "-addext", "keyUsage=critical,digitalSignature,keyEncipherment", "-out", staged)
        openssl("verify", "-purpose", "sslserver", "-CAfile", staged,
                "-verify_ip" if san.startswith("IP:") else "-verify_hostname", host, staged)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(staged, key, password=lambda: b"")
        print("  " + openssl("x509", "-in", staged, "-noout", "-fingerprint", "-sha256").decode().strip())
        tx.write(cert, staged.read_bytes(), mode)

