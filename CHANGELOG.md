# Änderungsprotokoll

## [KienzleDoku 2.2.3 für Windows, Linux und macOS](https://github.com/thomaskien/kienzledoku/releases/tag/v2.2.3) — 31.12.2026

**Aktualisieren Sie Commander und Record zusammen.** Sichern Sie die Einstellungen und Serverdaten vor dem Update. Wenn Sie Datenpflege verwenden, aktualisieren Sie zuerst den Dienst auf 1.1.1. Prüfen Sie die Zugriffsregel der iPad-Verwaltung. Ohne Beschränkung können alle Rechner mit Zugriff auf den Dienst praxisweit iPads hinzufügen oder löschen.

### Record und Commander

- **Dosierungen prüfen.** Record zeigt lokale Vorschläge für möglicherweise falsch erkannte Dosierungen. Erst nach Bestätigung oder eigener Bearbeitung ändert sich der Text. Eine Änderung lässt sich rückgängig machen. Beide Standardvorlagen verzichten auf die bisherige automatische Korrekturanweisung. Eigene Vorlagen bleiben erhalten.
- **Mehr Zusammenhang für Whisper.** Für deutsche Aufnahmen lässt sich der Vorlauf am Commander auf 0,7, 2, 4, 6 oder 8 Sekunden einstellen. Die Voreinstellung beträgt 4 Sekunden. Bei mehrsprachigen Aufnahmen und älteren Commandern ohne diese Option bleiben es 0,7 Sekunden.
- **Sozialanamnese.** Das neue Feld folgt auf die Anamnese und ist anfangs ausgeschaltet. Die bisherige Feldauswahl bleibt erhalten. Bei strukturierter Übergabe verwendet Record für eine ausgefüllte Sozialanamnese `SOZ`. Sonografie behält `SON`. Bei einem Einzelblock gilt weiter dessen Kürzel.

### Windows

- **WSL-Übernahme.** Das Setup prüft vor der Migration den Zustand des Dienstes, die Zuordnung der virtuellen Festplatte und die Rechte des Dienstkontos. Es sichert die Kopie gegen gleichzeitige Änderungen ab und vergleicht die Prüfsumme. Die ursprüngliche Platte bleibt erhalten. Bei unklarer Zuordnung vermeidet das Setup das Überschreiben möglicher Nutzdaten.
- **Neuinstallation.** Die gesondert zu bestätigende Serverbereinigung bereitet eine leere WSL-Installation vor. Bestehende WSL-Platten und das Windows-Modellarchiv bleiben bestehen.
- **Modelle.** Neue Downloads bleiben standardmäßig zusätzlich unter `C:\kienzledoku\Modelle` oder auf dem gewählten Laufwerk. „Nur in WSL behalten“ entfernt die neuen Windows-Kopien nach bestätigter Übertragung. Beim Update bleibt die gespeicherte Auswahl erhalten.
- **Abschlussprüfung.** Der zusätzliche Langtexttest entfällt. Die Prüfung der Audiokette bis zur Dokumentation und zurück zur Spracherkennung bleibt erhalten. Nach einem Abbruch genau beim Langtexttest genügt ein erneuter Start mit 2.2.3 ohne Serverbereinigung.
- **Diagnose.** Fehler bleiben nach einem Neustart abrufbar. Das Diagnose-ZIP enthält die vollständigen lesbaren Installations- und Dienstprotokolle. Erkannte Zugangsdaten werden beim Schreiben und beim Export maskiert. `Protokolle.json` dokumentiert fehlende oder ausgelassene Dateien.

### Module und Plattformen

- **OCR 4.1.2** lässt die gesamte Prüfliste scrollen. „Übernehmen“ bleibt sichtbar.
- **Datenpflege 1.1.1** vereinfacht das Bearbeiten von Telefonnummern und E-Mail-Adressen. Die Hauptnummer steht in T2med an erster Stelle. Gelöschte Kontakte lassen sich bis zum nächsten Schritt zurückholen.
- **Linux und macOS** enthalten die gemeinsamen Änderungen seit der letzten öffentlichen Version 2.1.5. Gegenüber dem jeweiligen Testpaket 2.2.0 wurde die Version von Installer, Record und Commander auf 2.2.3 vereinheitlicht.

[Installationsanleitung](docs/installation.md) · [macOS 2.2.3](https://github.com/thomaskien/kienzledoku/tree/e45a7c2acc82a327936c0e38d523086127bf8713) · [Linux 2.2.3](https://github.com/thomaskien/kienzledoku/tree/68c4503340c47ad92a924441311a62bc28a015ba) · [Windows 2.2.3](https://github.com/thomaskien/kienzledoku/tree/d8b54ee42bf8bb0928531cd0f770f74594cea815)

## [Windows 2.1.6 · Linux und macOS 2.1.5](https://github.com/thomaskien/kienzledoku/releases/tag/v2.1.6) — 20.12.2026

**Bei Nutzung der Datenpflege zuerst den Server auf 1.1.0 aktualisieren**, danach die Arbeitsplätze auf Connect 2.2.0. Bei einer Neueinrichtung ist die IP-Beschränkung der iPad-Verwaltung ausgeschaltet. Ohne Beschränkung kann jeder Rechner mit Zugriff auf den Dienst ohne Verwaltungs-PIN iPads für die gesamte Praxis hinzufügen oder löschen. Bestehende Beschränkungen bleiben beim Update voreingestellt.

### Windows 2.1.6

- **Commander im Praxisnetz.** Auf Windows 11 ab Build 22621 hört der Commander bei LAN-Freigabe direkt in WSL auf localhost und der ausgewählten IPv4-Adresse. TCP 8185 und die Adressen der Arbeitsplätze bleiben gleich. Das Setup entfernt die eindeutig zugeordnete alte Windows-Weiterleitung und prüft die Windows- und Hyper-V-Freigaben. Der lokale Modus bleibt auf localhost beschränkt.
- **Update und Fehlerdiagnose.** Der Assistent prüft lokale und LAN-Antworten getrennt. Bei einer fehlgeschlagenen LAN-Abschlussprüfung lässt sich der Schritt erneut versuchen. Für das Diagnose-ZIP wählen Sie Ordner und Dateinamen.

### Linux und macOS 2.1.5 sowie gemeinsame Änderungen seit 2.1.1

- **Datenpflege und Connect.** Connect 2.2.0 verwaltet iPads gemeinsam über die HTTPS-Adresse des Datenpflege-Servers. Das Standardgerät wird pro Arbeitsplatz gewählt. Die optionale Beschränkung der Verwaltung akzeptiert einzelne IP-Adressen und Netze. Die Kopplung der iPads und die Prüfung beim Patientenaufruf bleiben bestehen.
- **Linux.** Der Installer unterstützt die Übernahme vorhandener Einzelinstallationen von Datenpflege und SumUp. Eine Änderung der Zertifikatsbindung erfordert eine Bestätigung.
- **macOS.** Der Assistent bietet am Ende „Installer beenden“ oder „Weitere Änderungen“ an. Beide DMGs enthalten die Befundwand 1.6.4. Linux und macOS 2.1.5 entsprechen funktional jeweils 2.1.4.
- **Windows.** Der Server läuft als Dienst unabhängig von der Anmeldung. Die Installation kann die bestehende WSL-Umgebung übernehmen. Record behält ein gespeichertes Mikrofon und einen neu eingegebenen Commander-Zugang bei der Prüfung. Die Einrichtung der SMS-Verknüpfung und die Überprüfung der Firewallregeln wurden korrigiert.

### Seit dem gemeinsamen Release 1.9.2

- **Einrichtung.** Der gemeinsame Assistent bietet eine Vorauswahl für Arbeitsplatz, Praxisserver und KI-Server. Er prüft Anschlüsse und zeigt die geplanten Änderungen vor dem Start. Connect unterscheidet Arbeitsplatz und Dienst. Bei der T2med-Einrichtung werden FHIR- und CDN-Zertifikate zur ausdrücklichen Prüfung vorgelegt.
- **Record.** Der Globus schaltet die aktuelle Sitzung auf Mehrsprachig um. Für Deutsch und Mehrsprachig lassen sich Pausendauer und Dokumentationsprompt getrennt einstellen. Der Standardprompt enthält eine Dosierungsregel.
- **[Commander Universal](docs/universal.md).** Unter `/universal/v1` stehen Chat, Streaming, JSON-Schema und WAV-Transkription mit Vorrang für Record bereit. Der Zugang verwendet den Tokenschutz des Commanders. Ohne Tokenschutz kann jedes Gerät mit Netzwerkzugriff Aufträge senden.
- **Module.** Die Pakete enthalten unter anderem OCR 4.1.1, Datenpflege 1.1.0, Befundwand 1.6.4, SumUp 1.5.2, SMS 2.1.2 und Diktat. KienzleBench 1.4 wird mit Record oder Commander installiert.

## [2.1.1 — Linux](https://github.com/thomaskien/kienzledoku/releases/tag/v2.1.1) — 19.12.2026

- Die Befundwand 1.6.4 verwendet eine eigene Apache-Instanz auf der gewählten HTTPS-Adresse, standardmäßig auf Port 8445. Andere Webserver können die Ports 80 und 443 weiter nutzen. Der interne Dienst hört auf `127.0.0.1:18765`.

## 1.9.2 — Linux, Windows und macOS, 07.12.2026

- **Modellauswahl in Record.** Jede neue Aufnahme beginnt mit dem residenten Modell. Im Feld „Verarbeitung“ stehen Qualitätsstufe und Modellname. Mit „Neu zusammenfassen“ lässt sich dasselbe Transkript auch mit mehreren Modellen derselben Stufe auswerten.
- **Speicher beim Modellwechsel.** Bei einer Nachanalyse prüft der Commander nach dem Entladen des bisherigen LLM, ob das angeforderte Modell neben den Audio-Modellen Platz hat. Linux und Windows berücksichtigen den freien Speicher der Ziel-GPU, der Mac den gemeinsamen Arbeitsspeicher und den Speicherdruck. Im Installer lässt sich alternativ die Freigabe bei jedem Modellwechsel wählen. Die konfigurierte Ladestrategie für Whisper und pyannote gilt dabei weiterhin.
- **Neue Modellvariante.** Unter „Sehr gründlich“ steht Qwen4 35B-A3B UD-IQ4_XS ohne MTP zur Wahl. Für UD-Q4_K_M mit MTP empfehlen die NVIDIA-Installer mehr als 24 GB Grafikspeicher.
- **Modelle aufräumen.** Bei einer erneuten Installation lassen sich abgewählte LLM-Dateien einzeln zum Löschen markieren. Der Installer fordert eine Bestätigung an und schützt gemeinsam benötigte Dateien.
- **KienzleBench 1.4** liegt allen Paketen bei. Die Option „pyannote für den Benchmark entladen“ hält den Speicher der Sprechertrennung für GP60, Whisper und den Wärmetest frei. Bei Abschluss, Abbruch oder Ablauf der Sitzung stellt der Commander den vorherigen Ladezustand wieder her. Ohne Häkchen gilt die normale Ladestrategie.

## 1.9.1 — macOS, 06.12.2026

- Der Commander-Installer schließt die Einrichtung von Bonsai 2 und Qwen4 ab. Beim Bereinigen bleiben die aktiven Modelllaufzeiten und die für Whisper benötigten VAD-Dateien erhalten.

## 1.9 — Linux, Windows und macOS, 05.12.2026

- Beim Start aus T2med holt Record das Aufnahmefenster in den Vordergrund. Vor der Übernahme in die Akte bestätigen Sie, dass Sie den aktuellen Entwurf geprüft haben. Nach einer Fortsetzung der Aufnahme oder einer neuen Zusammenfassung ist die Bestätigung erneut erforderlich.
- Für „Sehr gründlich“ kamen Bonsai 2 27B PTQ1_0 ohne Thinking, Qwen4 35B-A3B UD-IQ3_XXS ohne MTP und Qwen4 35B-A3B UD-Q4_K_M mit MTP hinzu.

## 1.8.10 — macOS, Linux und Windows, 29.11.2026

- **macOS** – „KienzleBench starten“ öffnet KienzleBench 1.3 direkt aus den Record-Einstellungen im Standardbrowser. Beide DMGs enthalten die Universal-App mit integriertem Benchmark für Intel und Apple Silicon.
- **Linux** – Nach einer Client-, Server- oder kombinierten Installation startet der Befehl `kienzlebench` den Benchmark. Im Record-Client ist er auch über die Einstellungen erreichbar. Die Serverprüfung wartet bei einem Whisper-Modellwechsel auf einen stabilen Zustand und prüft Large v3 und Turbo nach der Rückkehr aus dem Standby.
- **Windows** – Der Assistent zeigt am Tokenfeld und in der Zusammenfassung, wann die lokale Sprechertrennung einen Hugging-Face-Lesetoken braucht. Vollständige lokale Modelle oder Modellarchive lassen sich ohne Token verwenden. Der Installer verarbeitet leere Token-Dateien korrekt und zeigt bei einem frühen Serverabbruch den Exitcode und die Fehlermeldung.

## 1.8.9 — Windows

- Die Abschlussprüfung unterstützt den aktuellen Status von Whisper Large v3 und Turbo. Sie erkennt die Rückkehr aus dem Standby und meldet einen unerwarteten Prozess- oder Modellwechsel mit der konkreten Ursache.

## 1.8.8 — macOS, Linux und Windows

- KienzleFon kann die Sprachaktivitätserkennung für einzelne Whisper-Aufrufe einschalten. Bei reiner Stille meldet der Commander `vad_no_speech` und liefert ein leeres Transkript. Die Zeitangaben beziehen sich auf die ursprüngliche Aufnahme.
- Unter Linux und Windows/WSL ist diese Option für Whisper Large v3 und Turbo bei Neuinstallationen und Updates verfügbar.

## 1.8.7 — macOS, Linux und Windows

- Die Installer für macOS und Windows bieten dieselben neun Dokumentationsmodelle wie Linux. Auf dem Mac bleibt Gemma 4 26B-A4B auswählbar. Gemma 4 31B entfällt auch beim Laden einer gespeicherten Auswahl. Unter Windows ist Gemma 4 E4B QAT Q4_0 in der Qualitätsstufe Basis auswählbar.
- Unter Windows richtet der Installer KienzleBench 1.3 bei Client-, Server- und kombinierter Installation im Startmenü ein. Der Ubuntu-Installer erhielt eine eigene Versionsangabe.

## 1.8.6 — 27.11.2026

- Der Commander meldet das vom Worker bestätigte Whisper-Modell und den beobachteten Speicherbedarf je Komponente und GPU.
- KienzleBench 1.3 liegt allen Installern bei. Der kopierbare Bericht enthält getrennte Messreihen für seriellen und parallelen Betrieb sowie den Wärmetest. Die Mac-Beilage läuft auf Intel und Apple Silicon.

## 1.8.5 — Mac-Commander

- Die Modellauswahl umfasst alle zehn auf dem M4 vermessenen LLM-Profile. Gemma 4 E4B, 26B-A4B und 31B in QAT Q4_0 sind optional auswählbar. Bei den beiden großen Modellen zeigt der Installer die eingeschränkte Formattreue im langen GP60-Fall und berücksichtigt die beobachtete RAM-Reserve.

## 1.8.4 — Windows

- Whisper, Sprechertrennung und lokales Dokumentationsmodell können dieselbe oder unterschiedliche NVIDIA-GPUs unter WSL2 nutzen. Bei einer Aktualisierung übernimmt der Installer die vorhandene Zuordnung.
- Die Modellauswahl zeigt die Dateigröße, die gemessene VRAM-Spitze und eine Schätzung für jede zugewiesene Karte im gewählten Betriebsmodus.

## 1.8.4 — macOS und Linux

- Der Mac-Commander zeigt bei der Modellauswahl den gemessenen Speicherbedarf auf dem M4 und die RAM-Richtwerte für seriellen und parallelen Betrieb. Er berücksichtigt das aktive LLM jeder Qualitätsstufe, die Whisper-Variante und die Ladeweise der lokalen Sprechertrennung.
- Separate GPU-Auswahl für Whisper, pyannote und LLM mit dauerhafter Zuordnung per Geräte-UUID.
- Large v3 und Large v3 Turbo stehen in INT8/FP32 auf allen unterstützten Karten zur Wahl. Der Linux-Katalog ergänzt Gemma 4 E4B QAT Q4_0.
- Die Modellliste zeigt gemessenen VRAM-Bedarf und markiert Überschreitungen der physischen Kartengröße. Die Entscheidung über Modelle und Speicherbetrieb liegt beim Benutzer. [VRAM-Rechner](https://kienzledoku.de/benchmarks.html#vram)

## 1.8.3 — macOS, Windows und Linux

- In den Record-Einstellungen öffnet „Testpatient öffnen“ die fiktive Akte von Toni Testpatient. Das Diktat lässt sich über den eingerichteten Commander transkribieren und dokumentieren. Die Testsitzung greift nicht auf T2med zu.
- Linux- und Windows-Client, native Aufnahmefenster und Installer tragen den gemeinsamen Versionsstand 1.8.3. Der Windows-Installer meldet den betroffenen Installationsschritt und bietet kopierbare Fehlerdetails.
- macOS enthält in beiden DMGs die Universal-App für Intel und Apple Silicon. Sie benötigt externes CPython 3.12 und öffnet Record und Connect. Das zweite DMG enthält zusätzlich den Commander-Installer für Apple Silicon ab macOS 14 mit mindestens 16 GB gemeinsamem Arbeitsspeicher.
- Der Mac-Client übernimmt vorhandene Einstellungen. Über „Client deinstallieren …“ lässt sich die App in den Papierkorb verschieben. Einstellungen und gespeicherter Commander-Zugang können auf Wunsch mit entfernt werden.

## 1.8.2 — 2026-11-18 (Linux)

- Ubuntu 26.04 LTS x86_64 zusätzlich zu 24.04 im gemeinsamen Textinstaller.
- Geprüfte eigene Python-3.12-Laufzeit auf 26.04 für VAD, Whisper und
  Sprechertrennung; Ubuntu-System-Python bleibt unverändert.
- Passende NVIDIA-Paketquelle und CUDA Toolkit 13.4 für 26.04.
- Python-Umgebungen nach Betriebssystemwechsel prüfen/reparieren; llama.cpp
  bei verändertem Ubuntu-/Compilerstand neu bauen. Modelle und Konfiguration erhalten.
- Nur Linux-Paket; Windows und macOS bleiben unverändert bei 1.8.1.


## 1.8.1 — 16.11.2026

- Benchmarksteuerung folgt dem normalen optionalen Commander-Tokenschutz;
  keine zusätzliche Tokenpflicht mehr. Standardmäßig bleibt der Schutz aus.
- Sprechertrennung wahlweise auf einem anderen Commander; ASR, Dokumentation
  und Sprechertrennung lassen sich mit passenden Serverrollen verteilen.
- Aktuelle GPU-Temperatur rechts in der Statusleiste, eine Anzeige pro Commander.
  Gemeinsame Adressen werden zusammengefasst, fehlende/veraltete Werte ausgeblendet.
  macOS liest verfügbare aktuelle CPU-/GPU-Sensoren über Apple SMC ohne Zusatzdienst.
- Gemma 4 E2B QAT Q4_0 ergänzt; Qwen3.5 4B Q4 auch für 4-GB-Grafikkarten freigegeben.
  Whisper Large v3 Turbo int8 ist auswählbar (auf Apple Silicon MLX 8 Bit).
  Das 4-GB-Profil nutzt verschärft serielle Verarbeitung und serielle Diarisierung.
- Alle Installer zeigen ein graues Commander-Adressbeispiel. Vorhandene
  Modelleinstellungen, Verbindungen und freiwilliger Tokenschutz bleiben erhalten.

## 1.8 — 16.11.2026

- Pyannote-Telemetrie vor Import, Modellvorbereitung und Workerstart deaktiviert.
- Linux/WSL: WAV-Diarisierung direkt im RAM, ohne temporäre Audiodatei.
- Mehrdeutige Patientenzuordnungen werden abgelehnt. Bestätigte T2med-Speicherung
  bleibt auch bei einem Fehler der Abschlussanzeige gegen Wiederholung gesperrt.
- Vollständige Python-Server-Locks mit Hashprüfung, tatsächlichem Paketvergleich
  und exportierbarem Softwareinventar; bisherige pauschale Cache-Stempel entfallen.
- Vorbereitung für Kienzlebench: Hardware-/Modellinventar, aktuelle Temperaturen
  auf Anfrage und authentifizierte temporäre Benchmarksteuerung mit Rückkehr zur
  bisherigen Modellvorhaltung. Kein Temperatursampler und keine Benchmarkoberfläche.
- Bestehende Aufnahmen, Layouts, Verbindungen und optionale Commander-Anmeldung
  bleiben erhalten. Transportverschlüsselung folgt separat.


## 1.7.6 — 15.11.2026

- Connect ist bei neuen Clientinstallationen auf macOS, Linux und Windows
  einheitlich voreingestellt. Updates übernehmen vorhandene Einstellungen;
  auch ältere Konfigurationen mit impliziter Direktverbindung bleiben direkt.
- MIT-Lizenz unverändert in allen Installationspaketen und installierten
  Programmverzeichnissen mitliefern. Keine weiteren Funktions- oder UI-Änderungen.

## 1.7.5 — 15.11.2026

- Windows: kompakte Dienststatusanzeigen im Mac-/Linux-Stil statt gleich breiter
  Rasterfelder. Bei Platzmangel zuerst Version und Autorenname ausblenden;
  verbleibende Texte bei Bedarf mit vollständigem Tooltip kürzen. Kein Umbruch
  der Statuszeile. Mac-/Linux-Darstellung bleibt erhalten.
- Aufnahme-Einstellungen: Stilleschwellen-Regler direkt im laufenden Pegelbalken.
  Gemeinsame dBFS-Skala, vollständig transparente Reglerbahn und transparenter
  Griff mit Umriss, damit der Pegelausschlag sichtbar bleibt.
- Audio: zusätzliche adaptive Pegelschwelle entfernt. Blockbildung auch ohne
  vorher erkannte Sprache spätestens nach 20 Sekunden; VAD überspringt weiterhin
  reine Stille. Vor-/Nachlauf, Zeitachse und Client-Einstellungen bleiben erhalten.
- Mac: Startfehler beim Abruf der Commander-Einstellungen sichtbar erklären,
  einschließlich abgelehntem Token. Keine automatische Wiederholung von Aufträgen.
- Gemeinsamer Versionsstand für Mac, Linux und Windows; aktive Versionsanzeigen
  in Einstellungen, nativen Fenstern und Installer angeglichen.

## 1.7.4 — 14.11.2026

- Windows: fehlende Microsoft-C++-x64-Laufzeit für ONNX/VAD automatisch von
  Microsoft beziehen, Signatur prüfen und mit sichtbarem Status installieren.
- VAD vor der Serverinstallation und vor dem Clientaustausch prüfen;
  ursprüngliche Fehlerausgabe und erforderliche Neustarts verständlich anzeigen.
- Fehlende Windows-Abhängigkeit `pyreadline3` ergänzen. Der Cross-Build prüft
  alle Python-Abhängigkeiten mit Windows-Markern, Versionen und Python-Anforderungen.
- Mac/Linux auf den gemeinsamen Clientstand nachziehen: Commander-Einstellungen
  und präzisere VAD-Diagnose. Mac-Statuslayout aus 1.7.1 erhalten; die Anpassung
  gegen Windows-Umbrüche nur auf Windows anwenden. Keine neue
  Modell-/Serververarbeitung; gemeinsame Versionsnummer 1.7.4.

## 1.7.3 — Windows, 14.11.2026

- Serverinstallation: Abschlussfunktion bleibt nach der Programmeinrichtung verfügbar;
  Fehler „Complete-CodeUpdate wurde nicht erkannt“ behoben.
- Updatebereinigung nach erfolgreicher Serverprüfung, einschließlich zugeordneter
  Sicherungen vorheriger fehlgeschlagener Abschlussversuche.
- Promptvorlage unter Windows ausdrücklich als UTF-8 lesen; eindeutig erkannte
  beschädigte Standardtexte korrekt vorbelegen, individuelle Anpassungen bewahren.
- Regression mit der ausgelieferten 1.7.2 reproduziert; erfolgreicher Ablauf sowie
  Umlautanzeige, Standardknopf und Konfigurationsübernahme geprüft.

## 1.7.2 — Windows, 14.11.2026

- Sichtbare Vorbereitung und gemeinsamer grafischer Installer im Mac-Aufbau.
- Commander verpflichtend; Vorgabe für neue externe Clients: 10.0.83.140:8185.
- Vorhandene Konfiguration, Modellstufen und Tokens im Wizard übernehmen;
  optionaler zweiter LLM-Commander und alle bisherigen WSL-Speichermodi.
- Downloadfortschritt, sichere Konfigurationsübernahme und erneuter Versuch nach Fehlern.
- Statusanzeigen bleiben einzeilig; Mindestbreite, Ellipse und vollständige Tooltips.
- Produktiver Hersteller-Key privat kompiliert; Deinstaller einschließlich optionaler
  Entfernung der eigenen WSL-Umgebung enthalten.
- Nur Windows neu ausgeliefert. Native Installation testet der Benutzer.

## 1.7.1 — 14.11.2026

- Mac: Nicht registrierte alte App-Sicherungen verhindern den Updateabschluss nicht mehr; echte Registrierungsfehler bleiben sichtbar.
- Verarbeitungsauswahl wieder mit Basis, Gründlich und Sehr gründlich, auch gegenüber älteren Commandern. Modellnamen bleiben als Zusatzinformation erhalten.
- VAD/Pegel/Stilleschwelle nur während einer Aufnahme, eingeklappt oberhalb der technischen Informationen. Clientspezifische Werte bleiben erhalten.
- Linux/WSL und Windows: Sicherungen bei gleichzeitig fehlgeschlagenem Austausch und Rollback erhalten.

## 1.7 — 13.11.2026

- Mac: Client und Server unabhängig aktualisieren. Benötigte Dateien nicht
  ausgewählter Komponenten bleiben aktiv; ersetzte Komponentendateien,
  unbenutzte Versionen und erkannte App-Sicherungen werden bereinigt.
- Linux/WSL: Nach verlorener systemd-Rückmeldung tatsächlichen Dienststart
  abgleichen. Kein wiederholter Neustart; die alte laufende Instanz zählt
  nicht als erfolgreicher neuer Start. Modellbereitschaft weiterhin prüfen.
- VAD und Stilleschwelle bleiben clientspezifisch gespeichert.


## 1.6 — 13.11.2026

- Live-Eingangspegel, Stilleschwelle und VAD-Schalter. Die Werte bleiben pro Client
  erhalten; keine Aufnahme- oder Textspeicherung. CPU-Silero v6 ist offline gebündelt.
- Zeitgetreues Gate mit Vor-/Nachlauf; Nichtsprachabschnitte ohne Whisper-Aufruf,
  stille Abschnitte ohne neue LLM-Dokumentation. Originalaudio bleibt für Diarisierung im RAM.
- Updates ersetzen eigene Programmbäume vollständig und prüfen ihre Aktivierung,
  bevor alte Stände entfernt werden. Modelle und definierte Konfiguration bleiben erhalten.
- Linux fragt Basis, Gründlich und Sehr gründlich auch bei nur einem Modell ab.
- Residente LLMs werden bei identischem Modell trotz anderer Stufenkennung weiterverwendet.
- Einheitliche Version für Mac, Linux und Windows; endgültiger Hersteller-Key privat eingebunden.


## 1.5 — 12.11.2026

- Gemeinsame Version für Mac, Linux und Windows; endgültiger Hersteller-Key privat in kompilierten Binärdateien eingebettet.
- Unabhängige Diarisierungsstrategie: immer geladen, mit Whisper oder seriell. Verschärft seriell ohne erneutes Vorladen nach dem LLM.
- Aufnahmeabschnitte bis zwei Stunden, kontrollierter Abschluss, 256-MiB-Audioanfragen und abgestimmte Verarbeitungszeiten. Bereits erkannter Text bleibt bei Diarisierungsfehlern bearbeitbar.
- Linux: Betriebsartenwahl, bestehende Konfiguration als Vorgabe, unsichtbare Token-Eingabe erklärt, Downloadfortschritt und Modellwiederverwendung.
- Linux: Stufenzuordnung beim Konfigurationscheck, unterstützte Whisper-Downloadquelle, gesicherte Migration eigener alter Dienst-Overrides und korrekter Autostart.
- Mac: eigene verwaiste Modellprozesse bereinigen, Laden beim Installationsabschluss abwarten, Rollback prüfen.
- Windows: gemeinsamer Uninstaller mit Komponenten-, Modell- und Einstellungswahl; offene lokale Record-Fenster werden nicht beendet.
- VAD-/Pegelsteuerung bleibt ausdrücklich zurückgestellt.

## Frühere Entwicklungsnotizen vor 1.5

- Linux-Textinstaller fragt seriellen/parallel vorgehaltenen LLM-Betrieb und
  Whisper auf Abruf (verschärft seriell) ausdrücklich ab. Parallelmodell nach
  denselben Katalogfreigaben wie Windows; nicht verfügbare Profile werden erklärt.
  Sprechertrennung bleibt separat wählbar. Die Auswahl wird zusammengefasst.
- Linux-Updates übernehmen vorhandene Servervorgaben für Modelle, Stufen,
  Betriebsarten, Felder, Prompt, Verbindung und Netzwerkfreigabe. Vorhandene
  Commander-Tokens werden kenntlich gemacht und geschützt weiterverwendet;
  bei Änderung des Remote-Ziels wird dessen alter Token nicht übernommen.
- Nativer Linux-Installer: erkannte Overrides und Verzeichnisregeln des alten
  eigenständigen Commanders vor der Aktivierung sichern und migrieren.
  Fremde Overrides bleiben erhalten; unbekannte Inhalte stoppen die Migration.
  Native Dienste erhalten die benötigten Autostart-Angaben. Die bisherige
  Windows-/WSL-Startsteuerung bleibt erhalten.
- Linux/Windows: `--check-config` löst öffentliche Modellstufen über die
  konfigurierte Modellzuordnung auf. Dadurch bricht die Installation mit
  Gemma als „Gründlich“ nicht mehr durch `KeyError: 'gruendlich'` ab.
- Sprechertrennung erhält eine vom LLM-Betrieb getrennte Auswahl im Mac-,
  Linux- und Windows-Installer: immer geladen, zusammen mit Whisper oder
  seriell. Im verschärft seriellen Ablauf folgt sie auf die abgeschlossenen
  Whisper-Blöcke; kein unnötiges Whisper-Nachladen vor der LLM-Verarbeitung.
- Mac-Installer nennt den gemessenen Speicherbedarf der Sprechertrennung:
  rund 0,6 GB frisch geladen, bis 5,2 GB im kurzen M4-Test; vorläufige
  Arbeitsreserve 6 GB. Keine Obergrenze für längere Gespräche und keine
  Übertragung dieses Messwerts auf NVIDIA-Karten.
- Mac: Beim Commander-Start, Update-Abbruch und Deinstallieren werden eindeutig
  zu dieser Installation gehörende verwaiste Modellprozesse bereinigt. Aktive
  Commander, fremde Prozesse und offene Record-Fenster bleiben geschützt.
- Der Mac-Installer unterscheidet Erreichbarkeit und Modellbereitschaft:
  erreichbare Dienste dürfen ihre konfigurierte Modellladezeit nutzen.
  Abgebrochene Starts beenden eigene Modellprozesse; der Rollback prüft
  Registrierung und Bereitschaft des wiederhergestellten Commanders.
- Linux-Installer: Offizielle OpenAI-Quelle für `whisper/large-v3.pt` zulassen;
  Hugging-Face-Token nur an Hugging Face senden und bei Weiterleitung an einen
  anderen Host entfernen. Modelldateien weiterhin anhand der Prüfsumme prüfen.
- Linux-Token-Abfragen erklären die unsichtbare Eingabe; ein erkannter
  Hugging-Face-Token wird ausdrücklich angezeigt, sein Wert bleibt verborgen.
- Record: Bei fehlgeschlagener Sprecherzuordnung bleibt der bereits erkannte
  Text auch im bearbeitbaren Gesprächsfeld erhalten, einschließlich vorheriger
  ärztlicher Änderungen und Fortsetzungsabschnitte. Keine automatische
  Dokumentation nach dem Fehler; klarer Hinweis zur erneuten Verarbeitung.
- HTTP-Fehler der Sprecherzuordnung nennen den betroffenen Schritt und Status,
  ohne den möglicherweise vertraulichen Inhalt der Serverantwort anzuzeigen.
- Mac: Record- und Connect-Starter beenden sich nach ihrem letzten eigenen
  Kindprozess. Dadurch bleiben nach dem Schließen keine alten Starter aktiv,
  die nach einer Neuinstallation auf entfernte Programmdateien zugreifen.
- Startfehler nennen eine technische Fehlerkennung ohne Patientendaten;
  ein Starter mit inzwischen entferntem Installationsverzeichnis beendet sich
  nach einem verständlichen Hinweis.

## Linux 1.4.4 – 2026-11-12

- Root-Start für reine Serverinstallation freigegeben; Desktop-Client weiter als angemeldeter Benutzer.
- Endgültiger Hersteller-Key in Connect und nativer Direktzugriffs-Bibliothek, ohne Klartext-Key-Datei im Paket.
- Textbasierte Deinstallation mit getrennter Auswahl für Komponenten, Modelle und Einstellungen; Schutz offener Aufnahmen und fremder Dienste.
- Produktcode-Anleitung und alle gemeinsamen Record-Änderungen aus 1.4.4 übernommen.
- Linux-Binärdateien und 20 Installer-/Deinstallationsprüfungen auf Ubuntu 24.04 erfolgreich; vollständiger Desktop-/GPU-Installationslauf bleibt Benutzerabnahme.

## Mac 1.4.4 – 2026-11-12

- Fehlende Record-/Connect-Starter bei der Installation korrigiert; Paketprüfung vor Downloads.
- Endgültiger Hersteller-Key privat in Connect und native Direktzugriffs-Bibliothek eingebunden; keine Klartext-Key-Datei im Paket.
- Regelmäßige Commander-Statusabfrage für Standby, Laden und Bereitschaft.
- T2med-Produktcode-Anleitung mit Bildern; Einrichtung über den aktivierten KienzleDoku-Eintrag.
- Deinstallation von Client, Server oder beiden im Assistenten; Modelle und Einstellungen standardmäßig behalten, aktive Aufnahmen schützen.
- Vorhandene Windows-/Linux-Pakete 1.4.3 bleiben unverändert.

## Windows und Linux 1.4.3 – 2026-11-11

- Gemeinsames Windows-Setup für Client, Server oder beides; eigener Python-Client
  und Windows-Server-Assistent 1.13 mit Modellstufen, Feldern und Prompt.
- Textbasierter Ubuntu-24.04-Installer für Client, Server oder beides.
- Server: Qwen3.5 4B als Basis, explizite Zuordnung der installierten Modelle,
  optionaler Token-Schutz und Whisper auf Abruf; bestehende Parallelprofile bleiben erhalten.
- T2med-Anleitung und kopierbare vollständige URL am Installationsende.
- Windows-Aufnahmefenster im privaten WebView2-Modus.
- Neue Artefakte mit Prüfsummen; vorhandene Versionen werden nicht überschrieben.
- Mac-Installationspaket 1.4.2 bleibt erhalten; keine Änderung der laufenden Installation.


## Record und Installer 1.4.2 – 2026-11-11

- Neue Auslieferung mit erhöhter Versionsnummer. Der Mac-Build verweigert
  künftig das Überschreiben einer bereits vorhandenen DMG-Version.
- „Fenster schließen und verwerfen“ zeigt auf dem Mac den nativen
  Bestätigungsdialog; Abbrechen erhält die offene Aufnahme.
- Native Bearbeiten-Menüs für Installer und Record: Einfügen per ⌘V sowie
  Kopieren, Ausschneiden, Alles auswählen und Rückgängig.
- Vorhandene Hugging-Face-Tokens werden im Passwortfeld des Installers
  vorbelegt. Nach erfolgreicher Serverinstallation wird das Token getrennt
  von der Konfiguration in einer privaten Datei für spätere Installationen
  hinterlegt; keine Token-Ausgabe in Protokollen.
- Record und Connect erhalten getrennte Mac-Starter mit unterschiedlichen
  ausführbaren Programmkennungen und einer Beschreibung des lokalen
  Netzwerkzugriffs für die macOS-Berechtigungsabfrage.
- Connect-Transportfehler nennen eine feste technische Fehlerkategorie ohne
  URLs, Tokens oder Patientendaten. Ein gescheiterter Leseabruf erzeugt keine
  irreführende Warnung über einen unklaren Schreibausgang mehr.
- Connect-Patientenabruf nach dem Austausch der Mac-Starter im Praxistest
  durch den Benutzer bestätigt.

## Record und Installer 1.4.1 – 2026-11-11

- Startfehler bei ausgeschaltetem Commander-Token behoben: Eine leere private
  Token-Datei bedeutet „kein Token“ und wird nicht mehr als ungültig abgelehnt.
- Mac-Connect-Aufruf korrigiert: Ein abschließender Zeilenumbruch der
  URL-Übergabe verhindert den Start nicht mehr; eingebettete Steuerzeichen
  bleiben gesperrt. Der Mac-Starter sendet die URL ohne zusätzlichen Umbruch.
- T2med-Startadresse auf der Installer-Abschlussseite vollständig umgebrochen,
  ohne Scrollbalken oder abgeschnittene Zeichen; Kopieren erhält die exakte URL.
- Knopf „Fenster schließen“ am unteren Ende der abgeschlossenen Installation.

## Record und Commander 1.4.0 – Mac-Teststand, 2026-11-11

- Grafischer Mac-Installer mit eigener Laufzeit, kombinierter Client-/Serverinstallation,
  Modellauswahl und aktiver Zuordnung zu Basis, Gründlich und Sehr gründlich.
- Commander verwaltet Prompt und Feldauswahl; EKG, SON und NOT ergänzen die
  bisherigen Felder. Aktiver Prompt in den technischen Informationen von Record.
- Patientendaten ausschließlich im RAM des offenen Record-Fensters; kein
  Sitzungsarchiv. Warnung vor Patientenverwechslung bei einem zweiten Aufruf.
- Fortgesetzte Aufnahmen erhalten eine Abschnittsmarkierung. Logo auf 66 Prozent
  bei unveränderter umgebender Fläche; eine einzelne Stufe benötigt kein Menü.
- Verschärfter serieller Modus: Whisper beim ersten Audioblock laden, zwischen
  Blöcken behalten und nach Entladen für die weitere Verarbeitung kalt lassen.
- Optional eigener LLM-Commander. Commander-Token standardmäßig aus; keine
  HTTPS-Erweiterung in diesem Schritt. Demo-Hersteller-Key bleibt aktiv.
- Windows-Server-Installer 1.12 unverändert. Praktische Mac-Abnahme steht an;
  weitere Installer-Vereinheitlichung nach diesem Test.

## Commander-Integration – 2026-11-10

- Record 1.3.3 und Connect mit der bestehenden Commander-Anbindung zusammengeführt:
  gemeinsame KI-Adresse, serverseitiger Modellkatalog und Verarbeitung nach
  tatsächlichem Aufnahmeende und Abschluss der ASR-Blöcke.
- Linux-Commander aus der Übergabe übernommen; seine installierten Quellen auf
  dem bisherigen Server wurden vor der Integration per SHA-256 abgeglichen.
- Windows-Server-Installer 1.12 einschließlich Quellen und fertiger Pakete
  unverändert unter `server-windows/` übernommen. Der Benutzer bestätigt den
  erfolgreichen Windows-Betrieb; historische Prüfberichte bleiben unverändert.
- Neue Client-Konfigurationen verwenden Commander; bestehende Konfigurationen
  und ihre ausdrücklich gewählte FHIR-Anbindung bleiben erhalten.
- Keine Modelländerung, kein neuer Hersteller-Key und kein Server-Deployment.


## Record 1.3.3 – 2026-09-27

- UTF-8-Ausgabe im Aufnahmeprozess ausdrücklich gesetzt, auch für die isolierte
  Windows-Python-Laufzeit, die Umgebungsvariablen ignoriert. Live-Umlaute und
  Gerätenamen werden unverändert an die Oberfläche übertragen.
- Neue Aufnahmen beginnen beim Öffnen; die T2med-Patientenabfrage läuft parallel
  und blockiert die Aufnahmebedienung nicht. Patientendaten erscheinen ohne
  Seitenneuladen. Wiederherstellung und manuell gestoppte Aufnahmen starten
  nicht erneut automatisch. Ohne geladenen Patienten bleibt Schreiben gesperrt.
- Windows-Setup fragt T2med-, ASR-, Sprechertrennungs- und LLM-Adressen samt
  Betriebsart/Zertifikatsoptionen ab und wartet auf Speichern. Bestehende Werte
  werden vorbelegt; Mikrofon, Ausgabeformat und eigene Keys bleiben erhalten.
- Vollständig bestätigter FHIR-Transaktionsrollback wird als „Nicht gespeichert“
  angezeigt und erzeugt keine widersprüchliche Unklarheitswarnung. Entwurf bleibt
  erhalten. Fehlende/unvollständige Antworten sperren weiterhin Wiederholungen;
  es gibt keinen automatischen Schreibversuch.
- Plattformversionen und Installer auf 1.3.3 aktualisiert. Gemeinsame Korrekturen
  gelten für Windows, macOS und Linux. Neue Prozess-, HTTP- und Browserprüfungen.

## Record 1.3.2 – 2026-09-27

- Einstellungsseite: Prozentzeichen in der CSS-Vorlage korrekt maskiert. Die
  Seite wird wieder vollständig ausgeliefert; der durch den Formatierungsfehler
  verursachte Abbruch mit `ERR_EMPTY_RESPONSE` entfällt.
- Lokaler UI-Start: Eine kurze lokale HTML-Seite setzt das Sitzungscookie und
  öffnet anschließend die Oberfläche. Die bisherige HTTP-Weiterleitung konnte
  in Chromium bei einem externen Navigationskontext zu HTTP 403 führen.
  `HttpOnly`, `SameSite=Strict`, Host-/Origin-Prüfung und CSRF bleiben aktiv.
- Einstellungsformular verwendet `Referrer-Policy: same-origin`, damit Chromium
  bei lokalen Formular-POSTs den korrekten Origin sendet. Die bisherige Richtlinie
  führte zu `Origin: null` und damit ebenfalls HTTP 403 beim Speichern.
- Neuer HTTP-Regressionstest für das tatsächliche Öffnen, Speichern und
  Schließen der Einstellungen; optionaler echter Browser-Test für den Start aus
  einem leeren Fenster und aus einem externen Navigationskontext.
- Alle drei Plattform-Installer und Versionsanzeigen auf 1.3.2 angehoben.

## Record 1.3.1 – 2026-09-27

- Windows-Schlüsselabfrage prüft die Plattform vor jedem Profilzugriff; der
  unter Windows fehlschlagende Linux-Schlüsselbundtest bleibt aktiv und besteht.
- Connect meldet fehlende Record-Dateien und Laufzeit verständlich und verwendet
  unter Windows keinen automatischen `python3`-PATH-Fallback mehr (Fehler 9009).
- Versionsanzeigen, native Fenster, macOS-/Linux-Installer, Windows-Setup und
  Auslieferungsdateien tragen 1.3.1. Die bisherigen 1.3-Pakete bleiben separat.
- Windows-Log bestätigt den nativen Build und 34 der damaligen 35 Python-Tests;
  die korrigierten Tests sind lokal geprüft. Vollständiger Windows-Durchlauf
  einschließlich Setup steht noch aus.

## 1.3 – kienzledoku record, Windows und Connect (in Vorbereitung)

Die Versionsnummer 1.3 ist der ausdrücklich gewählte neue Produktstand nach
1.3.1. Neuer Name und vorhandenes Record-Logo auf allen Plattformen.

- Schlanker Go-Connect-Starter und authentifizierter HTTPS-Proxy, der sämtliche
  eingehenden API-Keys ersetzt und FHIR/OAuth sowie Antworten durchreicht.
- Expliziter Direktbetrieb bleibt unabhängig von Connect; zunächst Demo-Key.
- Windows-WebView2-Fenster, gebündelte Python-Laufzeit und Build/Setup-Skripte.
- macOS-/Linux-Installer für denselben Stand, TOML und grafische Einstellungen.
- Native Mikrofonformate, stabile Gerätekennung, PCM-Konvertierung und Test.
- Sitzungsweise Wiederherstellung und Sperre nach unklarem Schreibausgang.
- Prüfung auf dem Mac; Windows-/RDP-Abnahme noch auszuführen.

Alle wesentlichen Änderungen an Kienzledoku werden in diesem Dokument
festgehalten. Das Format orientiert sich an
[Keep a Changelog](https://keepachangelog.com/de/1.1.0/).

## [Unveröffentlicht]

- Rückmeldung „EKG erscheint in T2med als SON“ weiter offen: Synthetischer
  Test vom echten Formular-Handler bis zum serialisierten FHIR-Auftrag
  bestätigt EKG → EKG und Sonografie → SON, auch wenn nur EKG ausgefüllt ist.
  Laut Benutzer war Sonografie beim Vorfall leer; die technischen Protokolle
  zeigen strukturierte Übernahmen. Die tatsächliche Darstellung in
  T2med muss anhand eines gezielten Testfalls weiter eingegrenzt werden;
  keine erneute Übertragung vorhandener Patientendokumentation.
- Für den nächsten Durchlauf vorgemerkt (Rückmeldung vom 11.11.2026,
  noch nicht umgesetzt): Die Dienststatusfelder in Record aktualisieren sich
  im praktischen Test nicht. Den laufenden Statusabruf und die Anzeige prüfen
  und korrigieren, insbesondere für Whisper und LLM im seriellen Modus.
  Ohne Neuladen des Fensters den tatsächlichen Commander-Zustand anzeigen:
  „Standby“ in Gelb, „wird geladen“ in Gelb und bereit in Grün.

## [1.3.1] – 2026-08-26

### Behoben

- Der WebKitGTK-Fensterprozess erhält unter Ubuntu 24.04 über ein gezieltes
  AppArmor-Profil die für seine Bubblewrap-Sandbox erforderliche
  User-Namespace-Berechtigung. Die systemweite Schutzfunktion bleibt aktiv.
- Das profilierte Fensterprogramm wird root-eigen unter `/usr/local/libexec`
  installiert und kann daher nicht durch einen unprivilegierten Benutzer
  ersetzt werden.
- Native GTK-/WebKit-Fehler und der Exit-Code des Fensterprozesses landen nun
  im geschützten Diagnoseprotokoll.

### Dokumentation

- Installationsanleitung klar in Clientwahl (macOS oder Ubuntu) und davon
  unabhängige KI-Serverwahl (Apple Silicon oder Ubuntu/NVIDIA) gegliedert.

## [1.3.0] – 2026-08-26

### Hinzugefügt

- Schlanker Client für Ubuntu 24.04 LTS auf x86_64.
- Desktopunabhängiger GTK-4-/WebKitGTK-6.0-Fenstercontainer für X11 und
  Wayland.
- Einsehbarer `install_linux.sh` mit XDG-URL-Handler, Ubuntu-Abhängigkeiten,
  Client-venv, Selbsttest und Dienstprüfung.
- Direkte GitHub-Installation per `curl | bash`; der Installer lädt dafür den
  vollständigen Quellbaum als temporäres Archiv.
- Speicherung eigener T2med-API-Schlüssel über Linux Secret Service.
- Linux-Deinstallation und Rückkehr zum öffentlichen Demo-Key.

### Sicherheit

- OAuth-haltige Linux-Deep-Links werden über eine anonyme Pipe an den
  langlebigen Python-Prozess übergeben und nicht auf den Datenträger geschrieben.
- Unter Linux ist pro Benutzer nur eine aktive Dokumentationssitzung erlaubt.
- Das WebKitGTK-Fenster verwendet eine nichtpersistente Netzwerksitzung und
  erlaubt interne Navigation nur zum zufällig gewählten Loopback-Port der
  aktuellen Sitzung.

## [1.2.1] – 2026-08-26

### Behoben

- Der Mac-Installer fragt den T2med-FHIR-Host ab und speichert ihn als lokale
  Freigabe. Die in 1.2 irrtümlich fest codierte Test-IP `10.0.83.120` ist nur
  noch der änderbare Vorschlagswert.

### Dokumentation

- T2med-Einrichtung um den abschließenden Menüleistenknopf ergänzt.
- Host-Firewall auf dem KI-Server als optionale zusätzliche Absicherung im
  geschützten Praxisnetz klargestellt.
- Nicht umgesetzten Zertifikats-Hinweis entfernt.
- Datenschutz-Selbsteinschätzung des Betreibers für den ausschließlich
  praxisinternen Betrieb ergänzt.

## [1.2] – 2026-08-25

### Hinzugefügt

- Eigenes natives, bildschirmangepasstes WebKit-Fenster ohne Browserleiste.
- Live-Transkript während der Mikrofonaufnahme.
- Getrennte Statusanzeige für T2med, ASR, Diarisierung und LLM.
- Editierbares Sprechertranskript mit erneuter LLM-Zusammenfassung ohne neue
  Aufnahme oder Spracherkennung.
- Fortsetzen der Aufnahme unter Erhalt und erneuter Zusammenfassung des
  vollständigen Gesprächsverlaufs.
- Wahl zwischen vier strukturierten T2med-Einträgen und einem gemeinsamen
  Freitext-Eintrag mit konfigurierbarem Kürzel.
- Autoritative Installer-Konfiguration für getrennte ASR-, Diarisierungs- und
  LLM-Ziele.
- Universal-Binary des nativen Fensters für Intel und Apple Silicon.
- Netzwerkfreier Selbsttest und automatisierte Unit-Tests.
- Optionaler, komponentenweise installierbarer Local-AI-Installer für
  Qwen/llama.cpp auf Metal, Whisper large-v3 auf MLX und pyannote auf MPS.
- Gemeinsamer macOS-Installer, der lokale KI-Dienste und Kienzledoku-App
  nacheinander einrichtet.
- Explizite additive Installer für LLM-, ASR- und Diarisierungsserver.
- Ubuntu/NVIDIA-Serverpaket mit Hostvorbereitung, rollenbezogenen Installern,
  pyannote, status-/test-Aktionen und streng geprüftem Final-Block-ASR-Patch.
- Versionsunabhängige Repository-Struktur ohne Release-Unterverzeichnis.

### Geändert

- Produktname, Installationspfade, Schlüsselbund-Dienst und kanonisches
  URL-Schema verwenden Kienzledoku; frühere WhisperDoku-Bezeichnungen bleiben
  nur für Herkunft und Kompatibilität erhalten.
- Dokumentationsübernahme erfolgt als atomare FHIR-Transaktion.
- Temporäre Audio-, Transkript- und LLM-Dateien werden geschützt verarbeitet
  und nach Abschluss entfernt.
- Die Grenze des öffentlichen T2med-Demo-Keys von 100 einzelnen FHIR-Requests
  pro APS-Serverprozess sowie der danach erforderliche Neustart des
  T2med-/APS-Serverprozesses werden prominent ausgewiesen.

### Sicherheit

- FHIR-Ziele sind auf Loopback und den explizit bestätigten T2med-Testserver
  begrenzt.
- Tokens, API-Schlüssel und Dokumentationsinhalte werden nicht protokolliert.
- Eigene T2med-API-Schlüssel werden im macOS-Schlüsselbund gespeichert.
- Local-AI-Dienste verwenden standardmäßig ausschließlich Loopback; eine
  ungeschützte LAN-Bindung erfordert eine ausdrückliche Bestätigung.

Die technischen Referenzstände und ihre Prüfsummen stehen in
[`PROVENANCE.md`](PROVENANCE.md).
