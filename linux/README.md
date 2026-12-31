# KienzleDoku 2.2.3 für Linux

Lokales Testpaket für Ubuntu 24.04 und 26.04, jeweils x86_64. Alle KienzleDoku-Programme liegen bei. Ubuntu-Pakete, Python-Laufzeiten und ausgewählte KI-Modelle können beim Einrichten Internetzugang benötigen. Die vorige Installation und die Konfiguration vor dem Praxistest sichern.

## Schnellstart

Die Prüfsummendatei neben das Archiv legen und die veröffentlichte bzw. separat erhaltene Prüfsumme vergleichen.

```bash
sha256sum -c kienzledoku-2.2.3-linux-x86_64.tar.gz.sha256
tar -xzf kienzledoku-2.2.3-linux-x86_64.tar.gz
cd kienzledoku-2.2.3-linux-x86_64
./install_linux.sh --self-test
./install_linux.sh
```

Auf einem Arbeitsplatz und bei kombinierter Nutzung das Terminal als angemeldeter Desktopbenutzer öffnen. Der Installer fordert für die Systemschritte sudo an. Einen reinen Server kann root direkt einrichten. Für eine kombinierte Installation das Paket an einem für den Benutzer lesbaren Ort entpacken.

## Version 2.2.3

Installer, Record und Commander tragen die Versionsnummer 2.2.3. Der Linux-Funktionsumfang und die mitgelieferten Module entsprechen der Version 2.2.0.

## Änderungen in 2.2.0

- **Sozialanamnese** ist unter „Commander · Dokumentation“ auswählbar und standardmäßig ausgeschaltet. Bestehende Feldauswahlen bleiben erhalten. Im strukturierten Modus übergibt Record ein ausgefülltes Feld mit dem T2med-Kürzel `SOZ`. Das Kürzel `SON` gehört weiterhin zur Sonografie. Im Einzelblock gilt das gewählte gemeinsame Kürzel.
- **Dosierungsvorschläge** erscheinen während der Aufnahme in Record. Zum Übernehmen den Vorschlag anklicken oder über den Stift eine eigene Formulierung eintragen. Bestätigte Änderungen erscheinen grün und lassen sich rückgängig machen. Ohne Auswahl bleibt der erkannte Wortlaut erhalten. Vor der Übernahme in T2med die Dokumentation prüfen.
- **Whisper-Vorlauf** lässt sich auf dem Commander mit Whisper für alle verbundenen Arbeitsplätze einstellen. Für Deutsch stehen 0,7, 2, 4, 6 und 8 Sekunden zur Wahl. Voreingestellt sind 4 Sekunden. Bei mehrsprachigen Aufnahmen oder einem älteren Commander ohne diese Einstellung gelten 0,7 Sekunden.
- **OCR 4.1.2** lässt die gesamte Prüfliste scrollen. Die Schaltfläche „Übernehmen“ bleibt oben rechts sichtbar.
- **Datenpflege 1.1.1** vereinfacht das Bearbeiten von Telefonnummern und E-Mail-Adressen. Die primäre Nummer steht in T2med an erster Stelle. Gelöschte Kontakte lassen sich bis zum nächsten Schritt zurückholen. Die optionale IP-Beschränkung bleibt erhalten.

### Update von Record und Commander

Für den neuen Vorlauf und die lokale Korrektur beide Komponenten aktualisieren. Bei getrennten Servern legt der Whisper-Server den Vorlauf fest. „Sozialanamnese“ erst aktivieren, wenn die beteiligten Commander und Record-Arbeitsplätze das Feld unterstützen. Ältere Versionen können die neue Feldliste ablehnen.

Record sendet den fertigen Gesprächstext an den Commander. Die Standardvorlagen für Deutsch und mehrsprachige Gespräche enthalten keine automatische Dosierungsregel mehr. Das Update erkennt die bisherigen unveränderten Vorlagen. Eigene Praxisvorlagen bleiben erhalten. Falls diese noch Anweisungen zur automatischen Korrektur enthalten, die Texte im Commander prüfen.

## Änderungen in 2.1.5

Der Linux-Installer, Record und Commander tragen jetzt die Versionsnummer 2.1.5. Der Funktionsumfang und die Versionen der separat gebündelten Module bleiben gegenüber Linux 2.1.4 unverändert.

## Änderungen in 2.1.4

- Die IP-Beschränkung der iPad-Verwaltung ist jetzt optional und bei einer Neueinrichtung ausgeschaltet. Nur bei „Ja“ fragt der Assistent nach IP-Adressen oder Netzen.
- Beim Update bleibt die bisherige Auswahl voreingestellt. Wer die frühere Beschränkung auf den Server aufheben möchte, wählt bei „Datenpflege · Server“ ausdrücklich **Nein** und bestätigt den Plan.
- Ohne Beschränkung können alle Rechner mit Zugriff auf den Datenpflege-Dienst ohne PIN iPads für die gesamte Praxis hinzufügen oder löschen. HTTPS und die T2med-Prüfung beim Patientenstart bleiben unverändert.

## Änderungen in 2.1.3

- **Zuerst den Datenpflege-Server auf 1.1.0 aktualisieren.** Erst danach die Arbeitsplätze auf Connect 2.2.0 umstellen. Die iPads werden gemeinsam auf dem Server verwaltet. Das Standardgerät wird lokal gewählt.
- Bei bekannten Einzelinstallationen von Datenpflege und SumUp bietet der Installer die Übernahme an. Bei unbekannten Dateien bleibt der Bestand geschützt.
- Für Server eine feste IP verwenden oder die Adresse im Router dauerhaft reservieren. Ein Wechsel kann ein neues Serverzertifikat erfordern.

## Änderungen in 2.1.1

Befundwand 1.6.4 verwendet eine eigene Apache-Instanz. Der Dienst `kienzledoku-befundwand-apache.service` öffnet nur die konfigurierte HTTPS-Adresse, standardmäßig auf Port 8445. Der interne Dienst verwendet weiterhin `127.0.0.1:18765`. Nginx oder ein anderer Webserver kann die Ports 80 und 443 weiter nutzen. Die Statusanzeige prüft beide Befundwand-Dienste.

Bei einer vorhandenen Befundwand „Auswahl aktualisieren“ wählen. Eine noch aktivierte alte Befundwand-Konfiguration unter `/etc/apache2/sites-enabled/kienzledoku-befundwand.conf` muss vor der Umstellung gesondert geprüft werden. Der Installer ändert keine fremden Webserver. Nach einer vollständig zurückgenommenen Erstinstallation die Befundwand über „Module installieren oder ergänzen“ auswählen. Die Komponente Commander kann dabei abgewählt bleiben.

## Einrichten mit 2.2.3

1. Im Startbildschirm die erkannten Module, Adressen und möglichen Portkonflikte prüfen. „Module installieren oder ergänzen“ wählen. „Praxisserver“ schlägt OCR, Datenpflege, Befundwand und SumUp vor. Ist Commander bereits eingerichtet, kann man auf diesem Weg die Fachmodule ergänzen, ohne die KI neu einzurichten. „KI-Server“ schlägt nur Commander mit KienzleBench vor.
2. Die Auswahl mit den Pfeiltasten und der Leertaste anpassen oder Nummern mit Komma trennen. Enter übernimmt den angezeigten Vorschlag. Im Auswahlmenü bricht 0 ab. Z geht im Assistenten zurück und ? zeigt Hilfe. Die Rücktaste funktioniert auch über SSH. Bei der GPU-Auswahl bezeichnet die Nummer vor dem Eintrag die Menüzeile. GPU 0 ist eine gültige Karte.
3. Bei eigenen Diensten die erkannte IPv4-Adresse und bei der Befundwand die erlaubten Praxisnetze prüfen. Bei mehreren Netzwerkkarten das Praxisnetz wählen. Vorhandene Dienstadressen haben Vorrang. Unter „Erweitert“ lassen sich Adressen und Ports einzeln ändern. Auch am selben Rechner die erreichbare HTTPS-Adresse des Dienstes verwenden.
4. Bei einer Verbindung mit T2med den Hostnamen oder die IP eingeben. Vorgesehen sind Port 16567 für FHIR und 16570 für das CDN. Vor jeder Freigabe den angezeigten SHA-256-Fingerabdruck über einen unabhängigen Weg mit der Administration abgleichen. Nur wenn beide Dienste dasselbe Zertifikat ausliefern, ist eine gemeinsame Freigabe möglich. Ein geänderter Pin braucht eine neue Bestätigung. Bei Zweifeln die vorhandenen Pins behalten. Die reguläre Zertifikatsprüfung bleibt aktiv und eine nicht vertrauenswürdige Verbindung gesperrt. Commander allein braucht diese Abfrage nicht.
5. Die Hinweise jedes Moduls beachten. Für SumUp stehen Simulation, ein echtes Terminal oder spätere Einrichtung zur Wahl. In der Übersicht die gewünschte Zeile zum Ändern aufrufen. Erst nach Prüfung des Plans mit Enter fortfahren. Weitere Rückfragen der einzelnen Module beachten. Schlüssel nur in den vorgesehenen verdeckten Feldern eingeben.
6. Den Abschlussbericht auf offene Schritte prüfen. Bei Bedarf Verbindungen testen, Connect öffnen oder den Bericht speichern. Auf dem Server kann die Administration später mit `sudo kienzleconnect --settings-headless` und einem SSH-Tunnel zum angegebenen lokalen Port arbeiten.

Ein exportiertes Profil überträgt die Modulauswahl und geeignete Grundeinstellungen. Schlüssel, Pins und Gerätezuordnungen bleiben auf dem jeweiligen Rechner. Nach einer unterbrochenen Einrichtung kann das gleiche Benutzerkonto einen lokalen Zwischenstand erneut prüfen. Dabei werden die ausgewählten Schritte erneut geplant. Geheimnisse, Zertifikatsfreigaben und die GPU-Auswahl bei Bedarf neu eingeben oder bestätigen. Bereits vorgenommene Systemänderungen vor einem neuen Versuch prüfen.

Der Start von Commander hinterlässt keine Python-Cachedateien mehr im geprüften Installerordner. Zum Ergänzen von Modulen die neue `install_linux.sh` erneut starten. Bei unerwarteten Paketdateien bricht die Integritätsprüfung weiterhin ab.

## Änderungen in 2.0.1

- Record schaltet über den Globus zwischen Deutsch und Mehrsprachig um. Für beide Modi lässt sich die VAD-Pause getrennt festlegen. Commander bietet dafür zwei bearbeitbare Prompts. Angepasste Vorlagen bleiben beim Update erhalten.
- [Commander Universal](docs/universal.md) bietet Modellliste, Chat und WAV-Transkription unter `/universal/v1`. Es gilt der gleiche Token wie für Record. Ohne Token können alle Geräte mit Netzwerkzugriff Aufträge senden.
- Record und Commander installieren KienzleBench 1.4 ohne Rückfrage. Auf einem kombinierten Rechner teilen sie sich das Programm. Beim Entfernen einer der beiden Komponenten bleibt es für die andere verfügbar.
- Connect fordert am Desktop beim Speichern der geschützten Systemkonfiguration und beim Freigeben oder Widerrufen eines Zertifikats eine Administratorbestätigung über `pkexec` an. Bei Abbruch bleibt die bisherige Datei erhalten. Ohne grafischen Berechtigungsdialog kann die Administration `sudo /usr/local/bin/kienzleconnect --settings-headless` verwenden. Die Rechte von `/etc/kienzledoku` unverändert lassen.
- Für SMS 2.1.2 prüft der Installer vor dem ersten Modulschritt GTK 4, WebKitGTK 6 und die benötigten Ubuntu-Pakete. Mit `--skip-packages` meldet er fehlende Pakete. Die Einrichtung öffnet sich über das Menü oder `/opt/kienzledoku-sms/kienzledoku-sms --settings`.

## Enthaltene Module

| Komponente | Version | Verwendung |
|---|---|---|
| Connect | 2.2.0 | Zentrale Konfiguration und alleinige Zuordnung für `kienzledoku://` |
| Record | 2.2.3 | Lokale Aufnahme im jeweiligen Benutzerkonto |
| Commander | 2.2.3 | Optionaler KI-Server, HTTP 8185 |
| OCR | 4.1.2 | HTTPS 8443, Schreibbetrieb ab Neuinstallation |
| Datenpflege | 1.1.1 | HTTPS 8444, Zuordnung und Kopplung der iPads |
| Befundwand | 1.6.4 | HTTPS 8445, interner Port 18765 oder lokaler Starter |
| SumUp | 1.5.2 | HTTPS 8446, vorhandene Ports beim Update beibehalten |
| SMS | 2.1.2 | Lokaler Linux-Starter, Einrichtung über das Anwendungsmenü |
| KienzleBench | 1.4 | Automatisch mit Record oder Commander, auch einzeln über `kienzlebench` |
| Diktat | 1.0.1 | Verwendet die Record-Laufzeit desselben Kontos |

Nur die Auswahl von Commander startet die KI-Einrichtung. Die GPU je Komponente, das Whisper-Modell, die LLMs und das Ladeverhalten bleiben wählbar. Vor der Auswahl die [VRAM-Berechnung](https://kienzledoku.de/benchmarks.html#vram) nutzen. Ein vorhandener externer Commander wird im Record-Dialog eingetragen. Das zugrundeliegende Linux-Serververzeichnis trägt aus historischen Gründen den Namen `server-windows/linux`.

**OCR speichert nach der fachlichen Bestätigung.** Neue Installationen starten mit `--apply`. Bei einem Update bleibt die bisherige Betriebsart erhalten. Zum Test nur eine synthetische Akte verwenden. Eine Auswahlplanung oder ein technischer Check löst keinen Akteneintrag aus.

Bei SumUp die Wahl zwischen Simulation und Live-Betrieb kontrollieren. Das Beispiel für den Praxisserver simuliert Zahlungen und FHIR-Aufrufe. Im Live-Betrieb die Zugangsdaten bei der verdeckten Abfrage eingeben. SMS verwendet ein eigenes GTK-4-Fenster mit WebKitGTK 6.0 und funktioniert auch ohne Record. Die Einrichtung öffnet sich im Standardbrowser, beispielsweise Firefox. PHP wird nur für seven.io und FRITZ!Box direkt benötigt. Für den Test einen simulierten Anbieter verwenden.

### Datenpflege einrichten oder aktualisieren

Nach dem Update auf 1.1.1 die Seite auf dem iPad einmal neu laden und die aktuelle Version prüfen.

1. Auf dem Server „Auswahl aktualisieren“ und „Datenpflege“ wählen. Bei einer Erstinstallation „Module installieren oder ergänzen“ verwenden. Die bekannte Einzelinstallation bei Bedarf nach Prüfung übernehmen. Das Modul erhält vorhandene Freigaben für Altclients, Gerätekopplungen und Dienstschlüssel. Bei unbekannten Altformaten die Sicherung behalten und das iPad bei der Neueinrichtung erneut koppeln. Eine geänderte Server-IP mit abweichendem Zertifikat vor der Übernahme separat klären.
2. „iPad-Verwaltung auf bestimmte IPs oder Netze beschränken?“ ist bei der Neueinrichtung mit **Nein** vorbelegt. Nur bei **Ja** die zugelassenen IPs oder Netze durch Kommas getrennt eingeben, etwa `10.1.1.5,10.1.2.0/24`. Der Server selbst bleibt zugelassen. Bei einem Update wird die bisherige Auswahl vorgeschlagen. Um eine frühere Beschränkung auf den Server aufzuheben, unter „Einstellungen ändern“ den Datenpflege-Server auswählen, die Frage mit **Nein** beantworten und den Plan bestätigen.
3. Am Arbeitsplatz ausschließlich die richtige HTTPS-Adresse eintragen, beispielsweise `https://10.1.1.3:8444`. Der reguläre Port 8445 gehört zur Befundwand. In Connect unter „Datenpflege“ das Zertifikat prüfen, bei Bedarf nach Abgleich auf dem Server freigeben und die Geräteliste öffnen. Alte Arbeitsplatzschlüssel bleiben unangetastet. Für Connect 2.2 ist keine Schlüsseldatei erforderlich.
4. Bei „Einrichtung offen“ in Connect ein iPad hinzufügen oder ein vorhandenes Gerät koppeln. Am iPad die öffentliche Praxis-CA installieren, volles Vertrauen aktivieren und die HTTPS-Adresse aufrufen. Den einmaligen Kopplungscode nutzen und am Arbeitsplatz das Standardgerät wählen. Vorhandene Zuordnungen zuerst prüfen. [Details zu Geräten und Altclients](docs/connect-datenpflege.md)

**Ohne IP-Beschränkung** kann jeder Rechner mit Zugriff auf den Datenpflege-Dienst ohne Verwaltungs-PIN iPads für die ganze Praxis hinzufügen oder löschen. Die optionale Beschränkung gilt nur für `/devices.php` und `/pairing.php`. Die Kopplungsseite am iPad bleibt erreichbar. HTTPS und die T2med-Prüfung beim Patientenstart bleiben unverändert.

In einer JSON-Auswahl ist `server.datenpflege.allowedNetworks` optional. Ohne das Feld bleibt eine vorhandene Einstellung erhalten. Ein leerer String hebt die Beschränkung auf, eine Liste als kommagetrennter Text schaltet sie ein.

### SumUp übernehmen

Bei den bekannten Einzelversionen 1.4.1 und 1.5 die Übernahme im Dialog bestätigen. Vorher offene Zahlungen und Übertragungen abschließen. Wenn ein selbstsigniertes SumUp-Zertifikat zur alten Adresse gehört, bietet der Installer nach Prüfung und Sicherung einen Wechsel an. Den neuen Fingerabdruck am Arbeitsplatz abgleichen. Von einer eigenen CA ausgestellte, fehlende oder beschädigte Zertifikate separat prüfen. Die T2med-Pins bleiben davon unabhängig.

## Auswahl prüfen und ausführen

```bash
./install_linux.sh --list-modules
./install_linux.sh --modules befundwand
./install_linux.sh --services ocr,befundwand
./install_linux.sh --modules record,diktat
./install_linux.sh --components both --plan
./install_linux.sh --suite examples/empfang.json --plan
```

Die Dateien in `examples/` enthalten ausschließlich Beispieldaten. Eine Kopie für die Praxis anlegen und die Adressen und freigegebene Netzbereiche anpassen. Im Dokument stehen `workstation` für Arbeitsplatz, `server` für Dienste und `tools` für KienzleBench. `--plan` prüft die Auswahl, die Abhängigkeiten und erkennbare Portüberschneidungen ohne Änderungen. Die endgültige Prüfung der einzelnen Adapter erfolgt bei der Ausführung nach der Bestätigung der Voraussetzungen.

```bash
cp examples/kombiniert.json "$HOME/kienzledoku-test.json"
# Adressen, Bindung und Praxisnetz im eigenen Dokument anpassen
./install_linux.sh --suite "$HOME/kienzledoku-test.json" --plan
./install_linux.sh --suite "$HOME/kienzledoku-test.json"
```

`--components client`, `--components server` und `--components both` sind die bisherigen Voreinstellungen für Record, Commander oder beide einschließlich KienzleBench. Für einen Fachserver ohne KI die Dienste einzeln wählen.

## Update, Reparatur und Rücknahme

Vor einer Migration laufende Sitzungen beenden. Im bisherigen Record-Konto starten. Bei abweichendem Ziel oder abweichender CA wird die Umschaltung angehalten. Der Wechsel aus dem Direktbetrieb wird getrennt bestätigt. Connect 2.0.x kann die neuen Rollentabellen nicht lesen. Alle Zugriffe auf dieselbe Datei gemeinsam auf 2.1 umstellen. Weitere Konten einzeln kontrollieren.

Die zentrale Installation verwendet `/usr/local/bin/kienzleconnect`, `/etc/kienzledoku/kienzledoku.toml` und versionierte Dateisätze unter `/opt/kienzledoku-installer/releases`. Die Modulverwaltung ist auch ohne Record erreichbar.

```bash
kienzledoku-verwalten
kienzledoku-verwalten --status
kienzledoku-verwalten --services ocr --action update
kienzledoku-verwalten --services befundwand --action repair
kienzledoku-verwalten --modules ocr --action disable
kienzledoku-verwalten --modules ocr --action enable
kienzledoku-verwalten --services ocr --action check
./uninstall_linux.sh --services befundwand
```

„Deaktivieren“ sperrt die gewählte Connect-Freigabe und erhält ihre Einstellungen für „Aktivieren“. „Entfernen“ baut die ausgewählte Rolle samt Zuordnung ab. Bei einem reinen Arbeitsplatzverweis wird damit die Verbindung entfernt. Bei lokaler Installation entfernt der Modulinstaller auch die von ihm verwalteten Programmdateien. Anwendungsdaten und Sicherungen bleiben gemäß Modulplan erhalten. Die Dienstrolle und der Arbeitsplatz sind getrennt. Zur Entfernung des gemeinsamen Connect-Programms erst die abhängigen Rollen und Programme entfernen. Die gemeinsame Konfiguration, Schlüssel und Modellbestände bleiben geschützt.

Die ausgegebene Vorgangskennung aufbewahren. Mit `./install_linux.sh --rollback VORGANG` aus genau diesem Paket können die gesicherten Fachmoduländerungen, die Connect-Konfiguration und die Desktop-Umschaltung zurückgenommen werden. Inzwischen bearbeitete Dateien werden geschützt. Unterbrochene Modulvorgänge zunächst anhand der angezeigten Kennung prüfen. Record hält bei einem Update seine bisherige Programmkopie zur Wiederherstellung vor. Systempakete, KI-Modelle, eigenständige Commander-, Diktat- und Bench-Schritte sind von der gemeinsamen Rücknahme ausgenommen. Ein Rollback ändert keine medizinischen Einträge oder Zahlungsvorgänge.

## Empfohlener Funktionstest vor dem Praxiseinsatz

- Einen separaten Arbeitsplatz nur mit entfernter Befundwand einrichten. Den T2med-Aufruf aus einer Testakte und den Browserfokus prüfen. Es darf keine Record-Laufzeit oder KI-Abfrage erscheinen.
- Die alte 1.9.2-Konfiguration an einer Kopie übernehmen. Testpatient, Mikrofon, Aufnahme, Nachanalyse und vorherige Zuordnung prüfen.
- Auf demselben Rechner eine Dienst- und Arbeitsplatzrolle mit derselben IP einrichten. Nach Neustart beide testen und anschließend eine Rolle einzeln deaktivieren. Die andere muss funktionieren.
- Mit einer Testakte einen OCR-Eintrag auswählen und bestätigen. Anschließend die Akte erneut öffnen und das gespeicherte Ergebnis prüfen.
- Mit Testdaten die iPad-Zuordnung, SMS über einen Testversand und SumUp in der Simulation prüfen. Bei Commander die gewählten GPU-Zuordnungen und das Entladen sowie Wiederherstellen der Modelle kontrollieren.
