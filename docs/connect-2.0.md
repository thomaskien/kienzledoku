# KienzleDoku Connect 2.2.0

OCR, Befundwand, SumUp und Datenpflege haben je zwei unabhängige Freigaben. Der **Arbeitsplatz** nimmt Aufrufe aus T2med an. Der **Dienst** darf an diesem Rechner einen lokalen T2med-Zugang über Connect öffnen. Beide können dieselbe Installation und Systemdatei nutzen. Die Rechneradresse erteilt keine Berechtigung. Record 1.9.2 und SMS behalten ihre bisherigen Einstellungen.

## Rollen auswählen

Den Modulnamen in den Einstellungen aufklappen. „An diesem Arbeitsplatz verwenden“ schaltet den T2med-Aufruf frei. „Dienst auf diesem Rechner freigeben“ erlaubt einem installierten Dienst die Verwendung von Connect. Wenn beide Häkchen gesetzt sind, steht in der Übersicht „Beide Rollen“. Die Freigabe installiert oder startet keinen Dienst. Diese Aufgabe bleibt beim Installer.


| Modul | Arbeitsplatz | Dienstkonto unter Linux |
|---|---|---|
| OCR | HTTPS oder lokaler Starter | `kienzledoku-ocr` |
| Befundwand | HTTPS oder lokaler Starter | `kienzledoku-befundwand` |
| SumUp | HTTPS und Browser | `kienzle-sumup` |
| Datenpflege | HTTPS und gemeinsame Geräteliste | `kd-datenpflege` |

Auch beim Zugriff auf den eigenen Dienst die tatsächliche HTTPS-Adresse angeben. Der Hostname oder die IP und der Port müssen zum erreichbaren Dienst und seiner Zertifikatsfreigabe passen. Die Arbeitsplatz-CA betrifft nur diesen Dienst. Die gemeinsame T2med-CA und die Freigaben für FHIR und CDN gelten unabhängig davon.

## Umstieg von Connect 2.0

Connect 2.2 liest bestehende Konfigurationen mit `version = 2` automatisch. Das Öffnen schreibt nichts. Der alte Modus `server` entspricht einem HTTPS-Arbeitsplatz. `local` entspricht bei OCR und Befundwand mit Starter einem lokalen Arbeitsplatz und sonst einem Dienst. Bei SumUp und Datenpflege entspricht `local` dem Dienst. Deaktivierte Einträge bleiben deaktiviert. Lokale Starter verwenden weiterhin den modulspezifischen T2med-Zugang.

Beim Speichern können vorhandene Einzelrollen im flachen Format bleiben. Die zweite Rolle, eine Kontobindung oder eine explizite Rollenänderung über die CLI erzeugen getrennte Tabellen für das betreffende Modul. Innerhalb eines Moduls nie beide Formate mischen. Die privaten Modulwerte unter `settings`, Zertifikatsbindungen und Gerätezuordnungen bleiben beim Umschalten erhalten. Die Datei `datenpflege.key` bleibt separat beim Arbeitsplatz.

**Vor dem ersten Speichern getrennter Rollen** die gemeinsame TOML sichern und auf diesem System alle Connect-Aufrufer auf 2.2 umstellen. Connect 2.0.x kennt die neuen Tabellen nicht und liest die Systemdatei auch bei laufenden Sitzungen erneut ein. Bei Umstellung bestehende Vorgänge beenden und die Dienste mit den angepassten Fassungen neu starten. Für eine Rückkehr zu 2.0.x die zusammengehörige alte Konfiguration und Programmversion wiederherstellen.

Das Linux-Paket enthält OCR 4.1.2, Befundwand 1.6.4, SumUp 1.5.2 und Datenpflege 1.1.1. Für den gemeinsamen Betrieb den zentralen Connect-Pfad verwenden. Die gesonderte Datenpflege-Einzelinstallation mit privatem Connect 2.0.5 ist für Einzelrollen vorgesehen.

### Bisherige Änderungen

Ab 2.0.4 verwenden die Mac-App, die Windows-Verknüpfung für `kienzledoku://` und der Browser-Tab das grüne K aus der Kopfzeile der Einstellungen. Record behält sein eigenes Symbol.

Ab 2.0.3 öffnet Connect die Befundwand 1.6 im Serverbetrieb direkt. Für den lokalen Betrieb reicht auch 2.0.2. Der Arbeitsplatz sendet die drei Kontextfelder an POST /api/launch mit X-Befundwand-Request: 1 und einer zufallsbasierten, benutzer- und servergebundenen Kennung in X-Befundwand-Client. Die Kennung dient allein zum Beenden der vorherigen Sitzung. Die Antwort enthält nur den Einmalcode für /#<Code>. Der Linux- oder WSL2-Dienst verwendet lokal serve-befundwand-stdio. Für die Befundwand lässt der Proxy ab dieser Version ausschließlich GET zu.

Connect nimmt T2med-Aufrufe entgegen, prüft das freigegebene Ziel und startet das konfigurierte Modul. Für die FHIR-Verbindung startet jedes lokale Modul dieselbe ausführbare Datei als Kindprozess. Auf einem Server übernimmt das der dortige Dienst. Ein eigener Connect-Dauerbetrieb entfällt.

Ab Connect 2.0 ersetzt diese Anleitung die Einrichtung des älteren OCR-Teststands in `connect-ocr.md`. Die frühere `ocr.json` wird von Connect 2.0 nicht mehr gelesen. Bestehende OCR-Server brauchen zusätzlich die Systemkonfiguration auf dem Server. Vor dem Austausch der bisherigen OCR-Binary den Dienst an die neuen Vorgaben anpassen.

Neu in 2.0.2 sind die zentralen Zertifikatsfreigaben und der direkte Start von SumUp 1.5. Der TLS-Schalter aus 2.0.1 ist entfallen. Vor dem Umstieg an jedem Rechner die erforderlichen Zertifikate prüfen und bei Bedarf freigeben. Ein zuvor unsicher zugelassenes Ziel bleibt bis zur erfolgreichen Prüfung gesperrt.

## Systemkonfiguration

| Betriebssystem | Datei |
|---|---|
| macOS | `/Library/Application Support/KienzleDoku/kienzledoku.toml` |
| Windows | `%ProgramData%\KienzleDoku\kienzledoku.toml` |
| Linux | `/etc/kienzledoku/kienzledoku.toml` |

Nur die Systemadministration soll die Datei und ihren Ordner ändern können. Modulstarter sind vertrauenswürdige lokale Programme und müssen entsprechend geschützt sein. Die gemeinsame Datei enthält keine Schlüssel, Tokens oder Patientendaten. Installation und Updates bleiben beim Installer.

Die Mac-App liegt unter `/Applications/KienzleDoku Connect.app`. Die ausführbare Datei für Module ist `/Applications/KienzleDoku Connect.app/Contents/MacOS/kienzleconnect`. Beim Öffnen der App erscheint die Konfiguration im Browser. Der lokale Zugriff endet mit „Schließen“ oder nach 30 Minuten. Eine erneute Bearbeitung startet eine neue Sitzung.

### Einrichtung am Arbeitsplatz

```sh
CONNECT='/Applications/KienzleDoku Connect.app/Contents/MacOS/kienzleconnect'
"$CONNECT" --import-record
"$CONNECT" --check
"$CONNECT" --list
"$CONNECT" --test record
```

Der einmalige Import liest nur die Verbindung aus der vorhandenen Record-Konfiguration. Er aktiviert Record. Alle übrigen Module bleiben deaktiviert. Bei einer vorhandenen Systemdatei verweigern sowohl `--import-record` als auch `--init` das Überschreiben. Der Test für Record prüft die lokale Einrichtung. `--test t2med` baut eine TLS-Verbindung ohne fachliche Anfrage auf.

Die bisherige benutzerbezogene `config.toml` bleibt für Record 1.9.2 erforderlich. Jeder Benutzer benötigt dort den Modus `connect` und dieselben Verbindungsdaten wie in der Systemdatei. Bei einer Abweichung bricht Connect ab. Zusätzliche zugelassene Adressen in `t2med.launch_urls` betreffen ausschließlich den eingehenden Link. Für Record wird eine zugelassene Adresse auf das konfigurierte FHIR-Ziel abgebildet. Der bisherige Direktbetrieb außerhalb der neuen App bleibt Bestandteil der unveränderten Altinstallation.

### Einrichtung am Linux-Server

Für eine Neuinstallation legt `kienzleconnect --init` die Systemdatei mit deaktivierten Modulen an. Das folgende Beispiel zeigt die relevanten Abschnitte einer kombinierten OCR-Installation. Die anderen Abschnitte der erzeugten Systemdatei erhalten.

```toml
[t2med]
target = "https://t2med.praxis.invalid:16567/aps/fhir/api/r4"
ca_file = ""
cdn_port = 16570
launch_urls = []

[ocr.workstation]
enabled = true
mode = "server"
url = "https://praxisserver:8444"
ca_file = ""
adapter = ""

[ocr.service]
enabled = true
account = "kienzledoku-ocr"
```

Ein reiner Dienst benötigt nur die aktivierte Dienstrolle, ein entfernter Arbeitsplatz nur die aktivierte Arbeitsplatzrolle. Die jeweils andere Rolle kann deaktiviert bleiben. Der Pfad `/usr/local/bin/kienzleconnect` wird vom Linux-Aufruf bevorzugt. Bestehende Einzelinstallationen ohne zentrale Datei können weiterhin ihr mitgeliefertes Programm verwenden.

Die Bindung `account` ist optional. Ein Dienst mit Bindung muss unter der effektiven Benutzer-ID des eingerichteten Linux-Kontos laufen. Ein fehlendes Konto oder ein abweichender Benutzer sperrt den Zugriff. Bei leerem Feld erfolgt keine Beschränkung auf ein bestimmtes Konto. Die GUI prüft die Einrichtung einschließlich der Existenz des angegebenen Kontos. Den Zugriff des tatsächlichen Dienstkontos separat prüfen.

```sh
kienzleconnect --check
kienzleconnect --list
kienzleconnect --test ocr workstation
sudo -u kienzledoku-ocr /usr/local/bin/kienzleconnect --test ocr service
kienzleconnect --test t2med
kienzleconnect --test cdn
```

`--test MODUL` prüft bei aktivem Arbeitsplatz diesen, sonst den Dienst. `--check-role MODUL workstation` und `--check-role MODUL service` melden per Exit-Code die konfigurierte Freigabe, ohne einen Server zu kontaktieren oder die Identität des ausführenden Kontos zu bestätigen. Bei zwei aktiven Rollen verlangen `--enable` und `--disable` eine eindeutige Rolle, etwa `--disable ocr workstation`. Ausschalten entfernt keine gespeicherte Serveradresse. Connect prüft die Sitzung bei jeder neuen Verbindung zu T2med erneut.

### Übergabe vom Linux-Installer

Der Installer kann mehrere Rollen vor dem Schreiben gemeinsam prüfen. Beispiel für `rollen.json` mit zwei Änderungen

```json
{"changes":[
  {"module":"ocr","role":"workstation","enabled":true,"mode":"server","url":"https://praxisserver:8444"},
  {"module":"ocr","role":"service","enabled":true,"account":"kienzledoku-ocr"}
]}
```

`./install_linux.sh --connect-roles rollen.json --plan` zeigt die geplanten Rollenänderungen. Ohne `--plan` folgt die Bestätigung vor dem Schreiben. Diese Funktion setzt eine eingerichtete zentrale Connect-Installation voraus und ändert ausschließlich die Rollen.

Direkte Schnittstelle für den Installer

1. `kienzleconnect --plan-roles` liest das JSON über stdin. Die Antwort enthält unter `changes` die Namen der betroffenen Rollen sowie die an den Bestand und die Eingaben gebundene `revision`. Die Planung verändert keine Datei.
2. `kienzleconnect --apply-roles` erhält die ursprüngliche Liste der Änderungsobjekte mit der zurückgegebenen `revision` als zusätzlichem Feld auf oberster Ebene. Bei einer Abweichung den aktuellen Stand erneut einlesen und bestätigen.
3. `changed` meldet eine tatsächliche Änderung. Nicht genannte Felder und Rollen bleiben erhalten. Bei einem Wechsel des Arbeitsplatzmodus unpassende Adressen oder Adapter ausdrücklich leeren. Pro Modul und Rolle ist höchstens ein Eintrag zulässig.

Die Modulinstaller verwenden die Connect-Rolle `service` für ihre Paketrolle `server`. Sie prüfen den Dienst getrennt vom Start am Arbeitsplatz. Beim lokalen Adapter kann die erste JSON-Zeile an `serve-MODUL-stdio` zusätzlich `"role":"workstation"` enthalten. Diese Angabe greift nur bei aktivem lokalem Starter. Ein reiner HTTPS-Arbeitsplatz bekommt keinen lokalen T2med-Zugang. Die Rolle bleibt für die gesamte Sitzung festgelegt.

## Zertifikate prüfen und pinnen

1. Unter **T2med** die FHIR-Adresse und den CDN-Port eintragen. Im Modus **Auf einem Server** die HTTPS-Adresse des jeweiligen Moduls eintragen. **Verbindung prüfen** führt nur TLS-Handshakes aus. Dabei werden keine T2med-Daten gesendet.
2. Adresse und Port, Inhaber, Aussteller, Laufzeit, SHA-256-Fingerabdruck und reguläres Prüfergebnis kontrollieren. Für selbstsignierte Zertifikate oder einen abweichenden Servernamen den Fingerabdruck über einen unabhängigen Weg mit der Serveradministration abgleichen.
3. **Zertifikat pinnen** erteilt die ausdrückliche Freigabe und speichert auch die aktuell angezeigten Einstellungen. Bei identischen FHIR- und CDN-Zertifikaten bietet Connect zusätzlich **FHIR und CDN gemeinsam pinnen** an. Beide Endpunkte werden erneut geprüft und gemeinsam gespeichert. Bei verschiedenen Zertifikaten jede Freigabe einzeln durchführen. Nach fünf Minuten, einem zwischenzeitlichen Wechsel oder einer konkurrierenden Änderung erneut prüfen.
4. Eine Bindung gilt pro Rechner für genau einen Host mit Port. Eine andere Adresse, ein Alias oder ein weiterer Port erhält keine automatische Freigabe. Unter **Gespeicherte Zertifikate** lassen sich die Daten auch ohne Verbindung ansehen. **Freigabe widerrufen** entfernt die Bindung für den gewählten Anschluss. Danach gilt wieder die reguläre Zertifikatsprüfung.
5. Bei einem Wechsel sperrt Connect das abweichende Zertifikat auch dann, wenn dessen reguläre Prüfung erfolgreich ist. **Verbindung prüfen** zeigt den bisherigen und den neuen Fingerabdruck. Nach Kontrolle das neue Zertifikat ausdrücklich pinnen. Abgelaufene und noch nicht gültige Zertifikate sind auch mit Pin gesperrt.

Die Systemdatei speichert unter `[certificates]` das öffentliche Serverzertifikat als Base64-kodiertes DER, den SHA-256-Fingerabdruck des vollständigen Zertifikats und den Freigabezeitpunkt. Für die grafische Verwaltung und die Dienste gilt dieselbe Datei. Der laufende FHIR- und CDN-Proxy prüft die Bindung vor der nächsten ausgehenden Verbindung erneut. Bereits übertragene Anfragen werden nicht zurückgerufen. Ein Wechsel der T2med-Adresse oder CA erfordert weiterhin einen Neustart des betroffenen Dienstes.

Die Freigabe gilt für die HTTPS-Verbindungen von Connect. Sie ändert weder das Vertrauen des Standardbrowsers noch das Betriebssystem oder die TLS-Einstellungen eigenständiger Fremdprogramme. Bei einem selbstsignierten Modulserver kann der Browser nach der Übergabe eine eigene Zertifikatsmeldung anzeigen.

### Grafische Verwaltung auf Linux ohne Desktop

Auf dem Server in einer interaktiven SSH-Sitzung mit Schreibrechten für den Konfigurationsordner ausführen

```sh
kienzleconnect --settings-headless
```

Connect öffnet seine reguläre Konfigurationsseite an einem freien Port auf `127.0.0.1` und zeigt eine vertrauliche Sitzungsadresse im Terminal an. Den Prozess laufen lassen. Am Arbeitsplatz ein zweites Terminal mit einer SSH-Weiterleitung **auf denselben Port** öffnen. Im Beispiel ist der angezeigte Port 49152.

```sh
ssh -N -L 127.0.0.1:49152:127.0.0.1:49152 admin@praxisserver
```

Die vollständige ausgegebene Adresse mit `127.0.0.1`, Port und Fragment am Arbeitsplatz im Browser öffnen. Die Prüfungen laufen vom Server aus. Die Freigaben gelten für seine Systemdatei. Die Adresse nicht weitergeben oder protokollieren. Mit **Schließen** die Sitzung beenden und anschließend die Weiterleitung schließen. Die Seite lauscht ausschließlich auf Loopback.

## Aufrufe

Die drei Kontextfelder heißen `kontextId`, `fhirBasisUrl` und `oAuthToken`. Die Werte einzeln URL-kodieren. Die folgenden Schreibweisen öffnen Record.

- `kienzledoku://?…`
- `kienzledoku://?…&aktion=record`
- `kienzledoku://?…&action=record`
- `kienzledoku://record?…`

Für die anderen Module lauten die Werte `ocr`, `sumup`, `befundwand`, `sms` und `datenpflege`. Die ältere OCR-Testform `kienzledoku://ocr?…` bleibt lesbar. Widersprüche, doppelte Parameter, unbekannte Aktionen und nicht zugelassene FHIR-Adressen führen zum Abbruch. Ein fehlender OAuth-Parameter wird für ältere Record-Aufrufe toleriert.

### Übergabe an ein Modul

* Der eingebaute Record-Starter benutzt eine isolierte Python-Sitzung und übergibt den Pfad dieser Connect-Binary über das vorhandene optionale Argument von `ConnectProxy`. Die installierten Dateien bleiben unverändert.
* SumUp verwendet im Serverbetrieb den gemeinsamen HTTPS-Start ohne Adapter. Im lokalen Betrieb startet der SumUp-Dienst selbst den Proxy.
* Der OCR-Arbeitsplatz sendet die drei Kontextfelder per HTTPS an `/api/launch` und öffnet ausschließlich den einmaligen Startcode im Browser. Vor dem Praxiseinsatz muss der OCR-Dienst auf die geöffnete Akte begrenzt und fachlich geprüft sein.
* Datenpflege 1.1 verwendet den [direkten Start für ein gekoppeltes iPad](connect-datenpflege.md). Die optionale Nummer `geraet` wird nur für die Aktion `datenpflege` akzeptiert.
* Bei einem externen Modul enthält `adapter` einen absoluten Programmpfad. Das Programm erhält `--from-connect --deep-link-stdin` und über stdin einen einzigen normalisierten Link bis EOF. `KIENZLEDOKU_MODULE`, `KIENZLEDOKU_CONFIG` und `KIENZLEDOKU_CONNECT_BINARY` enthalten Modul-ID, Systemdatei und ausführbaren Pfad. Für die HTTPS-Verbindung zu OCR, Befundwand, SumUp und Datenpflege verwendet Connect den integrierten Start ohne externen Starter.
* Das lokale Modul bzw. der Server startet `serve-MODUL-stdio`. Die erste JSON-Zeile `{}` übernimmt das konfigurierte Ziel. Record 1.9.2 verwendet unverändert `serve-stdio` und eine Zeile mit `target`, `ca_file` und `allow_insecure_tls`. Connect prüft Ziel und CA gegen die Systemdatei und ignoriert die alte Record-TLS-Ausnahme. Die Antwortzeile enthält `url` und `token`. OCR erhält zusätzlich `ocr: 1`. stdin bleibt offen, solange das Modul die Sitzung benötigt.
* Anfragen an die lokale URL enthalten `X-Kienzledoku-Connect-Token` und den OAuth-Bearer. FHIR erhält den Hersteller-Key. Bei `GET /_cdn/cdn/…` für OCR, Befundwand und Datenpflege wird nur der Bearer als Zugangsdaten weitergegeben. Für OCR besteht zusätzlich der Alias `/_ocr_cdn/cdn/…`. OCR darf keine Encounter anlegen. Das Modul verantwortet die Eingrenzung auf den freigegebenen Patienten, die fachlichen Anfragen und die Schreibfreigabe.

## Connect-Symbol

Die Vorlage für Kopfzeile und Browser-Tab liegt in `connect/ui/connect.svg`. Nach einer Änderung der Vorlage erzeugt `python3 installer/generate_connect_icons.py` auf macOS mit `rsvg-convert` und `iconutil` die beiden Dateien `assets/kienzledoku-connect.icns` und `assets/kienzledoku-connect.ico`. Der reguläre Build verwendet die fertigen Symbole.

## Lokale Installation und Rückkehr auf dem Mac

Das Skript `installer/build_connect_app.py` baut die App separat. Ohne private Build-Einbindung entsteht ein Demo-Build. Vor dem Einbinden Signatur, Architektur und Version prüfen. Seit 2.0.1 unterscheidet die Kennung `de.kienzledoku.connect.unified` die App von alten Einzelinstallationen. Die macOS-Protokollzuordnung ist benutzerbezogen. Nur `kienzledoku://` wird umgestellt.

```sh
swift installer/connect_macos_handler.swift status
swift installer/connect_macos_handler.swift connect
# Rückkehr zur vorherigen Record-App
swift installer/connect_macos_handler.swift record
```

Die Rückkehr ändert nur den Standard für das gemeinsame URL-Schema. Die ursprüngliche App und die alte Konfiguration bleiben erhalten.

## Tests

```sh
(cd connect && go test -race ./... && go vet ./...)
(cd connect && go test -c -o /tmp/kd-connect20.test .)
KD_TEST_RECORD_ROOT=../macos-1.9 KD_TEST_CONNECT20=/tmp/kd-connect20.test python3 -B tests/test_connect20_record.py
python3 -B tests/check_connect20_mac.py /tmp/kd-connect20.test
```

Die letzte Prüfung benötigt den installierten Mac-Client 1.9.2 mit Homebrew-Python 3.12. Sie hält vor der Oberfläche an und verwendet einen Testserver auf Loopback. Die isolierte Testdatei wird nur von der mit `go test -c` erzeugten Binary unterstützt.


Die automatische Prüfung von TLS-Wechsel, Pin-Erteilung und Widerruf in der grafischen Linux-Serveransicht läuft mit einer isolierten Systemdatei, Playwright, Chrome und OpenSSL.

```sh
KD_TEST_CONNECT20=/tmp/kd-connect20.test node tests/ui_connect_certificates.cjs
```

Bei einer abweichenden lokalen Chrome-Installation den Pfad über `CHROME_BIN` angeben. Die Tests legen keine echten Freigaben an.
