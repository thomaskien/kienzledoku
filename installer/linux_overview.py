"""Read-only system overview, preflight and operator-facing results."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tomllib

from installer.linux_package import sha
from installer.linux_plan import PORTS, ROLES, require, live_listeners
from installer.linux_system import CONFIG, CONNECT, RELEASES, STATE, ROOT
from installer.linux_terminal import colour, safe, section
from installer.linux_network import detect

LABELS = dict(
    connect="Connect",
    commander="Commander",
    record="Record",
    ocr="OCR",
    befundwand="Befundwand",
    sumup="SumUp",
    datenpflege="Datenpflege",
    sms="SMS",
    bench="KienzleBench",
    diktat="Diktat",
)
UNITS = dict(
    commander=["kienzledoku-commander"],
    ocr=["kienzledoku-ocr"],
    befundwand=["kienzledoku-befundwand", "kienzledoku-befundwand-apache"],
    datenpflege=["kienzledoku-datenpflege", "kienzledoku-datenpflege-php"],
    sumup=["kienzle-sumup-php", "kienzle-sumup-apache"],
)


def output(cmd):
    try:
        return subprocess.check_output(cmd, timeout=4, stderr=subprocess.DEVNULL, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def active_ports():
    result = []
    for path in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
        if path.is_file() and os.access(path, os.R_OK):
            result += live_listeners(path.read_text())
    return result


def preflight(root=ROOT):
    section("Vorabprüfung", "Wir prüfen Paket, Speicherplatz, Zugriffsrechte und belegte Anschlüsse.")
    for base in (Path("/opt"), Path("/var"), Path.home()):
        if base.is_dir():
            free = shutil.disk_usage(base).free
            print(f"  {base} · {free / 1024**3:.1f} GiB frei")
            require(free > (root / "files.json").stat().st_size, "Kein freier Platz unter " + str(base))
    require(os.geteuid() == 0 or shutil.which("sudo"), "sudo für die Systemschritte fehlt.")
    require(os.access(Path.home(), os.W_OK), "Das eigene Benutzerverzeichnis ist nicht beschreibbar.")
    for exe in ("apt-get", "dpkg-query", "systemctl", "bash"):
        require(shutil.which(exe), "Benötigtes Systemprogramm fehlt • " + exe)
    if os.geteuid() == 0:
        require(
            os.access("/opt", os.W_OK) and os.access("/var/lib", os.W_OK),
            "Systempfade nicht beschreibbar.",
        )
    pending = STATE / "pending"
    if pending.is_file() and os.access(pending, os.R_OK):
        raise ValueError(
            "Unterbrochene Systemtransaktion prüfen. Rücknahme mit dem zugehörigen Installer und --rollback "
            + safe(pending.read_text())
        )
    listing = (root / "files.json").read_bytes()
    dest = RELEASES / sha(listing)
    if dest.exists() or dest.is_symlink():
        entries = json.loads(listing)
        entries["files.json"] = [sha(listing), False]
        actual = list(dest.rglob("*"))
        require(
            not dest.is_symlink()
            and not any(p.is_symlink() for p in actual)
            and {str(p.relative_to(dest)) for p in actual if p.is_file()} == set(entries)
            and all(sha((dest / k).read_bytes()) == digest for k, (digest, _) in entries.items()),
            "Die gespeicherte Paketkopie wurde verändert. Zielordner prüfen • " + str(dest),
        )
    else:
        size = sum((root / k).stat().st_size for k in json.loads(listing))
        require(shutil.disk_usage("/opt").free >= size, "Zu wenig Platz für die Paketkopie in /opt.")
    used = sorted({x["port"] for x in active_ports()} & set(PORTS.values()))
    print("  Standardports in Benutzung · " + (", ".join(map(str, used)) or "keine"))
    print(colour("  ✓ Paket und Systemvoraussetzungen geprüft. Modulspezifische Prüfungen folgen.", 32))


def installed(inv):
    result = {k: {} for k in ROLES}
    for role, names in ROLES.items():
        for name in names:
            key = name + "." + role
            if key not in inv and not (role == "workstation" and inv.get(name)):
                continue
            users = inv.get(key, {}).get("users", [])
            if role == "workstation" and (os.geteuid() == 0 or users and str(os.getuid()) not in users):
                continue
            if role == "tools" and users and str(os.getuid()) not in users:
                continue
            result[role][name] = {}
    if "connect.system" in inv and not any(
        n not in ("bench", "commander", "diktat") for g in result.values() for n in g
    ):
        result["server"]["connect"] = {}
    if any("commander" in g or "record" in g for g in result.values()):
        result["tools"].pop("bench", None)
    return result


def dashboard(inv, interfaces=None):
    section("KienzleDoku 2.2.3 · Linux", "Bestand auf " + safe(socket.gethostname()))
    for net in detect() if interfaces is None else interfaces:
        print(f"  {safe(net['interface'])} · {net['ip']} · {net['network']}")
    gpu = output(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    if gpu:
        print("  GPU · " + safe(gpu.replace("\n", " / ")))
    cfg = tomllib.loads(CONFIG.read_text()) if CONFIG.is_file() else {}
    print("\n  Komponente                  Version    Status")
    for name, label in LABELS.items():
        matches = [
            (r, inv[name + "." + r])
            for r in ("server", "workstation", "system", "tools")
            if name + "." + r in inv
        ]
        if not matches and (inv.get(name) or (name == "connect" and CONNECT.is_file())):
            matches = [("system" if name == "connect" else "workstation", {})]
        if not matches:
            print(f"  {label:27} {'—':10} Nicht installiert")
        for role, info in matches:
            title = label + {"workstation": " · Arbeitsplatz", "server": " · Server"}.get(role, "")
            mark = "Installiert"
            code = 32
            if role == "server" and name in UNITS:
                statuses = [output(["systemctl", "is-active", unit]) for unit in UNITS[name]]
                mark, code = (
                    ("Läuft", 32) if all(v == "active" for v in statuses) else ("Dienst prüfen", 31)
                )
            if role == "workstation" and info.get("mode") == "server":
                mark = "Verknüpft"
            if role == "tools" and not os.access("/usr/local/bin/kienzlebench", os.X_OK):
                mark, code = "Starter prüfen", 33
            m = cfg.get(name, {})
            binding = m.get("service" if role == "server" else "workstation", m)
            if isinstance(binding, dict) and binding.get("enabled") is False:
                mark, code = "Connect deaktiviert", 33
            print(f"  {title:27} {safe(info.get('version', '—')):10} {colour(mark, code)}")


def report(p, tid, inv):
    lines = ["KienzleDoku 2.2.3 · " + tid]
    section("Abschlussprüfung", "Wir prüfen den technischen Stand der gewählten Komponenten.")
    for c in p["components"]:
        name, role = c["name"], c["role"]
        info = inv.get(name + "." + role, {})
        address = c.get("address") or info.get("publicUrl") or info.get("url") or ""
        if name == "commander":
            address = "Port " + str(info.get("port", 8185))
        state = "Eingerichtet"
        if role == "server" and name in UNITS:
            state = (
                "Läuft"
                if all(output(["systemctl", "is-active", u]) == "active" for u in UNITS[name])
                else "Dienst prüfen"
            )
        elif role == "workstation" and c["via"] == "connect":
            state = "Serververweis eingerichtet"
        if p["intent"] in ("enable", "disable", "remove", "check"):
            state = {
                "enable": "Aktiviert",
                "disable": "Deaktiviert",
                "remove": "Entfernt",
                "check": "Geprüft",
            }[p["intent"]]
            if c["via"] == "dependency":
                state = "Gemeinsame Laufzeit"
        if info.get("setup") == "pending" and p["intent"] in (
            "install",
            "configure",
            "repair",
            "update",
        ):
            state += " · Einrichtung offen"
        line = f"{LABELS[name]} · {state}  {safe(address)}".rstrip()
        lines.append(line)
        print(colour("  " + line, 33 if "prüfen" in state or "offen" in state else 32))
    if p["intent"] in ("install", "configure", "repair", "update"):
        for name, hint in dict(
            datenpflege="In Connect iPads verwalten, koppeln und das Standardgerät wählen.",
            sumup="Terminal-Kopplung und Betriebsart prüfen.",
            sms="Versandweg über das Anwendungsmenü einrichten.",
            record="Drittanbieter-Aufruf in T2med einrichten.",
        ).items():
            if any(c["name"] == name for c in p["components"]):
                lines.append(LABELS[name] + " · " + hint)
                print("  → " + lines[-1])
    return "\n".join(lines) + "\n"
