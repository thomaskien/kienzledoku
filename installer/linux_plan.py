"""Pure Linux suite planning. No account changes, service calls or GPU probing."""

import copy
import ipaddress
import re
from urllib.parse import urlsplit
from installer.linux_package import VERSIONS, BUNDLES
from installer.linux_network import networks

PORTS = {"commander": 8185, "ocr": 8443, "datenpflege": 8444, "befundwand": 8445, "sumup": 8446}
ACCOUNTS = {
    "ocr": "kienzledoku-ocr",
    "befundwand": "kienzledoku-befundwand",
    "sumup": "kienzle-sumup",
    "datenpflege": "kd-datenpflege",
}
ROLES = {
    "workstation": ("connect", "record", "ocr", "befundwand", "datenpflege", "sumup", "sms", "diktat"),
    "server": ("connect", "ocr", "befundwand", "sumup", "datenpflege", "commander"),
    "tools": ("bench",),
}
INTENTS = ("install", "update", "configure", "repair", "disable", "enable", "check", "remove")
SMS = "/opt/kienzledoku-sms/kienzledoku-sms"


def require(valid, message):
    if not valid:
        raise ValueError(message)


def url(value, module):
    text = str(value).strip().rstrip("/")
    if "://" not in text:
        text = "https://" + text
    u = urlsplit(text)
    require(
        u.scheme == "https"
        and u.hostname
        and not u.path
        and u.username is None
        and not u.query
        and not u.fragment
        and not any(k in text for k in ("?", "#", "%", "\\", " "))
        and not text.endswith(":")
        and u.hostname not in ("0.0.0.0", "::")
        and u.port != 0,
        "Ungültige HTTPS-Adresse für " + module,
    )
    require(not any(ord(c) < 32 or ord(c) == 127 for c in text), "Ungültige Serveradresse.")
    host = u.hostname
    if re.fullmatch(r"[0-9.]+", host) or ":" in host:
        try:
            ipaddress.ip_address(host)
        except ValueError:
            raise ValueError("Ungültige IP-Adresse.") from None
    elif len(host) > 253 or not all(
        re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", v)
        for v in host.rstrip(".").split(".")
    ):
        raise ValueError("Ungültiger Servername.")
    return "https://" + u.netloc + (":" + str(PORTS[module]) if u.port is None else "")


def overlap(a, b):
    return a["port"] == b["port"] and (
        a["bind"] == b["bind"] or "0.0.0.0" in (a["bind"], b["bind"]) or "::" in (a["bind"], b["bind"])
    )


def clean_settings(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            require(
                isinstance(key, str)
                and not re.search(
                    r"password|token|api_key|affiliate_key|^secrets$|patient|deeplink", key, re.I
                ),
                "Zugangsdaten gehören nicht in die Konfigurationsdatei.",
            )
            if key == "secretRefs":
                require(
                    isinstance(value, dict)
                    and set(value) <= {"sumup.api_key", "sumup.affiliate_key", "mail.password"}
                    and all(
                        isinstance(v, str) and re.fullmatch("[a-zA-Z0-9._-]{1,80}", v)
                        for v in value.values()
                    ),
                    "Ungültige Referenz auf einen geschützten Zugang.",
                )
            else:
                clean_settings(value)
    elif isinstance(obj, list):
        for item in obj:
            clean_settings(item)


def plan(request, existing=None):
    existing = existing or {}
    cfg = copy.deepcopy(request)
    require(
        isinstance(cfg, dict)
        and not set(cfg) - {"schema", "intent", "t2med", *ROLES}
        and cfg.get("schema", 1) == 1,
        "Unbekanntes Schema oder unbekannte Installationsrolle.",
    )
    intent = cfg.get("intent", "install")
    require(intent in INTENTS, "Unbekannte Aktion.")
    removing = intent == "remove"
    active = intent not in ("remove", "disable")
    edits = intent in ("install", "configure", "repair", "update")
    clean_settings(cfg)
    rows = []
    for role, allowed in ROLES.items():
        group = cfg.setdefault(role, {})
        require(
            isinstance(group, dict) and not set(group) - set(allowed),
            "Unbekannte Komponente für " + role,
        )
        for name, opts in group.items():
            require(isinstance(opts, dict), "Einstellungen als Objekt angeben: " + name)
            rows.append((name, role, opts))
    require(rows, "Bitte mindestens eine Komponente wählen.")
    ws, servers = cfg["workstation"], cfg["server"]
    if "diktat" in ws and "record" not in ws and edits and not existing.get("record"):
        ws["record"] = {}
        rows.append(("record", "workstation", {}))
    if edits and ("record" in ws or "commander" in servers) and "bench" not in cfg["tools"]:
        cfg["tools"]["bench"] = {}
        rows.append(("bench", "tools", {}))
    if removing and "record" in ws and existing.get("diktat") and "diktat" not in ws:
        raise ValueError("Diktat braucht Record. Zuerst Diktat entfernen oder beide wählen.")
    if intent in ("disable", "enable"):
        require(
            all(name in ACCOUNTS or name in ("sms", "record") for name, _, _ in rows),
            "Aktivieren und Deaktivieren gilt für Connect-Freigaben.",
        )
    needs = any(name not in ("bench", "commander", "diktat") for name, _, _ in rows)
    if "t2med" in cfg:
        t = cfg["t2med"]
        require(
            needs
            and edits
            and isinstance(t, dict)
            and set(t) <= {"target", "cdn_port", "ca_file", "launch_urls"},
            "T2med-Einstellungen passen nicht zur Auswahl.",
        )
        if "target" in t:
            u = urlsplit(t["target"])
            require(
                u.scheme == "https"
                and u.hostname
                and u.username is None
                and not u.query
                and not u.fragment
                and u.path.rstrip("/") == "/aps/fhir/api/r4",
                "Bitte die vollständige T2med-FHIR-Adresse angeben.",
            )
        if "cdn_port" in t:
            require(type(t["cdn_port"]) == int and 0 < t["cdn_port"] < 65536, "Ungültiger CDN-Port.")
    listeners = []

    def listener(name, address, port):
        require(type(port) == int and 1 <= port <= 65535, "Ungültiger Anschluss für " + name)
        line = dict(name=name, bind=str(ipaddress.IPv4Address(address)), port=port)
        for other in listeners:
            if overlap(line, other):
                alt = port + 1
                while alt < 65536 and any(o["port"] == alt for o in listeners):
                    alt += 1
                raise ValueError(
                    f"Port {port} überschneidet sich bei {other['name']} und {name}."
                    + (f" Alternative {alt} auf dem Ziel prüfen." if alt < 65536 else "")
                )
        listeners.append(line)

    actions = []
    roles = []
    components = []
    warnings = []
    for name, role, opts in rows:
        key = name + "." + role
        local = role == "server"
        prev = existing.get(key, {})
        if name in ACCOUNTS:
            if local:
                if edits:
                    if "publicUrl" in opts:
                        opts["publicUrl"] = url(opts["publicUrl"], name)
                    address = opts.get("publicUrl", prev.get("publicUrl", ""))
                    if not address and intent == "install" and not prev:
                        raise ValueError("Erreichbare Serveradresse für " + name + " fehlt.")
                    bind = opts.get(
                        "bindAddress", opts.get("listenAddress", prev.get("bind", "0.0.0.0"))
                    )
                    if address:
                        if name == "sumup":
                            opts.setdefault("publicUrl", address)
                        listener(name, bind, urlsplit(address).port or PORTS[name])
                    else:
                        warnings.append(
                            name + " übernimmt Adresse und Port aus dem vorhandenen Dienst."
                        )
                    if name == "befundwand":
                        if intent == "install" and not prev:
                            require(
                                opts.get("allowedNetworks"),
                                "Erlaubtes Praxisnetz der Befundwand fehlt.",
                            )
                            require(
                                bind != "0.0.0.0",
                                "Befundwand benötigt eine konkrete lokale IPv4-Adresse.",
                            )
                        if opts.get("allowedNetworks"):
                            private = [
                                ipaddress.ip_network(n)
                                for n in (
                                    "10.0.0.0/8",
                                    "172.16.0.0/12",
                                    "192.168.0.0/16",
                                    "100.64.0.0/10",
                                    "127.0.0.0/8",
                                )
                            ]
                            require(
                                all(
                                    any(
                                        ipaddress.ip_network(n.strip(), strict=False).subnet_of(v)
                                        for v in private
                                    )
                                    for n in opts["allowedNetworks"].split(",")
                                ),
                                "Nur konkrete Praxisnetze freigeben.",
                            )
                        listener(
                            "befundwand.intern",
                            "127.0.0.1",
                            opts.get("listenPort", prev.get("listenPort", 18765)),
                        )
                    if name == "datenpflege":
                        require(not set(opts) - {"publicUrl", "listenAddress", "allowedNetworks", "migrateStandalone", "workstations"},
                                "Unbekannte Einstellung für den Datenpflege-Server.")
                        if opts.pop("workstations", None):
                            warnings.append("Alte Arbeitsplatzlisten bleiben unberücksichtigt. iPads in Connect verwalten.")
                        access = opts.get("allowedNetworks", prev.get("allowedNetworks", ""))
                        require(isinstance(access, str), "IP-Adressen oder Praxisnetze für die Geräteverwaltung angeben.")
                        # Send an explicit empty value to clear a previous installer-managed rule.
                        opts["allowedNetworks"] = networks(access) if access else ""
                        if access:
                            warnings.append("Datenpflege • IP-Beschränkung der iPad-Verwaltung aktiv · " + opts["allowedNetworks"])
                        else:
                            warnings.append("Datenpflege • Alle Rechner mit Zugriff auf den Dienst können ohne PIN iPads hinzufügen und löschen.")
                    if name == "ocr":
                        if name in ws:
                            opts["workstation"] = True
                        require(
                            type(opts.get("writeEnabled", True)) is bool,
                            "writeEnabled muss ein Wahrheitswert sein.",
                        )
                    require(
                        not set(opts)
                        & {"connectBinary", "connect_binary", "reservedPorts", "plannedListeners"},
                        "Laufzeitpfade und Portreservierung verwaltet die Suite.",
                    )
                change = dict(module=name, role="service", enabled=active)
                if active and not prev and intent == "install" and not existing.get("has_role." + name):
                    change["account"] = ACCOUNTS[name]
                roles.append(change)
            elif name == "befundwand" and opts.get("mode", prev.get("mode", "server")) == "local":
                require(set(opts) <= {"mode"}, "Lokale Befundwand benötigt keine URL.")
                if intent in ("enable", "check"):
                    roles.append(dict(module=name, role=role, enabled=True))
                if active:
                    opts["mode"] = "local"
                else:
                    roles.append(dict(module=name, role=role, enabled=False))
            else:
                if name == "datenpflege":
                    for field in ("devices", "default_device", "workstation"):
                        opts.pop(field, None)
                require(
                    set(opts) <= {"mode", "url", "ca_file"}
                    and opts.get("mode", "server") == "server",
                    "Ungültige Arbeitsplatzoption für " + name,
                )
                if edits:
                    value = opts.get("url") or servers.get(name, {}).get("publicUrl") or prev.get("url")
                    if value:
                        opts["url"] = url(value, name)
                    require(value or intent != "install", "Serveradresse für " + name + " fehlt.")
                    opts["mode"] = "server"
                roles.append(
                    dict(
                        module=name,
                        role=role,
                        enabled=active,
                        **(dict(opts, adapter="") if edits else {}),
                    )
                )
                components.append(
                    dict(
                        name=name,
                        role=role,
                        version=VERSIONS[name],
                        via="connect",
                        address=opts.get("url", ""),
                    )
                )
                continue
        elif name in ("record", "sms"):
            require(not opts, "Keine zusätzlichen Optionen für " + name)
            change = dict(module=name, role=role, enabled=active)
            if name == "sms" and active:
                change["adapter"] = SMS
            roles.append(change)
            if name == "sms" and not removing:
                opts["mode"] = "local"
        elif name == "commander":
            require(
                set(opts) <= {"port"}
                and type(opts.get("port", 8185)) == int
                and 1024 <= opts.get("port", 8185) <= 65535,
                "Commander-Modelle werden im KI-Dialog gewählt.",
            )
            if edits:
                listener(name, "0.0.0.0", opts.get("port", prev.get("port", 8185)))
        else:
            require(not opts, "Unbekannte Einstellung für " + name)
        components.append(
            dict(
                name=name,
                role=role,
                version=VERSIONS[name],
                via="package" if key in BUNDLES else "suite",
                address=opts.get("publicUrl", ""),
            )
        )
        if key in BUNDLES and name != "diktat" and intent not in ("enable", "disable"):
            actions.append(dict(key=key, settings={} if removing else opts))
    if removing:
        # Keep the other role, module data, certificates and unrelated options.
        # Disabling only toggles enabled and deliberately skips this cleanup.
        for change in roles:
            name = change["module"]
            if change["role"] == "service":
                change.update(account="")
            elif name == "sms":
                change.update(adapter="")
            elif name in ACCOUNTS:
                change.update(mode="server", url="", ca_file="", adapter="")
                if name == "datenpflege":
                    change.update(workstation="", default_device="", devices=[])
    if edits:
        selected = {v["name"] for v in listeners}
        for name in PORTS:
            known = existing.get(name + ".server", {})
            if name not in selected and known.get("port"):
                listener(name, known.get("bind", "0.0.0.0"), known["port"])
            if name == "befundwand" and "befundwand.intern" not in selected and known.get("listenPort"):
                listener("befundwand.intern", "127.0.0.1", known["listenPort"])
        for a in actions:
            if a["key"] == "ocr.server":
                a["settings"]["plannedListeners"] = [
                    dict(bindAddress=x["bind"], port=x["port"]) for x in listeners if x["name"] != "ocr"
                ]
            if a["key"] == "sumup.server":
                a["settings"]["reservedPorts"] = sorted(
                    {x["port"] for x in listeners if x["name"] != "sumup"}
                )
    for c in components:
        info = existing.get(c["name"] + "." + c["role"], {})
        c["installed"] = info.get("version") if isinstance(info, dict) else None
    if needs and not any(c["name"] == "connect" for c in components):
        components.insert(
            0,
            dict(
                name="connect", role="system", version=VERSIONS["connect"], via="dependency", address=""
            ),
        )
    if "sms" in ws and edits:
        warnings.append(
            "SMS benötigt GTK 4 und WebKitGTK 6.0. Bei eingeschränkten Benutzer-Namespaces wird ein eigenes AppArmor-Profil für das SMS-Fenster eingerichtet."
        )
    if "datenpflege" in ws and edits:
        warnings.append(
            "Zuerst Datenpflege-Server 1.1 einrichten. Danach HTTPS-Adresse und Zertifikat in Connect prüfen und iPads koppeln."
        )
    if "sumup" in servers and edits:
        for group in ("sumup", "fhir"):
            val = (
                servers["sumup"]
                .get(group, {})
                .get(
                    "mode",
                    "mock" if intent == "install" and not existing.get("sumup.server") else "Bestand",
                )
            )
            require(val in ("live", "mock", "Bestand"), "Ungültiger SumUp-Modus.")
            warnings.append("SumUp • " + group + " • " + val)
    ocr = servers.get("ocr", {})
    write = ocr.get(
        "writeEnabled", True if intent == "install" and not existing.get("ocr.server") else None
    )
    if "ocr" in servers and edits:
        warnings.append(
            "OCR • "
            + (
                {
                    True: "Schreibbetrieb mit Einzelbestätigung",
                    False: "Testbetrieb",
                    None: "Betriebsart beibehalten",
                }[write]
            )
        )
    return dict(
        schema=1,
        version="2.2.3",
        intent=intent,
        components=components,
        desktop=bool(ws),
        connect=needs,
        roles=roles,
        actions=actions,
        listeners=listeners,
        warnings=warnings,
        gpu="commander" in servers and edits,
        t2med=cfg.get("t2med", {}),
        record="record" in ws,
        commander="commander" in servers,
        bench="bench" in cfg["tools"],
        diktat="diktat" in ws,
    )


def summary(p):
    return {
        k: p[k]
        for k in (
            "version",
            "intent",
            "components",
            "desktop",
            "connect",
            "gpu",
            "listeners",
            "warnings",
        )
    }


def live_listeners(table):
    """Read Linux listeners without allocating ports or probing remote devices."""
    result = []
    for row in table.splitlines()[1:]:
        cols = row.split()
        if len(cols) < 4 or cols[3] != "0A":
            continue
        address, port = cols[1].split(":")
        if len(address) == 8:
            ip = str(ipaddress.IPv4Address(bytes.fromhex(address)[::-1]))
        elif address == "0" * 32:
            ip = "::"
        else:
            continue
        result.append(dict(name="belegt", bind=ip, port=int(port, 16)))
    return result


def preflight_ports(p, existing, active, ai=None):
    if p["intent"] not in ("install", "configure", "update", "repair"):
        return
    desired = p["listeners"][:]
    if ai:
        for i in desired:
            if i["name"] == "commander":
                i["bind"] = ai.get("NativeBind", "127.0.0.1")
        from native_gpu import local_role

        for role, port in [("asr", 8179), ("diar", 8183), ("llm", 8086)]:
            if local_role(ai, role):
                internal = dict(name="commander." + role, bind="127.0.0.1", port=port)
                require(
                    not any(overlap(i, internal) for i in desired),
                    "Konflikt mit KI-Dienst " + role + " auf Port " + str(port),
                )
                desired.append(internal)
    for i in desired:
        name = i["name"].split(".")[0]
        if name + ".server" in existing or p["intent"] != "install":
            continue
        if not any(overlap(i, other) for other in active):
            continue
        # The module adapters identify listeners of their own earlier installations.
        if name in ACCOUNTS and (existing.get("has_role." + name) or existing.get("standalone." + name)):
            continue
        if name in ACCOUNTS and any(
            a.get("settings", {}).get(k)
            for a in p["actions"]
            for k in ("migrateStandalone", "adoptExisting")
        ):
            continue
        free = next(
            (
                x
                for x in range(i["port"] + 1, 65536)
                if not any(overlap(dict(i, port=x), o) for o in active + desired)
            ),
            None,
        )
        raise ValueError(
            f"{i['name']} • Anschluss {i['port']} belegt. Andere Portauswahl prüfen"
            + (f", beispielsweise {free}." if free else ".")
        )
