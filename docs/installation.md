# KienzleDoku installieren

[Übersicht](../README.md) · [Windows](#windows) · [macOS](#macos) · [Linux](#linux) · [Updates und Entfernung](#aktualisieren-und-deinstallieren)

Wählen Sie unter [Download und Installation](../README.md#download-und-installation) das Paket für Ihr Betriebssystem. Prüfen Sie vor dem Öffnen Herkunft, Version und SHA-256-Prüfsumme. Sichern Sie vor einem Update die bisherige Konfiguration. Systemkomponenten, Laufzeiten und Modelle können beim Einrichten Internetzugang erfordern.

**KienzleDoku 2.2.3 für Windows, Linux und macOS** enthält die Modulverwaltung und Connect 2.2.0. Aktualisieren Sie den Commander und alle Record-Arbeitsplätze zusammen. Aktivieren Sie die Sozialanamnese erst, wenn alle beteiligten Komponenten das Feld unterstützen.

[Installationspakete für alle Plattformen](https://github.com/thomaskien/kienzledoku/releases/tag/v2.2.3) · [SHA-256-Prüfsummen](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/SHA256SUMS)

## Was braucht dieser Rechner?

Die Tabelle hilft bei der Modulauswahl unter Linux, Windows und macOS. Auf dem Mac können Sie als Server den Commander einrichten. Für zentrale Fachmodule verwenden Sie dort die Adresse des jeweiligen Praxisdienstes.

| Einsatzort | Auswahl im Installer |
| --- | --- |
| Arztzimmer mit bereits vorhandenem KI-Server | Arbeitsplatz mit Connect und Record. |
| Anmeldung mit zentraler Datenpflege und SumUp | Arbeitsplatz mit Connect und den beiden Serververbindungen. |
| Praxisserver für OCR und Befundwand | Nur die beiden Serverdienste mit Connect. |
| Rechner für die KI-Verarbeitung | Commander mit passenden Modellen. |
| Arbeitsplatz, auf dem zugleich ein Dienst läuft | Arbeitsplatz und Server, jeweils mit den benötigten Modulen. |

Für T2med benötigen Sie die FHIR-Adresse und den CDN-Port. Für jedes Servermodul brauchen Sie die HTTPS-Adresse mit Port. Beachten Sie bei der [Datenpflege](#datenpflege-einrichten-oder-aktualisieren) die Reihenfolge der Updates. Für Record benötigen Sie außerdem ein Mikrofon und die Commander-Adresse. Bei aktiviertem Zugriffsschutz halten Sie den Commander-Token bereit.

Installieren Sie zuerst die noch fehlenden Dienste. Notieren Sie die vom Arbeitsplatz aus erreichbaren Adressen. Wenn Sie nur vorhandene Dienste nutzen, können Sie direkt mit dem Arbeitsplatz beginnen. Wählen Sie den Commander für die lokale KI-Verarbeitung. Prüfen Sie beim kombinierten Betrieb die [beiden Rollen in Connect](connect.md#welche-häkchen-brauche-ich).

## Windows

[Setup für Windows 2.2.3](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/kienzledoku-2.2.3-windows-x64-setup.exe) · [Windows-Anleitung](../windows/README.md)

[Unter Windows installieren](https://www.youtube.com/watch?v=RlPRxwvj6ks)
· [GPU-Unlock unter Windows](https://www.youtube.com/watch?v=k0Zndclce9A)

### Windows 2.2.3

**Arbeitsplatz.** Windows 10 oder 11 x64. Für Record benötigen Sie ein Mikrofon. Das Setup enthält Python und die Audio-Laufzeit. Fehlende WebView2- oder Visual-C++-Laufzeiten richtet es bei Bedarf ein. Ein reiner Arbeitsplatz benötigt weder WSL2 noch eine lokale KI-Grafikkarte.

**Server.** Für lokale Dienste benötigen Sie aktivierte CPU-Virtualisierung, ein lokales beschreibbares Laufwerk, Administratorrechte und WSL2. Lokale Fachmodule setzen Windows 11 ab 22H2 mit aktuellem WSL2 und gespiegeltem Netzwerk voraus. Für einen eigenen Commander benötigen Sie außerdem eine geeignete NVIDIA-GPU ab 4 GiB Grafikspeicher und ausreichend Arbeitsspeicher für Windows und die gewählten Modelle.

1. Starten Sie das Setup im normalen Windows-Konto des Arbeitsplatzes. Wählen Sie **Arbeitsplatz**, **Praxisserver**, **KI-Server** oder eine Kombination und prüfen Sie die vorausgewählten Module.
2. Wählen Sie für lokale Dienste die IPv4-Adresse im Praxisnetz. Tragen Sie für entfernte Dienste deren HTTPS-Adressen ein. Bei T2med genügt der Servername oder die IP-Adresse. Prüfen Sie die ergänzte FHIR-Adresse und den CDN-Port.
3. Wählen Sie **FHIR und CDN prüfen** und gleichen Sie die [Zertifikate](connect.md#zertifikate-prüfen-und-erneuern) ab. Ein reiner Commander benötigt keine T2med-Verbindung.
4. Wählen Sie bei einem eigenen Commander Modelle und Dokumentationsfelder. Prüfen Sie die Zusammenfassung, wählen Sie **Installieren** und bestätigen Sie die administrativen Schritte. Nach einem erforderlichen Neustart öffnen Sie dieselbe Setup-Datei und wählen **Letzte Auswahl wiederaufnehmen**.
5. Öffnen Sie am Arbeitsplatz **KienzleDoku Connect** über das Startmenü. Die Modulverwaltung finden Sie dort ebenfalls. Fahren Sie mit der [Funktionsprüfung](#funktion-prüfen) fort.

**Neue Modelldownloads.** Standardmäßig behält der Installer die neuen Dateien auch unter `C:\kienzledoku\Modelle` oder auf dem gewählten Laufwerk. Das beschleunigt eine spätere Neuinstallation und benötigt zusätzlichen Speicherplatz. Bei einem Update bleibt die bisherige Auswahl erhalten. Mit „Nur in WSL behalten“ entfernt der Installer die neuen Windows-Kopien nach erfolgreicher Prüfung in WSL.

**Abbruch bei der Abschlussprüfung.** Wenn das bisherige Setup bei „Prüfe langen Kontext und Rückkehr zur ASR“ abgebrochen ist, starten Sie 2.2.3 mit der bisherigen Auswahl. Die normale Audioprüfung kann aktiviert bleiben. Eine Serverbereinigung ist dafür unnötig. Über **Diagnose speichern …** wählen Sie das Ziel für das ZIP. Prüfen Sie in `Protokolle.json`, welche Protokolle enthalten sind.

**Serverbereitschaft prüfen.** Der Dienst `KienzleDoku` startet beim Hochfahren unter dem lokalen Konto `KDService`. **Wird ausgeführt** zeigt den laufenden Dienstprozess. Erst `Ready=true` in `Logs\service.json` bestätigt die Bereitschaft der ausgewählten Dienste. Prüfen Sie bei Fehlern `Logs\installation.log` und `Logs\service.log` im Installationsordner, standardmäßig `C:\kienzledoku`.

**Update aus einer früheren Version.** Lassen Sie die vorhandene WSL-Installation und die Firewallregeln bestehen. Bei LAN-Freigabe hört der Commander auf Windows 11 ab Build 22621 direkt in WSL auf localhost und der ausgewählten IPv4-Adresse. Prüfen Sie die Verbindung auf TCP 8185 auch von einem zweiten Arbeitsplatz.

Das Setup und die Windows-Helfer sind ohne Authenticode-Signatur. Bei einer Sperre den Schutzverlauf von Windows prüfen.

## macOS

Die folgenden Schritte gelten für die beiden **DMGs der Version 2.2.3**.

| Was soll dieser Mac tun? | Paket und Voraussetzungen |
| --- | --- |
| Gespräche aufnehmen und einen vorhandenen Commander verwenden | [Universal-Client](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/KienzleDoku-2.2.3-macOS-Universal-nur-Client.dmg) für Intel und Apple Silicon. Sie benötigen ein Mikrofon und die Adresse Ihres Commanders. |
| Die KI-Modelle lokal ausführen | [Client und Commander](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/KienzleDoku-2.2.3-macOS-Apple-Silicon-mit-Serverkomponente.dmg) für Apple Silicon, macOS 14 oder neuer und mindestens 16 GB gemeinsamen Arbeitsspeicher. Größere Modelle benötigen mehr Speicher. Die Client-App ist ebenfalls enthalten. |

### Python 3.12 installieren

Für Record, Diktat, SMS und die lokale Befundwand benötigen Sie ein **extern installiertes CPython 3.12** für den Prozessor des Mac. Lassen Sie Python installiert, solange Sie diese Programme verwenden.

- **Mit Homebrew** installieren Sie die gepflegte 3.12-Reihe im Terminal mit `brew install python@3.12`. Eine vorhandene Homebrew-Installation dieser Version aktualisieren Sie mit `brew upgrade python@3.12`. [Homebrew-Formel](https://formulae.brew.sh/formula/python@3.12)
- **Mit grafischem Installer** wählen Sie auf [Python.org](https://www.python.org/downloads/macos/) eine passende 3.12-Installation für Ihren Mac. Prüfen Sie vorab, welchen Stand der Installer enthält.

### Commander auf Apple Silicon einrichten

Im Paket mit Serverkomponente über „Einrichten oder entfernen …“ den Commander-Assistenten öffnen. Die Dienste und Modelle wählen. Für einen reinen KI-Server genügt der Commander-Assistent. Bei Bedarf die LAN-Adresse freigeben und die Verbindung mit einem Token schützen.

### Wenn macOS den ersten Start blockiert

Die Apps sind lokal signiert. Eine Apple-Notarisierung liegt für diese Ausgabe nicht vor. Haben Sie die App aus diesem Release geladen und ihre Prüfsumme bestätigt, versuchen Sie, die betreffende App zu öffnen. Bei einer Warnung zum nicht verifizierten Entwickler können Sie sie unter **Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen** einzeln freigeben. Für Client und Commander kann macOS jeweils eine eigene Bestätigung verlangen. Bei erlaubtem Schreibtischzugriff liegen technische Einrichtungsprotokolle auf dem Schreibtisch. [Apple-Anleitung zur App-Freigabe](https://support.apple.com/de-de/102445)

### Arbeitsplatz einrichten

[Mac-Anleitung](macos-2.2.3.txt)

Dieses DMG erkennen Sie an **KienzleDoku Installer.app**. Record, Diktat, SMS und die lokale Befundwand benötigen [CPython 3.12](#python-312-installieren). Für reine Serververbindungen zu OCR, Befundwand, SumUp oder Datenpflege genügt Connect mit einem Browser.

1. Öffnen Sie **KienzleDoku Installer.app** direkt im DMG mit einem Administratorkonto. Der Assistent kopiert die gewählten Apps selbst nach **Programme**.
2. Wählen Sie für Record und Connect **Lokal einrichten**. Für ein entferntes Modul wählen Sie **Server verwenden** und geben die HTTPS-Adresse mit Port an. **Beibehalten** lässt die bisherige Einrichtung unverändert. Für einen eigenen Commander öffnen Sie im Paket mit Serverkomponente **Einrichten oder entfernen …**.
3. Tragen Sie den T2med-Server ein. Prüfen Sie FHIR-Adresse, CDN-Port und die [Zertifikate](connect.md#zertifikate-prüfen-und-erneuern). Kontrollieren Sie den Plan vor der Bestätigung.
4. Bestätigen Sie bei Bedarf die Zuordnung von `kienzledoku://` zu **KienzleDoku Connect.app**. Öffnen Sie **KienzleDoku record.app** zum [Probediktat](bedienung.md#probediktat-ohne-t2med). Kontrollieren Sie bei mehreren Benutzerkonten die Zuordnung und die Record-Einstellungen in jedem Konto.

![Mac-Installer 2.1.5 mit lokaler Einrichtung für Connect und Record und Serververbindung für OCR](images/modulverwaltung-macos.png)

**Zusätzliche Voraussetzungen je nach Auswahl**

- Die lokale **Befundwand** benötigt Poppler, etwa über `brew install poppler`.
- Die lokale **OCR** benötigt Apple Silicon und Homebrew unter `/opt/homebrew`. Installieren Sie die Werkzeuge mit `brew install python@3.13 poppler ocrmypdf tesseract-lang qpdf unpaper`. Für einen reinen Lesetest entfernen Sie bei der Neueinrichtung das Häkchen für den Schreibbetrieb.
- **SMS** benötigt bei lokalem Versand zusätzlich PHP ab 8.1 mit curl, OpenSSL, mbstring, SimpleXML und PDO-SQLite. Konfigurieren Sie den Versandweg in SMS.
- **Diktat** verwendet die Record-Laufzeit. Prüfen Sie Mikrofonzugriff, Bedienungshilfen und Tastenkürzel.

### Mac aktualisieren oder deinstallieren

Beim Wechsel auf die separate Record-App sichert der Installer die ersetzte `KienzleDoku.app` im Papierkorb. Öffnen Sie für spätere Änderungen den Installer im DMG erneut. **Deaktivieren** erhält die Einstellungen. **Entfernen** löscht die lokale Zuordnung und gegebenenfalls die lokale App. Ein entfernter Serverdienst läuft weiter.

### RAM-Planung auf Apple Silicon

Der Assistent berücksichtigt, welche Modelle in der speicherintensivsten Phase gleichzeitig geladen sind. Für macOS, weitere Programme und freie Reserve rechnet er mit 8 GiB. Ein weiteres heruntergeladenes Modell belegt erst beim Laden Arbeitsspeicher. Beachten Sie die Hinweise zur gewählten Kombination und testen Sie bei knappen Reserven zunächst den seriellen Betrieb.

## Linux

Die Anleitung für **Linux 2.2.3** gilt für **Ubuntu 24.04 oder 26.04 LTS auf x86_64**. Für einen Arbeitsplatz oder eine kombinierte Installation öffnen Sie das Terminal als angemeldeter Desktopbenutzer. Der Installer fordert bei Systemschritten `sudo` an. Bei einem reinen Server ist der Start als root möglich.

Für den lokalen Commander planen Sie mindestens 20 GiB RAM, eine unterstützte NVIDIA-GPU ab Turing mit mindestens 4 GiB Grafikspeicher, einen geeigneten Treiber und Speicherplatz für die gewählten Modelle ein. Für einen Arbeitsplatz mit entfernten Diensten entfällt die lokale KI-Einrichtung.

### Server mit einem kurzen Aufruf installieren

Für einen **KI-Server mit Commander** können Sie den Starter verwenden. Als root lässt sich der Starter ausschließlich mit `--components server` aufrufen. Er sucht das neueste regulär veröffentlichte Linux-Paket und prüft das Archiv mit der Prüfsummendatei aus demselben Release. Für eine bestimmte Version oder die Auswahl einzelner Fachdienste verwenden Sie das [heruntergeladene Paket](#bereits-heruntergeladenes-paket).

```bash
wget -O install_linux.sh https://kienzledoku.de/install_linux.sh && \
bash install_linux.sh --components server
```

### Client mit einem kurzen Aufruf installieren

Am Arbeitsplatz mit Desktop-Sitzung und Mikrofon als angemeldeter Benutzer ausführen:

```bash
wget -O install_linux.sh https://kienzledoku.de/install_linux.sh && \
bash install_linux.sh --components client
```

Dieser Aufruf wählt Record für einen vorhandenen Commander. Mit `--components both` richten Sie beides auf einem Desktop-Rechner ein.

### Bereits heruntergeladenes Paket

Laden Sie [Linux 2.2.3](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/kienzledoku-2.2.3-linux-x86_64.tar.gz) und die [zugehörige Prüfsummendatei](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/kienzledoku-2.2.3-linux-x86_64.tar.gz.sha256) in denselben Ordner. Öffnen Sie dort ein Terminal. Die folgenden Befehle halten bei einer abweichenden Prüfsumme oder einem fehlgeschlagenen Selbsttest an.

```bash
sha256sum -c kienzledoku-2.2.3-linux-x86_64.tar.gz.sha256 &&
tar -xzf kienzledoku-2.2.3-linux-x86_64.tar.gz &&
cd kienzledoku-2.2.3-linux-x86_64 &&
./install_linux.sh --self-test &&
./install_linux.sh
```

1. Wählen Sie **Module installieren oder ergänzen**. **Praxisserver** schlägt OCR, Datenpflege, Befundwand und SumUp vor. **KI-Server** wählt Commander mit KienzleBench. Für einen Arbeitsplatz wählen Sie die benötigten Programme und Verbindungen.
2. Ändern Sie die Vorauswahl mit Pfeiltasten und Leertaste oder geben Sie die Nummern durch Kommas getrennt ein. **Enter übernimmt den angezeigten Vorschlag.** Mit `Z` gehen Sie zurück, mit `?` öffnen Sie die Hilfe.
3. Prüfen Sie für Dienste die vorgeschlagene IPv4-Adresse und bei der Befundwand die erlaubten Praxisnetze. Unter **Erweitert** können Sie Ports ändern. Geben Sie für T2med den Servernamen oder die IP-Adresse an. Prüfen Sie FHIR und CDN und gleichen Sie vor einer Freigabe die [Fingerabdrücke](connect.md#zertifikate-prüfen-und-erneuern) unabhängig ab.
4. Prüfen Sie den Plan. Wählen Sie zum Ändern die betroffene Zeile. Bestätigen Sie erst danach die Installation. Bei verdeckten Eingaben bleibt das Terminal auch beim Einfügen leer.
5. Lesen Sie den Abschlussbericht und prüfen Sie die offenen Schritte. Mit `kienzledoku-verwalten --status` sehen Sie den Stand. Für die [Verwaltung ohne Desktop](technik.md#grafische-verwaltung-auf-linux-ohne-desktop) gibt es eine lokale SSH-Weiterleitung.

**Befundwand 1.6.4** nutzt eine eigene Apache-Instanz auf HTTPS-Port `8445`. Andere Webserver können 80 und 443 weiter verwenden. Der interne Dienst auf `127.0.0.1:18765` ist kein Verbindungsziel für Arbeitsplätze. Bei einer vorhandenen Befundwand wählen Sie **Auswahl aktualisieren**. Lassen Sie eine noch aktive alte Befundwand-Konfiguration im System-Apache vor dem Wechsel prüfen. Nach einer vollständig zurückgenommenen Erstinstallation wählen Sie **Module installieren oder ergänzen**.

[Linux-Anleitung für 2.2.3](linux-2.2.3.md). Die automatisierten Prüfungen ersetzen keinen vollständigen Installationstest unter Ubuntu mit systemd. Prüfen Sie die Einrichtung vor dem Praxiseinsatz mit Testdaten.

### Weitere Komponentenauswahl

Im entpackten Paket zeigt `./install_linux.sh --list-modules` die Module an. Diese drei Beispiele prüfen jeweils nur den Plan.

```bash
./install_linux.sh --modules befundwand --plan
./install_linux.sh --services ocr,befundwand --plan
./install_linux.sh --suite examples/empfang.json --plan
```

Für einen Server mit ausschließlich OCR und Befundwand wählen Sie die Dienste einzeln. Die bisherige Option `--components server` wählt den Commander. Passen Sie vor einer tatsächlichen Installation aus einer Beispieldatei die Adressen und Kennungen in einer eigenen Kopie an.

### Datenpflege 1.0.2

**Nur für ältere Installationen mit Connect 2.1.** Der Linux-Server stellt die Datei `datenpflege.key` je Arbeitsplatz unter `/root/datenpflege-arbeitsplaetze/<kennung>/` bereit. Übertragen Sie nur die passende Datei geschützt zum Arbeitsplatz. Setzen Sie die Dateirechte auf `0600` und wählen Sie die Datei im Installer aus. Der Arbeitsplatzschlüssel bleibt auf dem Rechner. Auf das iPad gehört bei Bedarf das öffentliche CA-Zertifikat. [iPads einrichten](connect.md#ipads-zuordnen-und-koppeln)

### Ubuntu 26.04 und Betriebssystem-Upgrades

Der Installer verwendet auf Ubuntu 26.04 eine eigene Python-3.12-Laufzeit. Lassen Sie das System-Python unverändert. Führen Sie nach einem Betriebssystem-Upgrade den Installer erneut aus, damit er die Laufzeitumgebungen und die nativen Programme prüfen kann.

## Modelle und Verbindungen

Halten Sie für geschützte Modelle einen [Hugging-Face-Token](#hugging-face-token-einrichten) bereit. Wählen Sie für einen eigenen Commander die Spracherkennung, gegebenenfalls die Sprechertrennung und die Modelle für die Dokumentation. Ordnen Sie die gewünschten Modelle den Stufen **Basis**, **Gründlich** und **Sehr gründlich** zu. Prüfen Sie auch die Dokumentationsfelder und den Prompt. Die Adresse des Commanders tragen Sie in **Record** ein, beispielsweise `http://praxisserver.invalid:8185`.

Für Dokumentation und Sprechertrennung können Sie jeweils einen weiteren Commander mit eigener Adresse und gegebenenfalls eigenem Zugang eintragen. Erfolgt die Sprechertrennung auf einem zweiten Rechner, erhält er das Audio einschließlich der Pausen. Dafür stehen die Rollen **Nur Sprechertrennung** und **Dokumentation und Sprechertrennung** zur Wahl. Im [Überblick zum Modellbetrieb](technik.md#modellbetrieb) finden Sie die Unterschiede zwischen serieller Verarbeitung und gleichzeitig geladenen Modellen.

**Bei 4 GiB Grafikspeicher** kommen beispielsweise **Gemma 4 E2B QAT Q4_0** oder **Qwen3.5 4B Q4** zusammen mit **Whisper Large v3 Turbo · 8 Bit**, verschärft serieller Verarbeitung und serieller Sprechertrennung infrage. Andere Programme benötigen ebenfalls Grafikspeicher. Prüfen Sie die gewählte Kombination mit dem [VRAM-Rechner](https://kienzledoku.de/benchmarks.html#vram) und einem Probediktat. Eine auswählbare Kombination kann die verfügbare Speichermenge übersteigen.

## Datenpflege einrichten oder aktualisieren

**Bei Nutzung der Datenpflege zuerst den Server auf 1.1.1 aktualisieren**, danach die Arbeitsplätze auf Connect 2.2.0. Bei einer Neueinrichtung ist die IP-Beschränkung der iPad-Verwaltung ausgeschaltet. Ohne Beschränkung kann jeder Rechner mit Zugriff auf den Dienst ohne Verwaltungs-PIN iPads für die gesamte Praxis hinzufügen oder löschen. Bestehende Beschränkungen bleiben beim Update voreingestellt.

In Connect die HTTPS-Adresse des Datenpflege-Servers eintragen. Der Standardport ist 8444. Die Vertrauenskette oder den geprüften Zertifikatsfingerabdruck verwenden. Unter Geräte das iPad hinzufügen, mit dem einmaligen Code koppeln und das Standardgerät am Arbeitsplatz auswählen. Die Verwaltungsfreigabe am Server bei Bedarf auf die IP-Adressen oder Netze der vorgesehenen Arbeitsplätze beschränken.

[iPads mit Connect 2.2 koppeln und verwalten](connect.md#connect-22-mit-datenpflege-11)

## Hugging-Face-Token einrichten

Für den Download geschützter Modelle wie **pyannote Community-1** benötigt der KI-Server eine Freigabe und einen Lesetoken. An Arbeitsplätzen mit bestehendem Commander entfällt dieser Schritt.

1. Melden Sie sich bei [Hugging Face](https://huggingface.co/join) an. Öffnen Sie die [Modellseite von pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1), lesen und akzeptieren Sie die Bedingungen und warten Sie die Freigabe ab.
2. Erzeugen Sie unter [Settings → Access Tokens](https://huggingface.co/settings/tokens) im selben Konto einen Token mit Leserechten für das Modell.
3. Fügen Sie den Token im Commander-Assistenten in das dafür vorgesehene Feld ein. Im Linux-Installer bleibt die Eingabe unsichtbar. Bestätigen Sie mit Enter.
4. Scheitert der Download, prüfen Sie zuerst, ob dasselbe Konto das Modell öffnen kann. Kontrollieren Sie anschließend die Leserechte und die vollständige Eingabe. [Hilfe zu Modellfreigaben](https://huggingface.co/docs/hub/models-gated)

Behandeln Sie den Token wie ein Passwort. Der Hugging-Face-Token dient dem Modelldownload. Der optionale Commander-Zugang dient der Verbindung von Record mit dem KI-Server.

## Funktion prüfen

**Für 1.9.2** beginnen Sie mit dem [Probediktat](bedienung.md#probediktat-ohne-t2med) und prüfen danach den [Record-Knopf](t2med.md#record) mit einer Testakte. Für Installationen mit Modulverwaltung gehen Sie wie folgt vor.

1. Öffnen Sie [Connect](connect.md) auf dem betroffenen Rechner. Prüfen Sie T2med, CDN und die gewählten Module. Speichern Sie die Einstellungen.
2. Wenn Sie Record einsetzen, prüfen Sie Mikrofon und Commander mit einem [Probediktat](bedienung.md#probediktat-ohne-t2med).
3. [Aktivieren Sie KienzleDoku in T2med](../README.md#t2med-einrichten-und-verwenden) und richten Sie die [gewünschten Knöpfe](t2med.md) ein. Öffnen Sie nacheinander jede gewählte Funktion mit einer Testakte. Prüfen Sie die angezeigte Person und bei Datenpflege das ausgewählte Gerät.
4. Testen Sie SMS und Zahlungen ausschließlich mit simulierten Gegenstellen. Bei OCR ist das Schreiben mit Einzelbestätigung bei einer Neuinstallation voreingestellt. Beenden Sie einen Lesetest vor der Übernahme.
5. Prüfen Sie bei einem zentralen Dienst nach dem Neustart auch den Zugriff von einem zweiten Arbeitsplatz.

## Aktualisieren und deinstallieren

Schließen Sie offene Aufnahmen und laufende Modulvorgänge ab. Sichern Sie vor der Umstellung die Systemkonfiguration, die benutzerbezogenen Einstellungen und separat aufbewahrte Zugangsdaten. Vergleichen Sie vor der Bestätigung die übernommenen Adressen, Ports, Zertifikatspfade und Module.

**Umstieg von Connect 2.0.x.** Stellen Sie alle Programme und Dienste, die dieselbe Systemdatei benutzen, gemeinsam auf Connect 2.1 um, bevor Sie getrennte Rollen speichern. Ältere Connect-Versionen können diese Einträge nicht lesen. [Umstieg und Rückkehr](technik.md#umstieg-von-connect-20)

### Windows-Server und Arbeitsplatz aktualisieren

Zum Aktualisieren öffnen Sie das Setup und prüfen die übernommenen Einstellungen.

**Windows 2.2.3.** Beim Wechsel von 1.x das bisherige Konto und den bisherigen Installationspfad verwenden. Planen Sie Platz für die Kopie der WSL-Festplatte ein. Starten Sie den alten und neuen Server niemals gleichzeitig.

Für eine bewusst leere Neueinrichtung gibt es die getrennte Funktion [Server bereinigen und neu installieren](../windows/README.md#server-bereinigen-und-leer-neu-installieren). Sie benötigt eine vorherige Sicherung und Platz für eine weitere WSL-Installation.

Beim Entfernen der Serverkomponente über Setup oder Startmenü wird der Dienst in 2.2.3 angehalten und deaktiviert. Daten, Modelle und WSL-Registrierung bleiben erhalten. Der Arbeitsplatz-Deinstaller entfernt Record. Gemeinsam genutzte Programme und weitere Module bleiben bestehen.

### Mac-Module verwalten

[Mac aktualisieren oder deinstallieren](#mac-aktualisieren-oder-deinstallieren)

### Linux-Module verwalten

`kienzledoku-verwalten` öffnen und die betroffene Arbeitsplatz- oder Dienstrolle auswählen. Deaktivieren sperrt die Freigabe. Entfernen Sie Connect erst, wenn keine abhängigen Module mehr darauf zugreifen.

Unter Linux die Vorgangskennung aufbewahren. Mit `./install_linux.sh --rollback VORGANG` aus demselben Paket lassen sich gesicherte Moduländerungen, die Connect-Konfiguration und die Desktop-Zuordnung zurücknehmen. Ersetzen Sie `VORGANG` durch die angezeigte Kennung. Die Rücknahme umfasst weder einzelne Akteneinträge noch Zahlungen, Systempakete, Modelle oder eigenständige Installationsschritte von Commander, Diktat und KienzleBench.

[Connect einrichten](connect.md) · [Technik und Fehlerhilfe](technik.md) · [Zurück zur Übersicht](../README.md)
