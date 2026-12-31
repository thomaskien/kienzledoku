"""KienzleDoku 2.2.3 • shared Linux entry point, desktop and server coordination."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import time
import uuid

from installer.linux_adoption import old_port
from installer import linux_desktop as desktop
from installer import linux_terminal as ui, linux_overview as overview, linux_profiles as profiles
from installer.linux_wizard import Wizard, EDIT
from installer.linux_dialog import ask, select, yes
from installer.linux_package import VERSIONS, package, sha, strict, read_catalog
from installer.linux_plan import plan, summary, require, ACCOUNTS, preflight_ports, ROLES
from installer.linux_system import CONFIG, CONNECT, RELEASES, LAUNCH, ROOT, read_inventory

PY = "/usr/bin/python3"


def privilege():
    return [] if os.geteuid() == 0 else ["sudo", "--"]


def verify(root):
    listing = (root / "files.json").read_bytes()
    for name, (expected, executable) in strict(listing).items():
        f = root / name
        require(
            f.is_relative_to(root)
            and ".." not in f.parts
            and f.is_file()
            and not f.is_symlink()
            and sha(f.read_bytes()) == expected
            and (not executable or f.stat().st_mode & 0o111),
            "Paketdatei fehlt oder wurde verändert: " + name,
        )
    return sha(listing)


def stage():
    expected = verify(ROOT)
    target = RELEASES / expected
    code = (ROOT / "installer/linux_bootstrap.py").read_text()
    subprocess.run([*privilege(), PY, "-I", "-B", "-c", code, ROOT, expected], check=True)
    return target


def system(target, msg):
    result = subprocess.run(
        [*privilege(), PY, "-I", "-B", target / "installer/linux_cli.py", "--system-step"],
        input=json.dumps(msg).encode(),
    )
    if result.returncode == 130:
        raise ui.Cancel()
    result.check_returncode()


def inventory():
    data = read_inventory()
    if os.geteuid() != 0:
        if (desktop.data_home() / "kienzledoku/kienzledoku.py").is_file():
            data["record"] = True
        if desktop.desktop_paths()["record"].exists():
            data["record"] = True
        if (Path.home() / ".local/bin/kienzledoku-diktat").is_symlink():
            data["diktat"] = True
    if Path("/opt/kienzledoku-server").is_dir():
        info = data.setdefault("commander.server", {})
        path = Path("/etc/kienzledoku-server/installer.json")
        if os.access(path, os.R_OK):
            info["port"] = strict(path.read_bytes()).get("port", 8185)
    for name, path in (("sumup", "/opt/kienzle-sumup/VERSION"),
                       ("datenpflege", "/opt/kienzledoku-datenpflege/src/bootstrap.php")):
        if name + ".server" not in data and Path(path).is_file():
            data["standalone." + name] = True
            data["legacyPort." + name] = old_port(name)
    if CONFIG.is_file():
        cfg = tomllib.loads(CONFIG.read_text())
        for name in ACCOUNTS:
            old = cfg.get(name, {})
            if old.get("service", {}).get("enabled"):
                data["has_role." + name] = True
            work = old.get("workstation", old)
            if work.get("enabled") and work.get("mode") == "server":
                data.setdefault(name + ".workstation", {}).update(
                    mode="server", url=work.get("url", "")
                )
    return data


def prepare_connection(req, p, legacy, interactive, guided=False):
    if not p["connect"] or p["intent"] not in ("install", "configure", "update", "repair"):
        return
    old = tomllib.loads(CONFIG.read_text())["t2med"] if CONFIG.exists() else {}
    new = req.get("t2med", {})
    if (
        old
        and not guided
        and interactive
        and not new
        and p["intent"] == "configure"
        and any(c["name"] == "connect" and c["via"] == "suite" for c in p["components"])
    ):
        new = {
            "target": ask("T2med-FHIR-Adresse", old["target"]),
            "ca_file": ask("CA-Datei (Minus entfernt die Zuordnung)", old.get("ca_file", "")),
            "cdn_port": int(ask("CDN-Port", old.get("cdn_port", 16570))),
        }
        if new["ca_file"] == "-":
            new["ca_file"] = ""
    profile = {}
    if p["record"] and legacy.client_config.config_path().is_file():
        profile = legacy.client_config.load()["connection"]
        if profile["mode"] == "direct":
            if interactive:
                require(
                    yes("Record verwendet Direktbetrieb. Ausdrücklich auf Connect umstellen?"),
                    "Direktbetrieb bleibt unverändert.",
                )
            else:
                p["warnings"].append(
                    "Direktbetrieb • Wechsel zu Connect muss ausdrücklich bestätigt werden."
                )
        for field in ("target", "ca_file"):
            if old and profile.get(field, "") != old.get(field, ""):
                raise ValueError(
                    "Record und zentrale Connect-Konfiguration weichen bei "
                    + field
                    + " ab. Bestand bleibt erhalten."
                )
            if field in new and profile.get(field, "") != new[field]:
                raise ValueError("Abweichendes Ziel im Record-Profil. Bitte sorgfältig abgleichen.")
    if not old and not new:
        if profile:
            new = {k: profile.get(k, "") for k in ("target", "ca_file")}
        elif interactive:
            new = {
                "target": ask("T2med-FHIR-Adresse", "https://127.0.0.1:16567/aps/fhir/api/r4"),
                "cdn_port": int(ask("CDN-Port", "16570")),
                "ca_file": ask("Pfad zur T2med-CA (optional)"),
            }
        else:
            p["warnings"].append("T2med-Adresse wird bei der Ersteinrichtung abgefragt.")
    p["t2med"] = new
    if new:
        plan({**req, "t2med": new}, inventory())
    if old and new and any(old.get(k) != v for k, v in new.items()):
        p["warnings"].append("Änderung der zentralen T2med-Verbindung betrifft alle Benutzer.")
    if interactive and (new or old):
        t = {**old, **new}
        print(
            "T2med •",
            t.get("target"),
            "• CDN",
            t.get("cdn_port", 16570),
            "• CA",
            t.get("ca_file") or "System",
        )


SMS_PACKAGES = [
    "python3",
    "xdg-utils",
    "libgtk-4-1",
    "libwebkitgtk-6.0-4",
    "bubblewrap",
    "xdg-dbus-proxy",
    "apparmor",
]


def sms_preflight():
    import ctypes

    for lib, pkg in [("libgtk-4.so.1", "libgtk-4-1"), ("libwebkitgtk-6.0.so.4", "libwebkitgtk-6.0-4")]:
        try:
            ctypes.CDLL(lib)
        except OSError:
            raise ValueError(
                "SMS-Fenster kann die Bibliothek nicht laden. Ubuntu-Paket prüfen: " + pkg
            ) from None
    for path in (
        "/usr/bin/xdg-open",
        "/usr/bin/bwrap",
        "/usr/bin/xdg-dbus-proxy",
        "/sbin/apparmor_parser",
    ):
        require(os.access(path, os.X_OK), "Programm für das SMS-Fenster fehlt: " + path)


def prerequisites(p, skip):
    packages = []
    if p["desktop"] and p["connect"]:
        packages += ["desktop-file-utils", "xdg-utils", "pkexec"]
    if p["diktat"]:
        packages += [
            "python3-gi",
            "gir1.2-gtk-3.0",
            "gir1.2-atspi-2.0",
            "gir1.2-ayatanaappindicator3-0.1",
            "gir1.2-keybinder-3.0",
            "xdotool",
        ]
    sms = any(a["key"] == "sms.workstation" for a in p["actions"])
    if sms:
        packages = list(dict.fromkeys(([] if skip else packages) + SMS_PACKAGES))
    elif skip or not packages:
        return
    missing = [
        pkg
        for pkg in packages
        if subprocess.run(
            ["dpkg-query", "-W", "-f=${db:Status-Status}", pkg], capture_output=True
        ).stdout
        != b"installed"
    ]
    if missing:
        require(
            not skip,
            "Fehlende Ubuntu-Pakete für SMS bei übersprungener Paketinstallation: "
            + ", ".join(missing),
        )
        print("Benötigte Systempakete •", ", ".join(missing), flush=True)
        subprocess.run([*privilege(), "apt-get", "update"], check=True)
        subprocess.run([*privilege(), "apt-get", "install", "-y", *missing], check=True)
    if sms:
        sms_preflight()


def check_endpoints(p):
    failed = []
    if p["connect"]:
        for endpoint in ("t2med", "cdn"):
            try:
                result = subprocess.run([CONNECT, "--test", endpoint], capture_output=True, timeout=30)
                if result.returncode:
                    failed.append(endpoint.upper())
            except subprocess.TimeoutExpired:
                failed.append(endpoint.upper())
    if failed:
        msg = "Verbindung oder Zertifikat prüfen · " + ", ".join(failed)
        if not ui.interactive():
            raise ValueError(msg)
        print(ui.colour(msg, 33))
    else:
        print("Technische Prüfungen der Auswahl erfolgreich.")


def check_tools(p):
    for selected, path, label in [
        (p["bench"], Path("/usr/local/bin/kienzlebench"), "KienzleBench"),
        (p["diktat"], Path.home() / ".local/bin/kienzledoku-diktat", "Diktat"),
        (p["record"], Path.home() / ".local/bin/kienzledoku", "Record"),
    ]:
        if selected:
            require(path.is_file() and os.access(path, os.X_OK), label + " fehlt.")
    if p["commander"]:
        subprocess.run(["systemctl", "is-active", "--quiet", "kienzledoku-commander"], check=True)
    if p["desktop"] and p["connect"]:
        require(desktop.association() == desktop.HANDLER, "Connect-Protokollzuordnung fehlt.")


def describe(p, inv):
    print("\nKienzleDoku 2.2.3 • " + p["intent"])
    for c in p["components"]:
        name = c["name"]
        role = {
            "server": "Server",
            "system": "System",
            "workstation": "Arbeitsplatz",
            "tools": "Werkzeug",
        }[c["role"]]
        mark = (
            "über Connect"
            if c["via"] == "connect"
            else "integriert"
            if c["via"] == "suite"
            else "Abhängigkeit"
            if c["via"] == "dependency"
            else "Modulpaket"
        )
        print(f"  {role:14} {name:13} {c['version']:8} {mark}  {c['address']}")
    for listener in p["listeners"]:
        print(
            "  "
            + listener["name"]
            + " • "
            + listener["bind"]
            + ":"
            + str(listener["port"])
            + " • "
            + ACCOUNTS.get(listener["name"], "lokaler Dienst")
        )
    if p["gpu"]:
        print("  Commander • Hardware, Modelle und benötigter Speicher im nächsten Schritt")
    for warning in p["warnings"]:
        print("  Hinweis • " + warning)
    print(
        "Systemweite Änderungen benötigen Administratorrechte. Modulpläne werden vor Ausführung einzeln bestätigt."
    )


def validate_packages(root):
    catalog = read_catalog(root)
    for key, entry in catalog.items():
        require(
            key == entry["id"] + "." + entry["role"]
            and entry["version"] == VERSIONS[entry["id"]]
            and Path(entry["file"]).name == entry["file"],
            "Katalogidentität ungültig.",
        )
        spec = package(root / "modules" / entry["file"], entry)
        if key == "sms.workstation":
            require(
                spec.get("linux", {}).get("packages") == SMS_PACKAGES,
                "SMS-Laufzeiten im Installer und im Modul stimmen nicht überein.",
            )
    return catalog


def tool(p, root, cat, remove):
    if p["bench"] and not (remove and (p["commander"] or p["record"])):
        # Record and Commander release their own registrations after uninstall.
        client = "client-" + str(os.getuid())
        owners = (["server"] if p["commander"] else []) + ([client] if p["record"] else [])
        if not owners:
            owners = ["server" if os.geteuid() == 0 else client]
        subprocess.run(
            [
                *privilege(),
                PY,
                "-I",
                "-B",
                root / "linux/install_bench.py",
                "remove" if remove else "install",
                *owners,
            ],
            check=True,
        )
    if p["diktat"]:
        e = cat["diktat.workstation"]
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / "diktat"
            package(root / "modules" / e["file"], e, folder)
            if remove:
                desktop.dictation_remove(folder)
            else:
                subprocess.run([PY, "-B", folder / "installieren"], check=True)


def read_request(args, inv):
    defs = {}
    if args.suite:
        require(
            not args.components and args.modules is None and args.services is None and not args.tools,
            "Bitte nur eine Konfigurationsquelle verwenden.",
        )
        defs = strict(args.suite.read_bytes())
        require(isinstance(defs, dict), "JSON-Objekt erforderlich.")
    elif args.components:
        require(
            args.modules is None and args.services is None and not args.tools,
            "Voreinstellung und Einzelwahl nicht mischen.",
        )
        if args.components in ("client", "both"):
            defs["workstation"] = {"record": {}}
        if args.components in ("server", "both"):
            defs["server"] = {"commander": {}}
    elif args.modules is not None or args.services is not None or args.tools:
        for role, names in [
            ("workstation", args.modules),
            ("server", args.services),
            ("tools", args.tools),
        ]:
            if names:
                defs[role] = {k.strip(): {} for k in names.split(",") if k.strip()}
    if args.uninstall:
        defs["intent"] = "remove"
    elif args.action:
        defs["intent"] = args.action
    if not any(k in defs for k in ("workstation", "server", "tools")):
        if args.plan:
            raise ValueError(
                "--plan mit --suite, --modules, --services, --tools oder --components verwenden."
            )
        defs = select(inv, defs.get("intent"))
    elif not args.suite and not args.plan and not args.components:
        defs = select(inv, defs.get("intent", "install"), defs)
    return defs


def source_catalog(plan_only):
    if (ROOT / "files.json").is_file():
        verify(ROOT)
        return validate_packages(ROOT)
    if not plan_only:
        raise ValueError("Bitte das vollständige Linux-Paket verwenden.")


def run(args, legacy):
    if any((args.plan, args.list_modules, args.status, args.rollback)):
        return operation(args, legacy)
    home = not any(
        (
            args.suite,
            args.modules,
            args.services,
            args.components,
            args.tools,
            args.action,
            args.uninstall,
        )
    )
    while True:
        try:
            if not operation(args, legacy, home):
                return
            home = True
        except ui.Back:
            if not home:
                raise
            print("Zurück zum Hauptmenü.")


def operation(args, legacy, home=False):
    if args.list_modules:
        print(json.dumps(VERSIONS, indent=2))
        return
    if args.status:
        print(json.dumps(inventory(), indent=2, ensure_ascii=False))
        if CONNECT.is_file() and CONFIG.is_file():
            subprocess.run([CONNECT, "--list"], check=True)
        return
    if args.rollback:
        require(
            not args.plan and bool(re.fullmatch("kd[0-9a-f]{24}", args.rollback)),
            "Ungültige Rücknahme.",
        )
        legacy.ubuntu_version()
        if yes("Gesicherte Fachmodule und Connect dieses Vorgangs zurücknehmen?"):
            system(stage(), {"rollback": args.rollback})
            folder = desktop.state() / args.rollback
            if (folder / "desktop.json").is_file():
                desktop.restore(folder)
                desktop.revert_record(args.rollback)
        return
    if args.plan and not any((args.components, args.suite, args.modules, args.services, args.tools)):
        args.components = legacy.previous_components()
    if not args.plan and os.geteuid() == 0 and (args.components in ("client", "both") or args.modules):
        raise ValueError(
            "Arbeitsplatz als angemeldeter Desktop-Benutzer starten. Nur Server dürfen als root laufen."
        )
    catalog = source_catalog(args.plan)
    if not args.plan:
        legacy.ubuntu_version()
        overview.preflight()
    initial_inventory = sha(json.dumps(read_inventory(), sort_keys=True).encode())
    before = sha(CONFIG.read_bytes()) if CONFIG.is_file() else None
    inv = inventory()
    if home:
        overview.dashboard(inv)
    try:
        req = read_request(args, inv)
    except (ValueError, OSError) as exc:
        if not home:
            raise
        print(ui.colour(str(exc), 31))
        return True
    if args.plan:
        p = plan(req, inv)
        preflight_ports(p, inv, overview.active_ports())
        prepare_connection(req, p, legacy, False)
        result = summary(p)
        result.update(changes=False, phase="selection", requiresAdmin=True)
        if args.components:
            result.update(components=args.components, selection=p["components"])
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if req.get("workstation") and os.geteuid() == 0:
        msg = (
            "Arbeitsplatz als angemeldeter Desktop-Benutzer starten. Nur Server dürfen als root laufen."
        )
        if home:
            print(msg)
            return True
        raise ValueError(msg)
    if args.suite:
        plan(req, inv)
    for role, names in ROLES.items():
        require(not set(req.get(role, {})) - set(names), "Unbekannte Komponente für " + role)
    if (
        req.get("intent", "install") in EDIT
        and "diktat" in req.get("workstation", {})
        and not inv.get("record")
    ):
        req["workstation"].setdefault("record", {})
    wizard = Wizard(req, inv, legacy, before, bool(args.suite))
    p = wizard.review(
        describe,
        lambda req, p, legacy, interactive: prepare_connection(req, p, legacy, interactive, True),
    )
    initial_config = before if p["connect"] else None
    if wizard.pins:
        p["pins"] = wizard.pins
    answers = wizard.ai
    if "connect" in req.get("server", {}) and p["intent"] == "remove":
        require(
            len(p["components"]) == 1,
            "Die gemeinsame Connect-Laufzeit erst nach allen anderen Komponenten getrennt entfernen.",
        )
    if p["intent"] == "remove" and "connect" in req.get("workstation", {}):
        deps = [
            key
            for key, v in inv.items()
            if (key.endswith(".workstation") or key == "record")
            and key.split(".")[0] not in req["workstation"]
        ]
        require(not deps, "Connect wird noch benötigt von " + ", ".join(deps))
    checking = p["intent"] == "check"
    removing = p["intent"] == "remove"
    editing = p["intent"] in EDIT
    if editing and p["record"] and p["intent"] in ("install", "update"):
        print(
            "Record • Vorhandene Benutzereinstellungen und Commander-Zugang bleiben erhalten, sofern nicht geändert."
        )
    if not editing and not checking and not legacy.yes("Auswahl bestätigen und fortfahren?"):
        return
    tid = "kd" + uuid.uuid4().hex[:24]
    if editing:
        if p.get("t2med"):
            req["t2med"] = p["t2med"]
        if profiles.checkpoint().exists() and not yes(
            "Vorhandenen Zwischenstand durch diese bestätigte Auswahl ersetzen?"
        ):
            return
        profiles.save_pending(req, tid)
        ui.section("Systempakete", "Wir prüfen die benötigten Laufzeiten der ausgewählten Module.")
        prerequisites(p, args.skip_packages)
        if any(time.time() - v["reviewed"] > 290 for v in p.get("pins", [])):
            wizard.pins = None
            if wizard.certificate_review(p) is False:
                raise ValueError("Adresse geändert. Bitte den T2med-Schritt erneut planen.")
            p["pins"] = wizard.pins
    target = stage()
    backup = None
    if p["desktop"] and p["connect"] and (editing or removing):
        backup = desktop.journal(tid, p["record"])
    msg = dict(
        plan=p, id=tid, inventoryHash=initial_inventory, configHash=initial_config
    )
    applied = False
    try:
        system(target, msg)
        applied = not checking
        if checking:
            for role in p["roles"]:
                if role["role"] == "workstation":
                    subprocess.run([CONNECT, "--test", role["module"], "workstation"], check=True)
            check_tools(p)
            check_endpoints(p)
            return
        if removing:
            tool(p, target, catalog, True)
        if p["intent"] in ("install", "configure", "repair", "update", "remove") and (
            p["record"] or p["commander"]
        ):
            choice = "both" if p["record"] and p["commander"] else "client" if p["record"] else "server"
            if removing:
                legacy.uninstall(choice, False, False)
            else:
                cfg = tomllib.loads(CONFIG.read_text())["t2med"] if p["record"] else {}
                legacy.install_selected(
                    choice, answers, args.skip_packages, cfg, target, tid, wizard.record
                )
        if editing:
            tool(p, target, catalog, False)
        if backup:
            old = strict((backup / "desktop.json").read_bytes())["previous"]
            desktop.register(target, p, old)
            desktop.finish(backup)
        if editing:
            check_tools(p)
            if backup and p["record"]:
                desktop.commit_record(tid)
        print("Vorgang abgeschlossen • " + tid)
        print("Verwaltung • " + str(LAUNCH))
        if editing and any(a["key"] == "sms.workstation" for a in p["actions"]):
            print("SMS einrichten • /opt/kienzledoku-sms/kienzledoku-sms --settings")
        if p["connect"] and not removing:
            print(
                "Zertifikate und Verbindung prüfen • "
                + (
                    "kienzleconnect --settings"
                    if p["desktop"]
                    else "kienzleconnect --settings-headless"
                )
            )
            if editing and "datenpflege" in req.get("workstation", {}):
                print("Datenpflege • Unter Connect → Datenpflege iPads verwalten und das Standardgerät auswählen.")
    except BaseException:
        if applied:
            print(
                "Folgeschritt fehlgeschlagen. Fachmodule und Connect werden zurückgenommen.",
                file=sys.stderr,
            )
            try:
                system(target, {"rollback": tid})
            finally:
                if backup:
                    desktop.revert_record(tid)
                    desktop.restore(backup, True)
        raise
    if editing:
        profiles.clear_pending(tid)
    text = overview.report(p, tid, inventory())
    for item in wizard.deferred:
        print("  → " + item)
        text += item + "\n"
    if not ui.interactive():
        return
    while True:
        choices = {"home": "Zur Modulverwaltung", "save": "Installationsbericht speichern"}
        if editing:
            choices["test"] = "Verbindungen und Funktionen prüfen"
        if p["connect"] and not removing:
            choices["setup"] = "Offene Einrichtung in Connect aufrufen"
        action = ui.choose("Nächste Schritte · Enter beendet den Assistenten", choices, enter="done")
        if action == "done":
            return
        if action == "home":
            args.suite = args.modules = args.services = args.components = args.tools = args.action = None
            args.uninstall = False
            return True
        if action == "save":
            dest = Path(ui.entry("Neue Berichtsdatei", "kienzledoku-" + tid + ".txt")).expanduser()
            try:
                with open(
                    dest, "x", encoding="utf-8", opener=lambda n, f: os.open(n, f, 0o600)
                ) as stream:
                    stream.write(text)
                print("Bericht gespeichert • " + str(dest))
            except OSError as exc:
                print(exc)
        elif action == "setup":
            subprocess.run(
                [CONNECT, "--settings"]
                if p["desktop"]
                else [*privilege(), CONNECT, "--settings-headless"]
            )
        elif action == "test":
            check = plan(
                dict(intent="check", **{role: {name: {} for name in req[role]} for role in ROLES}),
                inventory(),
            )
            system(
                target,
                dict(
                    plan=check,
                    id=tid,
                    inventoryHash=sha(json.dumps(read_inventory(), sort_keys=True).encode()),
                    configHash=sha(CONFIG.read_bytes())
                    if check["connect"] and CONFIG.is_file()
                    else None,
                ),
            )
            check_tools(p)
            for role in check["roles"]:
                if role["role"] == "workstation":
                    subprocess.run([CONNECT, "--test", role["module"], "workstation"], check=True)
            check_endpoints(check)
