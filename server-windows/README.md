# kienzledoku 2.2.3 für Windows x64

Öffnen Sie `kienzledoku-2.2.3-windows-x64-setup.exe` im normalen Windows-Konto des Arbeitsplatzes. Sichern Sie vor einer Aktualisierung die bestehende Konfiguration und den Server. Halten Sie für den Systemschritt die Administratorfreigabe bereit.

### Änderungen in 2.2.3

- Neue Modelldownloads bleiben standardmäßig zusätzlich auf dem Windows-Laufwerk.
- Die synthetische Abschlussprüfung bleibt eingeschaltet. Bei einem vollständigen lokalen Server durchläuft sie dreimal pro Qualitätsstufe die Audiokette bis zur Dokumentation und prüft, ob die Spracherkennung anschließend wieder bereit ist. Der separate Langtexttest entfällt.
- Bei Fehlern während der Modellanfragen zeigt die Diagnose den betroffenen Prüfschritt, das angeforderte Modell, erkannte Fehlerursachen, HTTP-Status und, soweit messbar, den belegten GPU-Speicher in MiB.
- Nach dem früheren Abbruch bei „Prüfe langen Kontext und Rückkehr zur ASR“ können Sie 2.2.3 mit der bisherigen Auswahl starten. Allein wegen dieses Fehlers ist keine Serverbereinigung erforderlich.

### Server bereinigen und leer neu installieren

Bei der Meldung „Der eingerichtete Dienst ist unvollständig“ prüft Windows die Dienstregistrierung, die Serverkonfiguration und die WSL-Platte. Ein Löschen von AppData entfernt den Dienst und seine Registrierung nicht. Wenn Sie eine bestehende Einrichtung aktualisieren oder eine frühere WSL-Platte weiterverwenden möchten, lassen Sie die Bereinigung aus.

1. Beenden Sie alle Aufnahmen. Öffnen Sie das Setup im bisherigen Windows-Konto. Falls ein alter benutzerbezogener Server noch läuft, beenden Sie ihn über seine Serversteuerung.
2. Wählen Sie auf der ersten Seite **Server bereinigen und neu installieren** und dann **Server bereinigen …**. Bestätigen Sie die Administratorabfrage. Prüfen Sie Dienststatus, Konfiguration, Speicherorte und Plattengröße. Mit **Nein** brechen Sie vor der Bereinigung ab.
3. **Ja** stoppt den bisherigen Dienst, deaktiviert ihn und entfernt die eindeutig zugeordneten Freigaben. Der Dienst und das Konto KDService werden weiterverwendet. Programme, Einstellungen, temporäre Dateien und Protokolle des Servers werden im bisherigen Installationsordner unter `Sicherungen\Server-<Kennung>` gesichert. Die benutzerbezogenen Serverdateien liegen unter `%LOCALAPPDATA%\kienzledoku-server\Sicherung-<Kennung>`. Diese Ordner enthalten auch vertrauliche Einstellungen. Geben Sie sie nicht weiter.
4. Wählen Sie nach der Bereinigung die benötigten Module, prüfen Sie Adressen und Zertifikate und klicken Sie auf **Weiter**. Der neue Server erhält unter `WSL\Neu-<Kennung>` eine eigene, leere WSL-Installation. Die vorherige Platte wird weder überschrieben noch neu importiert. Für frühere Daten und Einstellungen der Fachdienste ist eine gesonderte Wiederherstellung erforderlich. Die alten Platten sind keine externe Datensicherung.
5. Die bisherigen WSL-Platten und ihre Registrierungen bleiben erhalten. WSL-interne Modelle müssen gegebenenfalls neu geladen werden. Das Windows-Modellarchiv, die Arbeitsplätze und ihre Connect-Konfiguration bleiben bestehen. Prüfen Sie den zusätzlichen Platzbedarf und aktualisieren Sie bei Bedarf den Commander-Zugang am Arbeitsplatz.

Bei einer Unterbrechung der Bereinigung öffnen Sie im selben Konto **Bereinigung fortsetzen**. Wenn die Neuinstallation bereits vorbereitet ist, wählen Sie **Weiter**. Lassen Sie die Sicherungsordner bestehen. Bei einer abweichenden Dienstidentität, einem fremden Pfad oder einer uneindeutigen Zuordnung bricht die Bereinigung ab.

### Fehler nachträglich sichern

Bei einem Installationsfehler legt der Assistent einen gefilterten Eintrag unter `%LOCALAPPDATA%\kienzledoku-installer\Fehler` ab. Mit **Diagnose speichern …** wählen Sie den Speicherort der ZIP-Datei. Nach einem Neustart finden Sie auf der ersten Seite **Fehlerverlauf speichern …**. Der Export enthält bis zu 64 Einträge und berücksichtigt lesbare Systemergebnisse früherer Versionen aus `%ProgramData%\KienzleDoku`. Die Dateizeit älterer Einträge kann sich beim Kopieren geändert haben. Die ZIP enthält technische Fehlerangaben und bekannte Ursachen. Zusätzlich enthält das Archiv die vollständigen lesbaren Installations- und Dienstprotokolle mit geschützten Zugangsdaten. Die Begrenzung auf 64 Einträge betrifft nur die Fehlerübersicht. Unter `Logs/installation.log` finden Sie auch die Aufrufstelle in der Abschlussprüfung. `Protokolle.json` vermerkt, welche Dateien gelesen werden konnten. Der Export erfasst auch ältere Einträge aus diesen Dateien. Prüfen Sie vor der Weitergabe, ob Sie interne Rechnerdaten oder Pfade teilen möchten.

### Nach dem Abbruch bei 6 oder 9 Prozent

1. Schließen Sie laufende Aufnahmen und die alten KienzleDoku-Fenster. Öffnen Sie das neue Setup im **ursprünglichen Windows-Konto**. Lassen Sie die alte Installation, die WSL-Registrierung und alle VHDX-Dateien bestehen. Eine Deinstallation oder manuelle Änderung der Rechte ist nicht erforderlich.
2. Wählen Sie den bisherigen Zielordner und den Commander aus. Übernehmen Sie gegebenenfalls die letzte Auswahl, prüfen Sie Modelle, Dienste und Netzwerk und bestätigen Sie die Administratorabfrage. Das Setup hält die alte WSL-Quelle beim Kopieren gegen Schreibzugriffe gesperrt.
3. **Bei der früheren Prüfsummenmeldung** prüft das Setup eine zurückgebliebene Kopie und verwendet sie bei Übereinstimmung weiter. Für eine neue Kopie muss Platz für die virtuelle Festplatte und 6 GB Reserve frei sein. Ungeklärte Dateien bleiben erhalten und belegen weiter Speicherplatz.
4. **Bei der früheren Meldung E_ACCESSDENIED** prüft das Setup die Zuordnung im Dienstkonto und die Rechte an der Zielplatte. Eine nachweislich ungenutzte, veraltete Kopie bleibt bei der erneuten Übernahme als `recovery-….vhdx` erhalten. Eine bereits eingebundene Platte kann vom Original abweichen. Bei unklarer Zuordnung beide Stände bewahren und die Diagnose-ZIP über den Assistenten speichern.
5. Prüfen Sie nach Abschluss die lokale Verbindung und gegebenenfalls die gewählte Netzwerkadresse. Starten Sie danach Windows neu und testen Sie den Server von einem Arbeitsplatz vor der ersten Anmeldung.

**Rückfall bei Abbruch.** Lief der alte Commander vor dem Versuch, startet ihn das Setup nach Möglichkeit wieder, sobald der neue Dienst sicher inaktiv ist. Prüfen Sie in der Windows-Diensteverwaltung den Dienst „KienzleDoku Server“. Nur wenn er fehlt oder beendet ist und nicht automatisch startet, die frühere Installation im ursprünglichen Konto verwenden. Bei einer unklaren Zuordnung oder neuen Daten auf dem Dienstserver zuerst die Stände klären. Niemals beide Server parallel starten. Die ursprüngliche WSL-Platte bleibt im bisherigen Konto registriert. Die Einstellungen liegen zusätzlich unter `%LOCALAPPDATA%\kienzledoku-server\Sicherung-…`.

#### Prüfschritte für die Windows-Administration

Beide Ausgangslagen getrennt an einer gesicherten Testinstallation prüfen. Für den 6-Prozent-Fall die unvollständige Kopie bestehen lassen. Für den 9-Prozent-Fall die vorhandene Zielplatte und die letzte Dienstfehlermeldung beibehalten. Nach dem Wiederholen jeweils Folgendes prüfen.

- In den erweiterten Sicherheitseinstellungen der Zielplatte `C:\kienzledoku\WSL\ext4.vhdx` muss bei einer Migration KDService Eigentümer sein. „Effektiver Zugriff“ für das lokale Konto muss Ändern und Berechtigungen ändern erlauben. SYSTEM und Administratoren behalten Vollzugriff. An der Originalplatte keine Rechte ändern.
- Der Dienst muss unter dem lokalen Konto KDService laufen. In der Diagnose enthält `WSL-Migration.json` die Angaben zur Kopie, Registrierung, WSL-Version und zu den geprüften Rechten. `imported` bedeutet eine neue Registrierung, `existing` die Wiederverwendung einer passenden Registrierung. Die Liste im normalen Windows-Konto zeigt den Bestand des Dienstkontos nicht.
- Unter `Logs\service.json` im Installationsordner müssen der aktuelle Auftrag und die Bereitschaft bestätigt sein. Prüfen Sie Commander, gewählte Fachdienste und den Modellbestand. Nach einem Neustart ohne Anmeldung die Erreichbarkeit erneut prüfen. Bei rein lokaler Freigabe den automatischen Start nach der Anmeldung anhand des Dienstprotokolls nachvollziehen.

### Funktionen seit 2.2.0

Aktualisieren Sie den Commander und alle Arbeitsplätze mit Record gemeinsam auf 2.2.3.

- **Whisper-Vorlauf für Deutsch** bestimmt, wie viel vorheriges Audio die Spracherkennung am Blockanfang erneut hört. Bei einem Commander mit Spracherkennung können Sie 0,7, 2, 4, 6 oder 8 Sekunden wählen. Neuinstallationen verwenden 4 Sekunden. Ein vorhandener Wert bleibt erhalten. Mehrsprachige Aufnahmen und ältere Commander ohne diese Angabe verwenden 0,7 Sekunden.
- **Dosierungen** prüft Record lokal auf mögliche Erkennungsfehler. Der Text bleibt unverändert, bis Sie einen Vorschlag bestätigen oder über den Stift eine eigene Korrektur übernehmen. Mit „Original lassen“ behalten Sie den Wortlaut. Mit „Rückgängig“ öffnen Sie die Entscheidung erneut. Die beiden Standardvorlagen enthalten keine automatische Dosierungskorrektur mehr. Eigene Vorlagen bleiben erhalten.
- **Sozialanamnese** ist direkt nach „Anamnese“ wählbar und anfangs ausgeschaltet. Ihre bisherige Feldauswahl bleibt erhalten. Bei strukturierter Übernahme schreibt Record nur bei Auswahl und vorhandenem Text einen Freitext mit dem Kürzel SOZ. Sonografie verwendet weiterhin SON. Im Einzelblock bleibt Ihr gewähltes Kürzel erhalten.
- **OCR 4.1.2 und Datenpflege 1.1.1** sind enthalten. Bei Datenpflege bleibt die IP-Beschränkung der iPad-Verwaltung optional. Das Protokoll bleibt `datenpflege/1.1`.

### In fünf Schritten zur Einrichtung

1. **Komponenten auswählen.** Die Übersicht zeigt installierte Rollen und den Hardwarestand. Wählen Sie Praxisserver, KI-Server, Arbeitsplatz oder die Kombination aus Server und Arbeitsplatz. Sie können jede Vorauswahl ändern. Vorhandene Rollen lassen sich beim Abwählen behalten, deaktivieren oder gezielt entfernen. Ein bereits installierter Commander bleibt bei der Aktualisierung des Dienstes ausgewählt.
2. **Verbindungen prüfen.** Für lokale Fachdienste eine IPv4-Adresse aus der Liste wählen. Das Netz wird aus der tatsächlichen Präfixlänge ermittelt. Eigene Serveradressen bleiben erhalten. Die Standardports sind 8185 für Commander und 8443 bis 8446 für die Fachdienste. Belegte Ports werden unter Windows und bei der Einrichtung in WSL geprüft. Für T2med genügt der Servername oder die IP im Adressfeld. Prüfen Sie beim Verlassen des Felds die ergänzte FHIR-Adresse.
3. **Zertifikate bestätigen.** Bei T2med die Schaltfläche „FHIR und CDN prüfen“ wählen. Fingerabdrücke unabhängig mit der Praxisadministration abgleichen. Identische Zertifikate können Sie gemeinsam auswählen. Bei einer Abweichung die Ursache vor dem Ersetzen klären. „Ohne neue Pins fortfahren“ behält die bisherige Vertrauensprüfung bei. Nicht freigegebene Verbindungen können gesperrt bleiben. Bei einem reinen Commander entfällt dieser Schritt.
4. **Modelle und Dokumentation festlegen.** Diese Seiten erscheinen abhängig von der Auswahl. Die Zusammenfassung bietet direkte Sprünge zum Ändern der Einstellungen. Erst „Installieren“ startet die Einrichtung. Die Zertifikatsprüfung ist fünf Minuten gültig. Nach Ablauf, geändertem Zertifikat oder einer zwischenzeitlich geänderten Connect-Konfiguration erneut prüfen.
5. **Abschluss prüfen.** Die Liste der nächsten Schritte nennt die noch ausstehenden Prüfungen am Arbeitsplatz. Beim ersten Start nach einem erforderlichen Neustart dieselbe EXE öffnen und „Letzte Auswahl wiederaufnehmen“ wählen. Prüfen Sie die Einstellungen erneut. Bereits geprüfte Modelle werden wiederverwendet.

### Profil und Wiederaufnahme

„Profil speichern“ erzeugt eine JSON-Datei mit den gewählten Rollen, Adressen, dem CDN-Port und der Downloadoption. Je nach Commander-Rolle werden auch Whisper-Vorlauf und lokale Dokumentationsfelder gespeichert. Profile aus 2.1 bleiben lesbar. „Profil laden“ übernimmt diese Auswahl auf einem anderen Rechner. Prüfen Sie dort die lokalen Netzwerkadressen. Die lokale Wiederaufnahme nach einem unterbrochenen Installationsversuch verwendet dieselbe eingeschränkte Auswahl. Sie umfasst keine Vorlagentexte, Token, Pins, Schlüsselpfade, Löschaufträge, individuellen Gerätezuordnungen oder GPU-Daten. Erneut benötigte Zugänge und Zuordnungen eingeben. Das Profil enthält Netzadressen und gehört in die Praxis.

### Wenn die Installation unterbrochen wird

Wählen Sie „Schritt erneut versuchen“ oder „Einstellungen korrigieren“. Beim erneuten Öffnen können Sie die letzte Auswahl wiederaufnehmen. Der Assistent prüft die Voraussetzungen und die gespeicherten Ergebnisse erneut. Geben Sie benötigte Zugangsdaten erneut ein und prüfen Sie Zertifikate vor jeder Freigabe. Geänderte, unvollständige oder zurückgenommene Schritte können erneut laufen. Beim Umstieg von 2.1.2 bis 2.1.5 prüft das Setup den Dienst erneut. Die bisherige WSL-Installation und geprüfte Modelle können weiterverwendet werden.

### Commander im Praxisnetz ab 2.1.6

Auf Windows 11 ab Build 22621 (22H2) verwendet der Serverdienst bei gewählter LAN-Freigabe das gespiegelte WSL-Netz. Derselbe Commander hört auf 127.0.0.1 und der gewählten IPv4-Adresse, jeweils auf TCP 8185. Die Adressen der Arbeitsplätze und ihr Zugang bleiben gleich. Reservieren Sie die gewählte IP möglichst im Router. Bei „Nur auf diesem Rechner“ bleibt der Commander auf localhost beschränkt. Ältere Windows-11-Builds verwenden für den Commander weiterhin die bisherige Windows-Weiterleitung.

Bei der Aktualisierung lassen Sie die WSL-Installation und die bisherigen Firewallregeln bestehen. Das Setup entfernt vor dem Dienststart eine eindeutig zugeordnete eigene Portweiterleitung und ihre bisherige Regel. Bei abweichenden Einträgen bricht es mit einem Hinweis ab. Die neuen Regeln heißen `KienzleDoku-WSL-8185` und `KienzleDoku-WSL-HV-8185`. Sie gelten für die gewählte IP und das lokale Subnetz. Bei einem Fehler im Dienst- oder Firewallschritt versucht das Setup, die zuvor entfernten eigenen Einträge wiederherzustellen.

Das Setup prüft die HTTP-Antwort lokal und über die gewählte IPv4-Adresse ohne HTTP-Proxy. Meldet es „Commander lokal bereit“, prüfen Sie die IP-Adresse und wählen Sie „Schritt erneut versuchen“. Der Assistent prüft die Firewall und den Netzwerkzugriff erneut. Unter „Commander-LAN.json“ im Diagnose-ZIP stehen Verbindungsart und Prüfergebnis. Testen Sie anschließend den Zugriff von einem anderen Arbeitsplatz.

Nach einer fehlgeschlagenen Firewallprüfung kann der ausschließlich lokal konfigurierte Commander bei einer Ersteinrichtung weiterlaufen. Dafür muss das Setup alle neuen Regeln nachweislich zurückgenommen haben. Es prüft außerdem die Windows-Firewallprofile und die lokale Erreichbarkeit. Die Freigabe und der automatische Start bleiben in diesem Fall offen. Wählen Sie nach Klärung der Meldung „Schritt erneut versuchen“. Bei einer bestehenden Installation oder einer unsicheren Rücknahme kann ein Neustart des Dienstes erforderlich sein.

„Diagnose speichern …“ öffnet den Windows-Dialog zur Wahl von Ordner und Dateiname. Die Datei `Firewall.json` im ZIP zeigt für geprüfte Regeln den Dienstport, die Windows- oder Hyper-V-Firewall, das Ergebnis und die gemeldeten Statuswerte. Die ZIP-Datei enthält ausgewählte Schritte, Fehlercodes und technische Prüfwerte. Der Installer filtert Zugangsdaten bereits beim Schreiben der Protokolle und erneut beim Export. Die ZIP enthält die bereinigten Protokolle, keine Token- oder Konfigurationsdateien. Von KI-Diensten werden nur festgelegte technische Fehlerkategorien und Statuscodes übernommen. Sie entscheiden selbst über die Weitergabe.

## Einrichtung und Umstieg auf 2.2.3

Öffnen Sie das Setup im Windows-Konto des Arbeitsplatzes. Wählen Sie Arbeitsplatz, Server oder beide. Bestätigen Sie den administrativen Schritt erst nach der Prüfung der Zusammenfassung. Die Serverinstallation benötigt WSL2. Für den reinen Arbeitsplatz werden weder WSL noch die NVIDIA-Laufzeit eingerichtet.

### Nach einer unterbrochenen Systemeinrichtung oder LAN-Prüfung

Starten Sie das Setup 2.2.3 im bisherigen Windows-Konto und wählen Sie die gewünschten Fachdienste erneut. Bestätigen Sie den administrativen Schritt. Lassen Sie vorhandene Firewallregeln und die WSL-Installation bestehen.

Für OCR, Datenpflege, Befundwand und SumUp prüft das Setup die lokalen Windows- und Hyper-V-Regeln vor einer Änderung. Es legt fehlende Regeln an und aktualisiert geänderte IP-Adressen oder Subnetze. Nach dem Start prüft es die wirksamen Regeln für die ausgewählten TCP-Ports (standardmäßig 8443 bis 8446). Neue Hyper-V-Regeln heißen `KienzleDoku-WSL-HV-<Port>`. Passende ältere Regeln bleiben erhalten.

Windows kann für dieselbe Regel mehrere Statuswerte melden. Ab 2.1.4 erkennt der Installer beispielsweise `ProfileInactive, Enforced` bei einer für alle Profile konfigurierten Windows-Regel an. Ein ausschließlich inaktives Profil, ein zusätzlicher Fehler oder eine gesperrte Regel verhindern weiterhin den Abschluss. Für Hyper-V erfolgt eine eigene Prüfung.

Öffnen Sie die eingerichteten Module anschließend von einem anderen Arbeitsplatz im vorgesehenen Netz. Falls Windows den Zugriff verweigert, kopieren Sie die Fehlerdetails mit Port und Befehl für den Support. Deaktivieren Sie die Firewall nicht. Die Auswahl der Netzwerkfreigabe für den Commander betrifft Port 8185. Die gewählten Fachdienste haben eigene Freigaben.

### Befundwand unter Windows aktualisieren

Wählen Sie bei einer bestehenden Installation den Befundwand-Server erneut aus. Wenn der erste Versuch zurückgenommen wurde, wählen Sie das Modul zur Einrichtung aus. Windows prüft beim Start nach der Umstellung sowohl `kienzledoku-befundwand.service` als auch `kienzledoku-befundwand-apache.service`. Öffnen Sie die Befundwand danach von einem zugelassenen Arbeitsplatz aus.

Meldet das Setup eine ältere Apache-Site, lassen Sie `/etc/apache2/sites-enabled/kienzledoku-befundwand.conf` in der WSL-Distribution des Dienstkontos gezielt prüfen. Der Installer deaktiviert die alte Site nicht selbst. Lassen Sie andere Webserver und deren Konfiguration unverändert. Wiederholen Sie das Setup nach Klärung des Konflikts.

### Arbeitsplatz

Connect 2.2.0 übernimmt das gemeinsame Protokoll `kienzledoku://` und die T2med-Verbindung. Die zentrale Konfiguration liegt in `%ProgramData%\KienzleDoku\kienzledoku.toml`. Für Änderungen an dieser Datei die Modulverwaltung gegebenenfalls als Administrator starten. Die lokalen Record-Einstellungen bleiben im Benutzerprofil. Für ein selbst signiertes Zertifikat die CA angeben oder den Fingerabdruck über Connect prüfen. In Record und Connect müssen das Ziel und die CA zusammenpassen.

Im Startmenü stehen Connect und die Modulverwaltung sowie die gewählten Programme bereit. Diktat 1.1 installiert Record mit. KienzleBench 1.4 liegt bei. SMS 2.1.2 enthält den lokalen Adapter und PHP für den Direktversand. Wenn eine für den Adapter geeignete systemweite Python-Laufzeit fehlt, richtet das Setup das enthaltene Python 3.12 unter `%ProgramFiles%\Python312` ein. Versandweg und Anbieterzugänge anschließend in SMS einrichten.

### Windows-Dienst

Der Dienst `KienzleDoku` verwendet das lokale Konto `KDService`. Windows startet ihn automatisch beim Hochfahren. Über „KienzleDoku Server – Dienste“ können Sie den Dienst in der Windows-Diensteverwaltung anhalten oder starten. Der Status „Wird ausgeführt“ bezeichnet den Dienstprozess. Erst `Ready=true` in `Logs\service.json` bestätigt die Bereitschaft der ausgewählten Dienste. Bei Fehlern zuerst `Logs\installation.log` und `Logs\service.log` prüfen.

Der Standardpfad ist `C:\kienzledoku`. Bei der Ersteinrichtung ist auch ein anderes lokales Laufwerk möglich. Verwenden Sie für Updates den bisherigen Pfad. `Server` enthält die Programmdateien, `WSL` die virtuelle Festplatte, `Config` die geschützten Einstellungen, `Modelle` das Downloadarchiv, `Logs` die Protokolle und `Temp` die Zwischenablage.

Für den Wechsel von 1.x das Konto der bisherigen Serverinstallation verwenden. Alle laufenden Aufnahmen abschließen. Für die Kopie der bisherigen virtuellen Festplatte wird vorübergehend zusätzlicher Platz benötigt. Das Setup beendet den bisherigen Server und prüft die Kopie per SHA-256. Die ursprüngliche WSL-Registrierung bleibt als Reserve erhalten. Die neue Registrierung gehört dem Dienstkonto. `wsl --list` im Arbeitsplatzkonto zeigt dessen Registrierung nicht an. Niemals beide Server gleichzeitig starten. Für den Rückfall gelten die Prüfschritte am Anfang dieser Anleitung. Kopien der Einstellungen stehen unter `%LOCALAPPDATA%\kienzledoku-server\Sicherung-…` bereit.

Bei einer Neueinrichtung bleiben neue Downloads standardmäßig unter `C:\kienzledoku\Modelle` erhalten. Bei einem anderen Installationslaufwerk liegt das Archiv dort im Ordner `Modelle`. So können Sie die Dateien bei einer Neuinstallation wiederverwenden. Der zusätzliche Platzbedarf wird berücksichtigt. Eine gespeicherte Auswahl bleibt bei einem Update oder einer Wiederaufnahme erhalten. Unter **Neue Modelldownloads** können Sie **Neue Downloads nach Übernahme nur in WSL behalten** wählen. Dann entfernt der Installer nur den eigenen neuen Download nach bestätigter SHA-256-Prüfung in WSL. Bereits vorhandene Archive werden als Quellen verwendet und bleiben erhalten. Bei einer erforderlichen Windows-Aktualisierung nach dem Neustart dieselbe Setup-EXE erneut öffnen.

### Fachmodule

Am Arbeitsplatz die HTTPS-Adresse des jeweiligen Servers eingeben. Lokale Fachdienste verwenden die gewählte Praxis-IP und benötigen Windows 11 ab 22H2 mit aktuellem WSL2 und gespiegeltem Netzwerk. Die Komponenten lassen sich ohne lokalen Commander wählen.

- OCR 4.1.2 verwendet Port 8443. Bei Neuinstallation gilt die Einzelbestätigung vor dem Schreiben in die Akte. Für eine reine Leseinstallation ist `{"server":{"ocr":{"writeEnabled":false}}}` möglich. Bei Updates bleibt die Betriebsart ohne explizite Änderung erhalten.
- Richten Sie zuerst den Datenpflege-Server 1.1.1 unter Linux bzw. in WSL2 ein. Standard ist HTTPS auf Port 8444. Ein eigener konfigurierter Port bleibt erhalten. Bei der Neueinrichtung ist die IP-Beschränkung für die iPad-Verwaltung ausgeschaltet. **Alle Rechner mit Zugriff auf den Datenpflege-Dienst können dann ohne PIN praxisweit iPads hinzufügen oder löschen.** Bei einem Update bleibt die bisherige Auswahl voreingestellt. Zum Aufheben einer bisherigen Beschränkung, etwa auf `127.0.0.1/32`, entfernen Sie den Haken und prüfen die Zusammenfassung.
- Für eine Beschränkung der iPad-Verwaltung wählen Sie die Option auf dem Server. Geben Sie einzelne feste oder per DHCP reservierte IPv4-Adressen oder ganze Netze durch Komma getrennt ein. Aus `192.168.3.92/24` wird automatisch `192.168.3.0/24`. Ohne Präfix gilt die Freigabe nur für die einzelne Adresse. Prüfen Sie die berechneten Netze vor dem Start. Die Option gilt nur für `/devices.php` und `/pairing.php`. HTTPS, die Firewall und die T2med-Prüfung beim Patientenstart bleiben bestehen.
- Am Arbeitsplatz genügt die HTTPS-Adresse des Servers, bei Bedarf mit CA-Zertifikat oder separat geprüftem Zertifikatsfingerabdruck. Arbeitsplatzkennung, Schlüsseldatei, Geräteliste und PIN müssen Sie im Installer nicht eintragen. Verwalten Sie iPads und das Standardgerät in Connect 2.2.0. Vorhandene Zuordnungen und Zertifikate bleiben beim Rollenwechsel erhalten. Bei einem inkompatiblen Altformat richten Sie die Zuordnung in Connect neu ein. Lassen Sie alte Dateien bestehen.
- Befundwand 1.6.4 verwendet einen eigenen Apache-Dienst in WSL. HTTPS läuft auf der gewählten IPv4-Adresse an Port 8445. Der interne Dienst lauscht standardmäßig auf `127.0.0.1:18765`. Prüfen Sie das vorgeschlagene Praxisnetz. Die Ports 80 und 443 bleiben anderen Webservern überlassen.
- SumUp 1.5.2 verwendet Port 8446. Das Beispiel zeigt den Testbetrieb. Echte Zugangswerte ausschließlich im separaten verdeckten Feld hinterlegen.

Unter „Weitere Moduleinstellungen“ sind Beispiele für die ausgewählten Rollen verfügbar. Vor der Bestätigung alle Beispieldaten ersetzen und unbenutzte Abschnitte weglassen. Die automatische Prüfung führt keine Patientenübernahme oder Zahlung aus. Prüfen Sie nach einem Neustart ohne Anmeldung die Erreichbarkeit von einem zweiten Arbeitsplatz. Kontrollieren Sie anschließend Anmeldung, Abmeldung und Benutzerwechsel sowie das Öffnen einer Testakte aus T2med.



## Technischer Hintergrund zum bisherigen Einzelinstaller

Für den automatischen Dienst in 2.2.3 gilt die obige Anleitung. Die folgenden Hinweise zur benutzerbezogenen Steuerung und zum Download beziehen sich auf den bisherigen Einzelinstaller.

# kienzledoku Serverkomponenten 2.2.3

Die Serverkomponenten gehören jetzt zur gemeinsamen Version **2.2.3**. Unter
Windows das gemeinsame `kienzledoku-2.2.3-windows-x64-setup.exe` öffnen und
Server oder Client und Server wählen. Es richtet eine eigene Ubuntu-24.04-WSL2-
Umgebung mit Whisper large-v3, pyannote Community-1, llama.cpp und Commander ein.
Die vorherige separate Serverausgabe hieß 1.13; sie bleibt unverändert erhalten.

Der Windows-Assistent zeigt die Größe der Modelldateien und den gemessenen VRAM-Bedarf. Whisper, Sprechertrennung und LLM lassen sich einzelnen NVIDIA-Grafikkarten zuordnen. Die Auswahl wird für spätere Installationen über die Geräte-UUID gespeichert.

Bei einem Fehler zeigt der Windows-Assistent den betroffenen Schritt. Über „Fehlerdetails kopieren“ lassen sich Version und Diagnose weitergeben.

1.8 ergänzt unabhängige Diarisierungsstrategien, längere Aufnahmeabschnitte und
den gemeinsamen Uninstaller. Prompt, Felder, Modellstufen, optionaler Token-Schutz,
Parallelmodell und Whisper auf Abruf sind weiterhin im Assistenten einstellbar.
Der endgültige Hersteller-Key ist ausschließlich privat in den Client-Binärdateien
enthalten; öffentliche Quellen enthalten kein produktives Schlüsselmaterial.

## Start

`kienzledoku-2.2.3-windows-x64-setup.exe` unter Windows 11 x64 öffnen.
Alternativ das gleichnamige ZIP entpacken und die EXE darin starten.
Der Assistent nutzt Windows PowerShell 5.1 und Windows Forms; Python muss auf
Windows nicht vorinstalliert sein. Das Setup ist nicht digital signiert.

CPU-Virtualisierung (Intel VT-x beziehungsweise AMD SVM) muss im UEFI/BIOS
eingeschaltet sein. Für die eigene WSL-Umgebung sind ein beschreibbares lokales
Laufwerk, ausreichend Platz für die aktiven Modellkopien und zusätzliche
Laufzeitpakete erforderlich. Der Assistent prüft den verfügbaren Platz.

Die erste Auswahl lautet **Server installieren/reparieren** oder **nur Modelle
herunterladen**. Der reine Download benötigt weder WSL noch Administratorrechte.
Die Startseite zeigt lokale Modellbestände anhand von Vorhandensein und Größe.
Netzarchive werden erst über **„Archiv prüfen“** abgefragt. Der WSL-Bestand wird
bei der Ausführung berücksichtigt. Die eigentliche Übernahme folgt dem unten
beschriebenen, ausdrücklich wählbaren Prüfmodus.

Der Hugging-Face-Read-Token ist im Eingabefeld ausdrücklich **sichtbar**. Er wird
geschützt im Benutzerprofil gespeichert und aus Protokollen ausgeschlossen.
Die Bedingungen des Modells `pyannote/speaker-diarization-community-1` müssen
vorher im zugehörigen Hugging-Face-Konto akzeptiert sein. Der Assistent prüft
den tatsächlichen Zugriff, wenn ein fehlendes zugriffsbeschränktes Modell
heruntergeladen werden muss. Für vollständig vorhandene Modelle wird kein
erneuter Hugging-Face-Zugriff verlangt.

## Modelle und Grafikspeicher

| Modell | Seriell, volle GPU-Auslagerung | Parallel mit Audio geladen |
|---|---:|---:|
| Gemma 4 E2B QAT Q4_0 | 4 GiB, Turbo int8 / verschärft seriell | Nicht freigegeben |
| Qwen3.5 4B Q4 | 4 GiB, Turbo int8 / verschärft seriell | Nicht freigegeben |
| Qwen3.5-9B Q4_K_M | 8 GiB VRAM | 16 GiB VRAM |
| Qwen3.5-9B Q6_K | 12 GiB VRAM | 20 GiB VRAM; 24-GB-Karte empfohlen |
| Qwen3.8-27B UD-Q4_K_M | 20 GiB VRAM; 24-GB-Karte empfohlen | Nicht freigegeben |
| Gemma 4 12B QAT Q4_0 | 8 GiB VRAM | 16 GiB VRAM |
| Gemma 4 12B Q8_0 | 16 GiB VRAM | 24 GiB VRAM |
| Gemma 4 26B-A4B QAT Q4_0 | 20 GiB VRAM | 24 GiB VRAM |

Beispielgrößen: RTX 2070 SUPER 8 GB für Q4 seriell; RTX 5060 Ti **16 GB**
für Qwen 9B Q4 oder Gemma 12B QAT Q4 parallel geladen; RTX 3090/4090 24 GB
für Gemma 12B Q8 oder Gemma 26B-A4B QAT Q4 parallel geladen.
Die Gemma-Parallelprofile sind für diese Ausgabe konfigurierte Planungswerte;
der Windows-/WSL-GPU-Benchmark folgt separat. Seriengrenzen sind konservative
Installerprofile, keine Messung des absoluten Speicher-Minimums.
Die VRAM-Größe allein bestimmt nicht die Geschwindigkeit. CUDA 13 benötigt
Compute Capability mindestens 7.5 und einen passenden Windows-NVIDIA-Treiber.
Der Installer installiert ausschließlich das CUDA-Toolkit **innerhalb von WSL**,
keinen Linux-Grafiktreiber und keinen Windows-Grafiktreiber.

Alle Profile verwenden 32.768 Token Kontext, einen LLM-Slot und deaktiviertes
Thinking. **Parallel** bedeutet gleichzeitig geladen; es ist keine Zusage
beliebiger gleichzeitiger Inferenz oder mehrerer LLMs auf derselben GPU.
Immer nur das jeweils aktive LLM ist geladen. Die Modellauswahl legt fest,
welche Modelle installiert werden und danach seriell angefragt werden können.
Deren serielle GPU-/RAM-Voraussetzungen gelten weiterhin.

Unter **„Parallel vorgehaltenes Modell“** wird unabhängig davon genau ein Modell
gewählt, das zusammen mit Whisper und pyannote bereitgehalten wird. Die Liste
zeigt die installierbaren Auswahlen mit freigegebenem Parallelprofil für die
gewählte GPU. **„Keines — alle LLMs seriell“** hält kein LLM im Grundzustand geladen.
Alle anderen installierten LLMs werden seriell verarbeitet; nach dem Auftrag
kehrt der Commander zum gewählten Parallelmodell zurück. Dieses bleibt auch bei
ASR- und Diarisierungsaufträgen geladen. Das **Standardmodell für Anfragen** ist
separat wählbar und wird verwendet, wenn der Client kein Modell angibt.

Beispiel: Q6 als Parallelmodell, Q4 als Anfrage-Standard und 27B zusätzlich
installiert. Im Grundzustand sind Q6 und die Audiomodelle geladen. Q4- oder
27B-Anfragen werden seriell bearbeitet; anschließend wird Q6 wiederhergestellt.

Die Auswahl wird aus `models.json` aufgebaut. Weitere Modelle können mit eigener,
eindeutiger API-ID (`quality`), Bezeichnung, festen Quelldateien und Prüfsummen,
32k-/Ein-Slot-Laufzeitprofil sowie seriellen und optionalen parallelen
VRAM-Grenzen ergänzt werden. `parallel_vram_mib: null` bedeutet seriell ohne
freigegebenen Parallelbetrieb. Optionale `fallbacks` enthalten API-Modell-IDs;
`ram_audio_min_wsl_gib` beschreibt die RAM-Anforderung ohne Whisper-SSD-Sparmodus.
Neue Modelle benötigen diese Angaben und eine passende Hardwarefreigabe.

## WSL-Speicher und Windows-Reserve

Diese Angaben sind **WSL-RAM**, nicht der Gesamtspeicher des Rechners:

| WSL-Obergrenze | Vorgesehene Verwendung |
|---|---|
| 16 GiB | Parallelbetrieb bei passendem VRAM-Profil; seriell mit begrenztem LLM-Dateicache |
| 24 GiB | Empfehlung für seriell gecachtes 9B Q4 / Gemma 12B QAT Q4 |
| 28 GiB | Mehr Cache-Reserve für seriell gecachtes 9B Q6 / Gemma 12B Q8 |
| 32 GiB | Empfehlung für seriell gecachtes Qwen 27B / Gemma 26B-A4B QAT Q4 |

Standardmäßig bleiben die vorhandenen Audiomodellobjekte und geparkten Gewichte
im RAM. Der zusätzliche **Whisper-SSD-Sparmodus** entfernt den CT2-Gewichtscache
aus dem RAM und lädt ihn später wieder von SSD. Bei 27B und 16 GiB WSL ist dieser
Sparmodus verpflichtend, weil Audio vollständig im RAM unter diesem Budget nicht
nachgewiesen wurde. Bei Q4/Q6 ist er optional.

Die KI-Slice erhält ein gemeinsames RAM-Limit von WSL-Obergrenze minus 3 GiB
und verwendet keinen Swap. Der Rest ist als Reserve für Linux und Laufzeitcode
eingeplant. Die Windows-Auslagerung anderer Programme wird nicht verändert.

Der Assistent zeigt Gesamtspeicher, WSL-Obergrenze und verbleibendes Windows-Budget.
Mindestens ungefähr 4 GiB Reserve müssen für Windows eingeplant bleiben. Mehr Reserve
ist bei anderen parallel verwendeten Anwendungen sinnvoll. Mehr als 50 Prozent
des Gesamtspeichers können ausdrücklich für WSL eingestellt werden.

**WSL verwaltet das Limit benutzerweit über `.wslconfig`.** Andere Einstellungen
bleiben erhalten; eine bestehende Datei wird vor Änderungen gesichert. Laufende
andere WSL-Instanzen werden nicht beendet. Sie müssen vor einer Änderung geschlossen
werden. Die eigene Umgebung heißt `kienzledoku-server`; vorhandene andere
Distributionen werden nicht verwendet oder überschrieben.

Die Budgets sind aus Linux-Messungen abgeleitete Planungswerte. Eine erfolgreiche
Prüfung auf dem konkreten Windows-Rechner ist weiterhin erforderlich.

## Tragbare Modellablage und Netzlaufwerke

Das Modellarchiv liegt standardmäßig **neben der EXE im Unterverzeichnis `models`**:

```text
kienzledoku-Server-Installer-1.12.exe
models/
  9b-q4/Qwen_Qwen3.5-9B-Q4_K_M.gguf
  9b-q6/Qwen_Qwen3.5-9B-Q6_K.gguf
  27b-q4/Qwen3.8-27B-UD-Q4_K_M.gguf
  gemma12-qat-q4/gemma-4-12b-it-qat-q4_0.gguf
  gemma12-q8/gemma-4-12B-it-Q8_0.gguf
  gemma26-qat-q4/gemma-4-26B_q4_0-it.gguf
  whisper/...
  pyannote/...
```

Das Ziel kann im Assistenten geändert werden. Zusätzliche Quellen lassen sich
zeilenweise angeben, einschließlich `\\Server\Freigabe\models`. GGUF-Dateien
werden auch aus flachen Modellverzeichnissen übernommen. Für Audio können die
jeweiligen vorhandenen Modell-/Snapshotverzeichnisse als eigene Quelle angegeben
werden. Die Prüfsummen verhindern Verwechslungen gleichnamiger Dateien.

Downloads verwenden fortsetzbare `.part`-Dateien und feste Modellrevisionen.
Große Gewichte werden mit SHA-256 geprüft; kleine unveränderte HF-Repositorydateien
zusätzlich mit ihrem veröffentlichten Git-Blob-Hash. Es werden nur ausgewählte LLMs
geladen. Die beiden Whisper-Darstellungen und pyannote werden immer vorbereitet.

Das Archiv kann auf weitere Rechner mitgenommen werden. Für den aktiven Betrieb
werden ausgewählte Modelle ins Linux-Dateisystem der eigenen WSL-Umgebung kopiert.
Damit ist der laufende Server nicht von einer Netzfreigabe abhängig. Das benötigt
Platz sowohl für das aufbewahrte Downloadarchiv als auch für die aktive Kopie.
Eine UNC-Zielablage oder ein zugeordnetes Netzlaufwerk wie `Z:` wird für den
WSL-Import zusätzlich lokal zwischengespeichert. Seit 1.9 betrifft dies nur
Dateien, die in WSL noch nicht nachweislich vorhanden sind. Die zusätzliche
Belegung wird dem jeweiligen Laufwerk zugerechnet; WSL muss das Netzlaufwerk
nicht selbst mounten.
Für WSL, Python-Pakete und Buildwerkzeuge wird weiterhin Internet benötigt;
eine vollständig netzlose Installation ist nicht enthalten.

## Netzwerk und Zugang

Voreinstellung: **nur localhost**, `http://localhost:8185`.
Optional kann genau eine vorhandene IPv4-Adresse ausgewählt werden. Eine
Windows-Portweiterleitung öffnet den Server zusätzlich auf dieser Adresse.
Die Freigabe gilt für die ausgewählte IP, TCP 8185 und das lokale Subnetz.
Seit Version 1.5 gilt diese einzelne Regel für alle Windows-Netzwerkprofile
(`Any`), einschließlich „Öffentlich“. Das Windows-Netzwerkprofil bleibt erhalten;
die Firewall wird nicht global deaktiviert. Die eingerichtete Regel wird aus
dem aktiven Windows-Regelbestand zurückgelesen und auf Aktivierung und Profil
geprüft. Die lokalen HTTP-Prüfungen belegen die Erreichbarkeit auf dem
Serverrechner; der Zugriff von einem separaten Client ist zusätzlich zu prüfen.

Die Linux-API und alle internen KI-Backends bleiben an Loopback gebunden. Der
zusätzliche Windows-Endpunkt leitet ausschließlich zur lokalen API weiter.
Das funktioniert unabhängig davon, ob WSL mit NAT oder gespiegeltem Netzwerk läuft,
sofern Windows auf den lokalen WSL-Endpunkt zugreifen kann. Eine Änderung der
gewählten Netzwerk-IP erfordert erneutes Konfigurieren im Assistenten.

Der Server erzeugt einen eigenen Client-Zugangstoken. Serveradresse und dieser
Token erscheinen am Ende zur Übernahme in den separat installierten Client.
Der HF-Token ist davon unabhängig. Keine Clientdateien, URL-Handler oder
T2med-Installationen werden erstellt.

## Installation, Wiederaufnahme und Betrieb

WSL-Aktivierung und Netzwerkfreigabe verlangen gegebenenfalls Windows-UAC.
Die Installation gehört weiterhin dem aufrufenden Windows-Benutzer. Bei notwendigem
Neustart erscheint ein entsprechender Hinweis. Danach unter
**Startmenü → kienzledoku Server → Installation fortsetzen** weitermachen.
Alternativ dieselbe EXE erneut öffnen. Vollständig geprüfte Modelldateien und
abgeschlossene Paket-/Buildphasen werden wiederverwendet.
Die Fortsetzung ist manuell: Assistent öffnen, Einstellungen prüfen und „Jetzt
ausführen“ wählen. Seit 1.4 werden erfolgreiche Prüfsummen dauerhaft pro Datei
gespeichert. Unveränderte Dateien werden danach ohne erneutes vollständiges
Einlesen übernommen. Neue, veränderte und unvollständige Dateien sowie geänderte
Soll-Prüfsummen werden vollständig geprüft. Neue Kopien erhalten einen eigenen
Nachweis. Unter „Modelle auswählen“ lässt sich eine vollständige Neuprüfung
ausdrücklich anfordern. Beim ersten Lauf mit 1.4 ist einmal eine vollständige
Prüfung nötig, weil 1.3 noch keine passenden Dateimerkmale gespeichert hat.

Bereits aktivierte Windows-Komponenten und eine vorhandene moderne WSL-Version
werden wiederverwendet. Fehlt WSL, folgt die Installation ohne Standarddistribution,
danach die eigene Ubuntu-Umgebung. Falls der WSL-Bootstrap trotz installierter
Laufzeit einen Fehlercode zurückgibt, wird die tatsächliche Verfügbarkeit mit
`wsl --version` geprüft. Ohne erfolgreichen Versionsnachweis wird nicht fortgesetzt.

Die Installation kann CUDA-Toolkit, Torch-Pakete und einen GPU-spezifischen
llama.cpp-Build benötigen; der erste Lauf kann entsprechend länger dauern.
Das Fortschrittsfenster zeigt die aktuelle Phase und das laufende Protokoll.
Während eines laufenden Vorgangs ist Schließen im Assistenten gesperrt. Ein
externer Abbruch kann durch erneutes Ausführen repariert werden.

Startmenüeinträge: **Server starten**, **Server stoppen**, **Serverstatus**,
**Server prüfen**, **Installation fortsetzen**, **Server deinstallieren**.
Autostart ist wählbar und startet **nach der Anmeldung dieses Benutzers**.
Ein Start vor der Windows-Anmeldung ist nicht enthalten.

Eine an Windows angebundene eigene WSL-Sitzung hält die Instanz während des
Serverbetriebs am Leben. Beim Stoppen werden zuerst alle eigenen KI-Dienste
beendet und anschließend nur die eigene WSL-Instanz terminiert. Damit werden
auch deren RAM- und VRAM-Belegungen freigegeben. Andere WSL-Instanzen und
Windows-Grafikprozesse bleiben bestehen.

Am Ende ist der Server standardmäßig gestoppt; „eingeschaltet lassen“ ist wählbar.
Bei GPU-Wechsel auf einer portablen Windows-SSD den Installer erneut ausführen,
damit GPU-Profile und Buildarchitektur zur aktuellen Maschine passen.

Bei Deinstallation: eigene WSL-Umgebung samt aktiven Modellen entfernen **oder**
Server deaktivieren und vorbereitete Umgebung behalten. Modellarchive auf
SSD/Netzlaufwerk werden immer behalten. Eine spätere Wiederverwendung der
behaltenen Umgebung erfolgt über dieselbe Setup-EXE.

## Dateiprüfung, lokale Wiederverwendung und Bereinigung

Seit **1.10** ist **„Modelldateien per Prüfsumme prüfen“** standardmäßig aktiviert.
Gespeicherte Nachweise für unveränderte Dateien werden wiederverwendet. Fehlt ein
passender Nachweis, zeigt das Protokoll die vollständige Prüfung und ihren Grund.
Mit **„Erneut vollständig prüfen“** lässt sich die Wiederverwendung ausdrücklich
übergehen. Diese Auswahl wird bei abgeschalteter Prüfsummenprüfung deaktiviert.

Bei **abgewählter Prüfsummenprüfung** werden bei Modellgewichten nur Existenz und
erwartete Dateigröße kontrolliert: im Store, auf Windows und beim WSL-Import.
Das gilt auch für Whisper und pyannote. Gleich große beschädigte Dateien können
in diesem Modus unerkannt bleiben. Das Ergebnis kennzeichnet den Modus; es werden
keine übersprungenen Prüfungen als echte Integritätsnachweise gespeichert. Die
synthetische Server-Abschlussprüfung ist eine eigene, unabhängige Auswahl.

Beim Installieren/reparieren gilt: **WSL-Bestand → lokale Zwischenkopien → lokale
Archive/weitere Quellen → erst dann Netzarchiv oder fehlender Download.** Sind
alle Modelle bereits nutzbar vorhanden, muss der Store nicht vollständig gelesen
oder erneut befüllt werden. Lokal zugängliche Quellen werden direkt beim Import
verwendet; eine zusätzliche Zwischenkopie entsteht nur bei Bedarf. Der separate
Modus **„Nur Modelle herunterladen“** befüllt weiterhin das ausgewählte Archiv.

**„Nach Erfolg zusätzliche lokale Modell-Zwischenkopien bereinigen?“** ist
standardmäßig abgewählt. Behaltene Kopien werden bei späteren Drüberinstallationen
wiederverwendet. Bei gewählter Bereinigung werden nur zugeordnete, unveränderte
Zwischenkopien gelöscht, deren aktive WSL-Kopie der aktuelle Installationslauf
erfolgreich übernommen hat. Die Prüfung folgt dem gewählten Prüfmodus.
Unbekannte Dateien, aktive WSL-Modelle und bewusst ausgewählte Modellarchive
bleiben erhalten. Überlappende Archivpfade, Verknüpfungen und unklar auflösbare
Netzfreigaben verhindern eine Bereinigung. Alte Zwischenkopien können anhand des
vorherigen Installationsverzeichnisses und seiner Netzquellen zugeordnet werden.
Bei Fehlern vor diesem abschließenden Schritt bleiben die Zwischenkopien erhalten.

Beide neuen Optionen werden für spätere Reparaturen gespeichert. Herkunft und
Dateimerkmale liegen lokal in `staging-files.json`; der WSL-Importnachweis liegt
unter `/var/lib/kienzledoku-server/model-import.json`. Diese enthalten keine
HF-Zugangstoken. Nur Modell-Prüfsummenläufe sind abwählbar; Integritätsprüfungen
von Laufzeit-/Ubuntu-Paketen werden durch die Modelloption nicht verändert.

## Administratorabfragen und Wiederholung

Seit **1.11** wird eine nicht bestätigte Windows-Administratoranforderung bei
Fehler **1223** unbegrenzt wiederholt. Vor jedem neuen Versuch liegen **30
Sekunden Pause**. Das Protokoll und der Assistent zeigen:
„Administrator nicht bestätigt; neuer Versuch in 30 Sekunden.“, ergänzt um
Schritt und Versuchsnummer. Dies gilt für WSL und Netzwerk gleichermaßen.
Nur die Administratoranforderung wird wiederholt; erledigte Modell- und
Installationsschritte werden deswegen nicht erneut ausgeführt.

Ein Klick auf **„Nein“** kann denselben Windows-Code liefern wie eine nicht
rechtzeitig bestätigte Abfrage. Diese Fälle werden daher gemeinsam behandelt.
Zum endgültigen Beenden in der Wartepause im Installer auf **„Abbrechen“**
klicken. Bereits übernommene Modelle und Zwischenkopien bleiben erhalten.
Der Abbruchmarker ist an den aktuellen Lauf gebunden. Während des eigentlichen
Windows-Sicherheitsdialogs bleiben dessen Windows-Bedienelemente maßgeblich.

Die Windows-Zustimmung bleibt erforderlich. Der Installer startet die erhöhten
Helfer mit demselben Shell-/runas-Mechanismus direkt über .NET, damit native
Fehlercodes erhalten bleiben. Andere Startfehler und tatsächliche Fehler nach
bereits erteilter Zustimmung werden nicht endlos wiederholt. Eine erforderliche
Neustart-Rückgabe 3010 wird weiterhin getrennt behandelt. Nach Zustimmung ist
keine eigene feste Laufzeitgrenze für den Helfer gesetzt.

Quellen: [Windows ShellExecuteEx](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexa),
[PowerShell-Quellcode zum Shell-Start](https://github.com/PowerShell/PowerShell/blob/v7.6.9/src/Microsoft.PowerShell.Commands.Management/commands/management/Process.cs).

## Prüfstand dieser Ausgabe

Version **1.12** behebt den Startabbruch aus 1.10 und 1.11 mit der Meldung,
der Wert „Archiv“ könne nicht in `System.Int32` konvertiert werden. Ursache
waren typografische einfache Anführungszeichen im neuen Hinweistext der
Startseite: Sie zerlegten einen syntaktisch gültigen PowerShell-Aufruf in
falsche Argumente. Innere doppelte ASCII-Anführungszeichen beheben den Fehler.

Der neue Argumenttest reproduziert den Fehler aus beiden veröffentlichten
EXE-Nutzlasten. Mit der Korrektur bindet er alle **66 tatsächlichen Aufrufstellen**
für Texte und Steuerelemente an deren ursprüngliche typisierte Parameter.
Er prüft außerdem alle sechs Katalogmodelle und die Übernahme der neuen
Optionen aus alten und neuen Einstellungen. Nur die Forms-Konstruktion wird
simuliert; dies ersetzt keinen praktischen Windows-GUI-Test. Modellquellen,
KI-Laufzeit und die übrigen Installerfunktionen bleiben gegenüber 1.11 gleich.

Version **1.11** ergänzt die oben beschriebene Wiederholung und den gezielten
Abbruch in der Wartepause. Die Modelle, deren Quellen und die KI-Laufzeit werden
gegenüber 1.10 nicht geändert. Die Wiederholung und Zeitabstände sind unter
Linux mit simulierten UAC-Antworten und ohne echte Wartezeiten geprüft;
eine tatsächliche Windows-UAC-Prüfung dieser Ausgabe steht noch aus.


Version **1.10** setzt die oben beschriebenen Optionen und die lokale
Quellenvorauswahl um. Die Versionsnummer wird als Haupt- und laufende Unterversion
geführt; die Windows-Dateiversion lautet **1.10.0.0**. Alle sechs bisherigen
Modellvarianten und ihre Downloadrevisionen bleiben erhalten.


Version **1.9** korrigiert die Platzprüfung bei Wiederaufnahme und Reparatur.
Die bereits belegten Modellkopien werden nicht nochmals als freier Platz
verlangt. Der Installer liest die unveränderten WSL-Prüfnachweise, berücksichtigt
nur zusätzliche Dateien und plant lokale Netz-Zwischenkopien nur für Dateien,
die in WSL noch benötigt werden. Laufwerke für Modellarchiv, Windows-Programm,
Zustandsdaten und den tatsächlich registrierten WSL-Datenträger werden getrennt
geprüft; Anforderungen auf demselben Laufwerk werden addiert. Auch freier Platz
innerhalb von WSL wird geprüft. Eine vorbereitete Laufzeit erhält 5 GiB zusätzliche
Arbeitsreserve, eine neue oder unvollständige weiterhin 35 GiB. Der Ansatz für
WSL-Wachstum auf dem Windows-Datenträger bleibt konservativ.
`%LOCALAPPDATA%\kienzledoku-server\disk-space.json` und das Protokoll enthalten
Bedarf, freien Speicher, wiederverwendeten Bestand und die verwendete Reserve.

Eine nicht bestätigte Windows-Administratoranforderung (Fehler 1223: Abbruch
oder Zeitablauf) nennt den betroffenen Schritt ausdrücklich. Die Sicherheitsabfrage
für Firewall und Portweiterleitung muss auf dem Windows-Desktop bestätigt werden.
Der Installer behält außerdem den Prozesshandle und wartet vor der Ergebnisauswertung
auf das Prozessende. Ein fehlender Exitcode wird nicht mehr in 0 umgewandelt; ein
expliziter Fehlerstatus bleibt eine konkrete Fehlermeldung und wird nicht nochmals
als fehlender Abschluss bezeichnet.

Das vom Benutzer am **04.11.2026** gelieferte Windows-Protokoll belegt für **1.8.1**:
18 erfolgreiche synthetische Audioketten über alle sechs Modelle ohne Fallback,
Rückkehr zu Gemma 12B Q8 parallel mit Whisper und pyannote sowie einen Kontextlauf
mit 24.282 Eingabetoken. Erst danach wurde die Administratoranforderung für die
Netzwerkfreigabe nicht bestätigt. Die LAN-Einrichtung wurde in diesem Lauf daher
nicht erfolgreich abgeschlossen. Die späteren Reparaturversuche scheiterten an
der hier korrigierten erneuten Vollplatzforderung. Der Nachweis ist als
`evidence/windows-user-verification-2026-11-04.json` zusammengefasst; es handelt
sich um das Benutzerprotokoll, keine eigene Windows-Ausführung des Build-Agenten.


Version **1.8.1** ergänzt drei Gemma-4-Modelle zusätzlich zu allen drei bisherigen
Qwen-Modellen. Downloadquellen, Revisionen, Größen und SHA256 sind fest
hinterlegt; die öffentlichen Hugging-Face-Metadaten wurden erneut geprüft.
Alle drei Gemma-Dateien waren bei dieser Prüfung ohne HF-Zugriffssperre
verfügbar; für pyannote wird der sichtbare Read-Token weiterhin benötigt.
Die nativen GGUF-Chatvorlagen unterstützen deaktiviertes Thinking mit dem
bereits gebundenen llama.cpp-Stand b9637 (aedb2a5).

Neue API-Modell-IDs: `gemma12_qat_q4`, `gemma12_q8`, `gemma26_qat_q4`.
Diese erscheinen mit ihren lesbaren Modellnamen unter `/v1/models` und in
der Commander-Statusanzeige. Explizite Gemma-Anfragen haben keinen stillen
Fallback auf ein anderes Modell. Modellarchiv, SSD-/Netzquellen und gespeicherte
Prüfnachweise verwenden die vorhandenen Verfahren.
Ein Windows-GPU-Durchlauf und neue Leistungsmessungen wurden beim Bau dieser
Ausgabe nicht durchgeführt.

Version **1.7** behebt den Abbruch „Die Eigenschaft SelectedItem wurde für
dieses Objekt nicht gefunden“ beim Übernehmen vorhandener Einstellungen aus
1.4/1.5. Eine Datenvariable namens `$default` überschrieb beim Skriptstart das
ComboBox-Steuerelement `$script:Default`, weil PowerShell nicht zwischen Groß-
und Kleinschreibung unterscheidet. Die Datenvariable hat nun einen eindeutigen
Namen. Ein Test führt die tatsächlichen Startanweisungen auf Skriptebene aus,
prüft den Erhalt des Auswahlfelds und die anschließende SelectedItem-Abfrage.
Mit dem entpackten Assistenten aus der veröffentlichten EXE 1.6 wird derselbe
Fehler reproduziert; die korrigierte Fassung besteht sechs Übernahmefälle.
Die Windows-Oberfläche selbst wurde dabei nicht ausgeführt.

Version **1.6** trennt das parallel vorgehaltene Modell vom Anfrage-Standard.
Eine eigene Auswahl erlaubt ein geeignetes installiertes Modell oder keines.
Die Auswahl bleibt beim erneuten Öffnen des Assistenten erhalten. Alte
Konfigurationen werden beim Übernehmen anhand ihres bisherigen Standardprofils
vorbelegt; ein serielles bisheriges Standardmodell führt zu keiner Vorhaltung.

`GET /v1/runtime/status` meldet weiterhin unter `loaded.llm`, was tatsächlich
geladen ist. Zusätzlich enthält die Antwort `resident_quality` für das
konfigurierte Parallelmodell, `loaded_llm_label` für den Modellnamen und
`loaded_llm_mode` für die tatsächliche Betriebsart. `GET /v1/models` und
`/v1/runtime/profiles` liefern je Eintrag außerdem `resident`, `loaded`, `default`
und `serial_available`. Beide Abfragen verwenden den Commander-Zugangstoken.
Der Client wird durch dieses Serverpaket nicht verändert.

Version **1.5** korrigiert die LAN-Freigabe bei öffentlichem Windows-Netzwerkprofil.
Auf dem Testrechner waren die Portweiterleitung und `/health` auf localhost
funktionsfähig, Ethernet aber als `Public` eingestuft. Die Regel aus 1.4 galt nur
für `Private,Domain`. Die Regel wird jetzt mit `Profile Any` und ausdrücklich
aktiviert angelegt; ihre Einschränkungen auf die ausgewählte IP, TCP 8185 und
`LocalSubnet` bleiben bestehen. Der administrative Installationsschritt übernimmt
dies automatisch. Anschließend wird die aktive Regel aus `ActiveStore` ausgelesen.
Die Prüfung vom Serverrechner wird im Protokoll als lokaler Test gekennzeichnet.

Für eine bereits installierte 1.4 ist die unmittelbare Korrektur in einer
**als Administrator geöffneten Windows-PowerShell** möglich:

```powershell
Set-NetFirewallRule -Name "kienzledoku-server-8185" -Profile Any
```

Ein Arbeitsverzeichnis `C:\Windows\system32` bedeutet nicht, dass die Konsole
erhöhte Rechte besitzt. „Windows System Error 5 / Zugriff verweigert“ beim
Ändern der Regel verlangt zuerst ein tatsächlich erhöhtes PowerShell-Fenster.

Version **1.4** hält das Installationsprotokoll auch auf der Ergebnisseite
sichtbar, bis der Assistent ausdrücklich geschlossen wird. „Ganzes Protokoll
öffnen“ zeigt die vollständige Datei. Pro Lauf bleiben zusätzliche Dateien
`engine-<Laufkennung>.stderr.log` und `.stdout.log` im Windows-Zustandsordner
`%LOCALAPPDATA%\kienzledoku-server` erhalten. `last-operation.json` verweist auf
diese Dateien. Der HF-Token wird in der angezeigten Fehlermeldung ausgelassen;
die zusätzlichen Prozessdateien erhalten dieselben privaten Zugriffsrechte wie
die Konfigurationsdateien.

Endet der Hintergrundprozess ohne Abschlussstatus, zeigt der Assistent nun
Exitcode (dezimal und hexadezimal), letzten Schritt und vorhandene Prozessausgaben.
`native-process.json` enthält den letzten externen Prozessaufruf. Erkannte
Programmfehler enthalten zusätzlich die letzten Programmausgaben. In WSL wird
bei Python-Fehlern `installation-error.json` mit Schritt, Befehl und Traceback
abgelegt. Ein unveränderter Fortschrittswert gilt nicht als Nachweis, dass ein
bereits beendeter Prozess noch läuft. Die Ursache des gemeldeten Abbruchs von
1.3 ist mit dem vorhandenen Protokoll noch nicht nachgewiesen.

Außerdem speichert 1.4 erfolgreiche Integritätsprüfungen von unveränderten
Modellen unter Windows und WSL. Die gespeicherten Nachweise gelten auch für
Whisper- und pyannote-Dateien. Die Abschlussprüfung der tatsächlichen Inferenz
ist davon unabhängig und bleibt auswählbar.

Version **1.3** korrigiert die eigentliche Ursache der wiederholten WSL-Abbrüche:
Die bisherige Prozessroutine setzte alle Argumente in Anführungszeichen.
Der WSL-Parser vergleicht Verwaltungsschalter jedoch als rohe Tokens; dadurch
wurde `"--version"` als Linux-Befehl behandelt und „keine installierten
Distributionen“ gemeldet. Nun werden nur leere Argumente und Werte mit Leerraum
oder Anführungszeichen geschützt. Schalter wie `--version`, `--import` und
`--distribution` bleiben unverändert. Pfade mit Leerzeichen bleiben geschützt.

Ein zusätzlicher Test kompiliert den unveränderten Funktionskörper von Microsofts
`ParseArgument` in einer portablen Testumgebung. Er reproduziert das vorherige
Fehlverhalten und prüft die tatsächlich erzeugten neuen Kommandozeilen. Das ist
eine Parserprüfung unter Linux, kein vollständiger Windows-/WSL-Test.
Quellen: [helpers.cpp](https://github.com/microsoft/WSL/blob/master/src/windows/common/helpers.cpp),
[WslClient.cpp](https://github.com/microsoft/WSL/blob/master/src/windows/common/WslClient.cpp).

WSL wird außerdem über den expliziten Windows-Systempfad aufgerufen. Die
Verwaltungsaufrufe und Installerversion stehen jetzt im Protokoll, damit eine
abweichende Befehlsübergabe oder veraltete Startverknüpfung sofort erkennbar ist.

Die WSL-Einrichtung prüft nach dem Bootstrap zusätzlich die erfolgreiche
WSL-Versionsausgabe; bereits vorhandenes WSL wird nicht erneut installiert.
Windows-Komponenten im Zustand „Neustart ausstehend“ lösen einen Neustarthinweis
aus. WSL-Verwaltungsausgaben werden als UTF-16LE gelesen; Linux-Programmausgaben
bleiben UTF-8. Ein benötigter Neustart ist ein eigener Status im Assistenten.
Neun gezielte Regressionstests bilden diese Abläufe mit simulierten Windows-
Antworten nach; die Zeichendekodierung wird mit einem echten lokalen Prozess geprüft.

Version **1.1** behebt den Abbruch mit „SeSecurityPrivilege“ beim Schützen der
Konfigurations- und Tokendateien. Statt `Set-Acl` schreibt die Routine nur die
geänderten Dateizugriffsrechte über die .NET-Dateischnittstelle. Eigentümer,
Gruppe und Auditregeln werden nicht angefasst. Lesen dürfen weiterhin nur
der aufrufende Benutzer, SYSTEM und Administratoren; das Ergebnis wird anhand
der tatsächlichen Dateizugriffsrechte überprüft. Für diesen Schritt sind keine
Administrator- oder Audit-Sonderrechte vorgesehen. Die WSL- und LAN-Einrichtung
fordert erforderliche Administratorrechte weiterhin gesondert an.

Die Korrektur aus Version 1.0.1 ist enthalten: Der Abbruch mit „ExpectedBytes /
System.Object[]“ unter Windows PowerShell 5.1 ist behoben. JSON-Modelllisten werden
ausdrücklich in einzelne Dateieinträge aufgelöst. Dies korrigiert auch die Audio-Bestandsanzeige und die
Berechnung benötigter Dateigrößen. Ein gezielter Test bildet das abweichende
5.1-Verhalten nach und reproduziert vor der Korrektur denselben Fehler.
Weitere Fehlerprotokolle enthalten außerdem Fehlerkennung und Skript-Aufrufstelle.

Zum Fortsetzen nach diesen Fehlern die **neue EXE 1.12** öffnen und dasselbe
Modellarchiv auswählen. Keine Deinstallation und kein Löschen der Modelle nötig.
Ein alter Startmenüeintrag kann noch die bisherigen Skripte starten; die neue EXE
aktualisiert sie bei „Server installieren/reparieren“.
Im Fenstertitel und in der Kopfzeile muss **1.12** stehen.

Lokal geprüft: Python-Serverregressionen, beide Betriebsarten, Rückkehr nach
Modellwechsel, Authentifizierung, Worker-Sockets, Integritätsprüfung, WSL-
Konfiguration, PowerShell-Syntax und realer kleiner HTTPS-Download mit Teildatei.
Die EXE wird mit NSIS auf Linux gebaut und anschließend entpackt auf Vollständigkeit
kontrolliert. Es wird beim Erstellen kein produktiver KI-Server installiert.

**Für 1.12 noch nicht ausgeführt:** Start der Windows-Oberfläche und praktische
Wiederaufnahme mit realer WSL-Platzprüfung, den neuen Modelloptionen,
Bereinigung, UAC, Firewall und Autostart.
Die Korrekturen wurden mit lokalen Dateiprüfungen und simulierten Windows-/WSL-
Antworten geprüft. Der erfolgreiche Benutzerlauf aus 1.8 ersetzt diese Prüfung
der neuen Windows-Steuerung nicht. Nicht alle Windows-Versionen sind praktisch geprüft.

Die integrierte Abschlussprüfung verarbeitet synthetische Sprache durch ASR,
Sprechertrennung und jedes ausgewählte LLM, prüft Rückkehr und Objektidentität,
Tokenpflicht und Speicherzustand. Ein stiller Modellfallback gilt dabei als
Fehler. Bei abgewählter Abschlussprüfung wird keine erfolgreiche Inferenzprüfung
behauptet. Protokolle und Ergebnisse befinden sich unter
`%LOCALAPPDATA%\kienzledoku-server` und in WSL unter `/var/lib/kienzledoku-server`.

## Quellen und Build

Die zentrale Datei `VERSION` bestimmt EXE-/ZIP-Namen, Assistent und
Installationsnachweise. Benutzerfestlegung für weitere veröffentlichte Änderungen:
laufende Unterversionen: nach **1.12** zunächst **1.13**, dann 1.14 usw.

`models.json`, `audio-files.json` und `ubuntu.json` enthalten feste Quellen,
Revisionen, Größen und Prüfsummen. Quellenherkunft: `evidence/source-provenance.json`.
Der Server basiert auf dem bestehenden lokalen Kienzledoku-Installer; Änderungen
für WSL, getrennte Paketierung und residenten Betrieb liegen ausschließlich hier.

Build mit Python 3 und NSIS 3:

```bash
python3 build/build.py --makensis /PFAD/ZU/makensis
```

Tests:

```bash
PYTHONPATH=linux/runtime:linux:tests python3 -m unittest discover -s tests -v
pwsh -NoProfile -File tests/test_core.ps1
pwsh -NoProfile -File tests/test_core.ps1 -Network
pwsh -NoProfile -File tests/test_json_compat.ps1
pwsh -NoProfile -File tests/test_wsl_bootstrap.ps1
pwsh -NoProfile -File tests/test_wizard_arguments.ps1
pwsh -NoProfile -File tests/test_wizard_migration.ps1
pwsh -NoProfile -File tests/test_model_options.ps1
pwsh -NoProfile -File tests/test_admin_retry.ps1
pwsh -NoProfile -File tests/test_private_files.ps1
python3 build/test_wsl_parser.py --pwsh /PFAD/ZU/pwsh
```

Die endgültige Windows-Prüfung muss mit Windows PowerShell 5.1 und realer NVIDIA-
GPU erfolgen. PowerShell 7 unter Linux prüft hier die übertragbaren Kernfunktionen
und Syntax, ersetzt aber keine Windows-Ausführung.
Der zusätzliche Parsercheck benötigt Python 3, PowerShell und einen C++17-Compiler
(`g++`) auf dem Buildrechner; diese Werkzeuge sind keine Windows-Installationsvoraussetzung.
`test_private_files.ps1` prüft echte Dateiberechtigungen ausschließlich unter
Windows. Unter Linux meldet es ausdrücklich SKIP und zählt nicht als bestanden.
Unter Windows PowerShell 5.1 kann es mit `powershell.exe -NoProfile -File
tests\test_private_files.ps1 -RequireWindows` ohne Administratorrechte ausgeführt werden.

## Modellwechsel und KienzleBench in Version 2.2.3

In Record können Sie für eine neue Zusammenfassung eines vorhandenen Transkripts ein installiertes Modell wählen. Das resident konfigurierte Modell ist vorausgewählt. Bei der automatischen Speicherstrategie gibt der Commander zuerst das bisherige LLM frei. Auf der Ziel-GPU vergleicht er den freien Speicher mit dem gemessenen Bedarf des neuen Modells plus 1.024 MiB. Alternativ können Sie beim Modellwechsel die Audio-Modelle jedes Mal gemäß ihrer Betriebsart entladen lassen.

Für die Sprechertrennung gibt es drei Betriebsarten. **Immer geladen** hält pyannote bei der Nachanalyse bereit. **Zusammen mit Whisper** koppelt die Ladezeit an Whisper. **Seriell** lädt pyannote für die Sprechertrennung zwischen Transkription und Zusammenfassung. KienzleBench 1.4 kann für eine Messung ausdrücklich das Entladen von pyannote anfordern. Bei Sitzungsende oder Ablauf der Sitzungsfrist stellt der Commander den regulären Betrieb wieder her.

Unter **Sehr gründlich** steht außerdem Qwen4 35B-A3B UD-IQ4_XS ohne MTP zur Wahl. Die gemessene Prozessspitze beträgt 19.714 MiB. Für UD-Q4_K_M mit integriertem MTP werden mehr als 24 GB VRAM empfohlen.

Beim erneuten Setup können Sie vorhandene, abgewählte Dokumentationsmodelle einzeln zur Bereinigung markieren. Nach Ihrer Bestätigung und erfolgreicher Installation prüft der Installer die Dateien in WSL vor dem Entfernen. Das Windows-Modellarchiv, gemeinsam genutzte Dateien und eigene Änderungen bleiben erhalten.
