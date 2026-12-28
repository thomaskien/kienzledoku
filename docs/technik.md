# Technik, Konfiguration und Fehlerhilfe

[Übersicht](../README.md) · [Installation](installation.md) · [Connect in der Praxis](connect.md) · [Record bedienen](bedienung.md)

Die Angaben zur Modulverwaltung und zu den systemweiten Einstellungen gelten ab Connect 2.1. In **1.9.2** verwaltet Record die Verbindung zu T2med im jeweiligen Benutzerkonto. Der Aufruf erfolgt über die [Record-Vorlage für 1.9.2](t2med.md#record).

## Aufgaben der Komponenten

| Was möchten Sie ändern? | Wo nehmen Sie die Änderung vor? |
| --- | --- |
| Programme installieren, aktualisieren oder entfernen, einen Dienst einrichten | Modulverwaltung bzw. Installer der jeweiligen Plattform |
| T2med-Ziel, CDN-Port, Zertifikatsfreigaben, Modulstarter und Gerätezuordnung | [KienzleDoku Connect](connect.md) auf dem betroffenen Rechner |
| Knöpfe und übergebene Aktion | [Drittanbieter-Zugriffe in T2med](t2med.md) |
| Mikrofon, Verbindung zum Commander, Sprechertrennung und Ausgabeform | Record im jeweiligen Benutzerkonto |
| Modelle, Speicherstrategie, Zuordnung der Qualitätsstufen, Dokumentationsfelder und Prompt | Einrichtung des Commanders |
| Zahlungen, Belege, SMS-Versand oder OCR-Schreibbetrieb | Jeweiliges Modul bzw. dessen Servereinrichtung |

## Einstellungen

Drei Adressen erfüllen unterschiedliche Aufgaben. Die Beispiele enthalten fiktive Servernamen.

**T2med mit FHIR-Pfad**

`https://t2med.praxis.invalid:16567/aps/fhir/api/r4` · In Connect und für die Aufnahme zusätzlich in Record. Der CDN-Port `16570` wird in Connect separat angegeben.

**Modulserver ohne Seitenpfad**

`https://praxisserver.invalid:8445` · Unter **Connect → Befundwand** am Arbeitsplatz. Die Standardports für neue Dienste sind OCR `8443`, Datenpflege `8444`, Befundwand `8445` und SumUp `8446`.

**Commander für die KI-Verarbeitung**

`http://praxisserver.invalid:8185` · In den Record-Einstellungen. Ein reiner Arbeitsplatz für die Servermodule benötigt diese Adresse nicht.

Connect verarbeitet den Aufruf `kienzledoku://` und wählt das freigegebene Modul. Bei einem lokalen Programm startet es den Modulstarter. Im Serverbetrieb übergibt es den Aufruf dem eingetragenen Dienst. OCR, Befundwand und SumUp öffnen anschließend eine Browsersitzung. Bei Datenpflege erscheint der Vorgang auf dem ausgewählten iPad.

Der Dienst auf dem Server nutzt seinen dortigen Connect-Zugang zu T2med. Eine erfolgreiche Verbindung des Arbeitsplatzes zum Modulserver sagt daher noch nichts über die Verbindung **vom Server zu T2med** aus. Die Einstellungsseite von Connect kann nach dem Speichern geschlossen werden.

## Konfigurationsdateien

**Windows**

- Connect für den Rechner · `%ProgramData%\KienzleDoku\kienzledoku.toml`
- Record für das Benutzerkonto · `%LOCALAPPDATA%\kienzledoku record\config.toml`

**macOS**

- Connect für den Rechner · `/Library/Application Support/KienzleDoku/kienzledoku.toml`
- Record für das Benutzerkonto · `~/Library/Application Support/Kienzledoku/config.toml`

**Linux**

- Connect für den Rechner · `/etc/kienzledoku/kienzledoku.toml`
- Record für das Benutzerkonto · `$XDG_CONFIG_HOME/kienzledoku/config.toml` oder `~/.config/kienzledoku/config.toml`

Der tatsächlich verwendete Systempfad steht oben in Connect. Änderungen erfordern Schreibrechte für den Konfigurationsordner. Bei [Datenpflege 1.0.2 mit Connect 2.1](connect.md#ipads-zuordnen-und-koppeln) kommt die Datei `datenpflege.key` hinzu. Bei [Datenpflege 1.1 mit Connect 2.2](connect.md#connect-22-mit-datenpflege-11) verwaltet der Server die iPad-Liste. Die Standardwahl bleibt auf dem Rechner.

Bei **Über Connect** müssen FHIR-Ziel und CA-Dateipfad in Record zum systemweiten Eintrag passen. Prüfen Sie nach einem Benutzerwechsel die Einstellungen des angemeldeten Kontos. Nach einer Änderung des T2med-Ziels oder der CA starten Sie die betroffenen Dienste nach Abschluss laufender Vorgänge neu.

### Grafische Verwaltung auf Linux ohne Desktop

1. Melden Sie sich per SSH am Server an. Starten Sie mit Schreibrechten für die Systemkonfiguration `kienzleconnect --settings-headless`. Lassen Sie diese Sitzung offen. Das Terminal zeigt eine vertrauliche Adresse mit `127.0.0.1` und einem freien Port an.
2. Öffnen Sie am Arbeitsplatz ein zweites Terminal. Ersetzen Sie im Beispiel **beide** Vorkommen von `49152` durch den angezeigten Port. Verwenden Sie Ihre eigene SSH-Kennung und den Namen Ihres Servers.

   ```bash
   ssh -N -L 127.0.0.1:49152:127.0.0.1:49152 admin@praxisserver
   ```

3. Öffnen Sie die vollständige Adresse aus dem ersten Terminal einschließlich des Teils hinter `#` im Browser am Arbeitsplatz. Die Prüfungen und Änderungen betreffen den Server. Geben Sie die Adresse nicht weiter.
4. Speichern Sie die Einstellungen, wählen Sie **Schließen** und beenden Sie die Weiterleitung im zweiten Terminal mit `Strg+C`.

### Umstieg von Connect 2.0

Beenden Sie laufende Vorgänge und sichern Sie die gemeinsame `kienzledoku.toml`. Connect 2.1 liest die bisherige Datei beim Öffnen unverändert ein. Prüfen Sie die [Zuordnung zu Arbeitsplatz und Dienst](connect.md#welche-häkchen-brauche-ich). Der alte Modus `server` bezeichnet einen Arbeitsplatz mit HTTPS-Verbindung. `local` steht bei OCR und Befundwand mit Starter für einen lokalen Arbeitsplatz, sonst für einen Dienst.

Bevor Sie getrennte Rollen speichern, aktualisieren Sie alle Connect-Programme und Dienste, die dieselbe Datei verwenden. Connect 2.0.x kann die neuen Rollentabellen nicht lesen. Starten Sie die Dienste danach neu. Für eine Rückkehr zu 2.0.x stellen Sie die passende frühere Konfiguration zusammen mit den damaligen Programmversionen wieder her.

## Modellbetrieb

Record sendet das Audiosignal an den eingerichteten Commander. Dieser koordiniert Whisper für die Spracherkennung, optional die Sprecherzuordnung und das Sprachmodell für den Dokumentationsentwurf.

- **Seriell** lädt die benötigten Modelle nacheinander. Das spart Speicher und kann zwischen den Schritten zu Wartezeiten führen. Bei **Whisper auf Abruf** beginnt das Laden mit dem ersten Audioblock.
- **Parallel geladen** hält mehrere Modelle gleichzeitig im Speicher. Die Verarbeitungsschritte eines Gesprächs folgen weiter aufeinander.
- **Sprechertrennung** kann unabhängig davon immer geladen bleiben, zusammen mit Whisper geladen oder seriell zwischen Transkription und Zusammenfassung ausgeführt werden.

Für Dokumentation und Sprechertrennung können weitere Commander zuständig sein. Beim ausgelagerten Sprachmodell gelten die Felder und der Prompt des Ziel-Commanders. In Record lässt sich der aktive Prompt unter **Technische Informationen** einsehen. Die verfügbaren Modelle und Qualitätsstufen hängen von der jeweiligen Servereinrichtung ab.

![Serielle und parallele Modellbelegung bei der Verarbeitung eines Gesprächs](images/ki-ablauf.svg)

[Modelle auswählen](installation.md#modelle-und-verbindungen) · [Benchmarks und Speicherbedarf](https://kienzledoku.de/benchmarks.html)

### Spracherkennung und mehrsprachige Gespräche

Die VAD- und Stilleschwellenwerte bleiben pro Client erhalten. VAD läuft lokal
auf der CPU. Das Pegel-Gate verändert nur die ASR-Arbeitskopie und erhält die
Zeitachse. Das Originalaudio für die Sprecherzuordnung bleibt im RAM.

Record teilt die Aufnahme in Blöcke bis 20 Sekunden. Bei Deutsch gehen die 8 Sekunden
davor mit an Whisper, damit es den Zusammenhang hört: Zusammengezogenes „isse“ kann
„ist sie“ oder „ist er“ heißen. Ins Transkript kommen nur Wörter, deren Mitte im Block
liegt. Mit 0,7 Sekunden Nachlauf bleibt alles im 30-Sekunden-Fenster von Whisper. Trennt
VAD den Vorlauf durch eine Pause vom Block, entfällt er. Bei Mehrsprachig sind es 0,7
Sekunden, weil sonst die Sprache des Vorlaufs die Erkennung im Block beeinflusst.

Der Client liest den optionalen Eintrag `multilingual_prompt` aus
`GET /v1/documentation/settings`. Ohne ihn bleibt die deutsche Verarbeitung
aktiv. Beim Umschalten ändert sich nur das aktuelle Fenster. Für Mehrsprachig
sendet Record zusätzlich `kienzledoku_multilingual=1` zum ASR-Dienst und
behält `language=de` bei. Der Dienst bestätigt den Modus mit
`multilingual: true`. Der Whisper-Code `language=auto` am bisherigen
Final-Block-Endpunkt behält dieselbe Erkennung wie der Schalter.

Die zehn bisher unterstützten Fremdsprachen haben Vorrang, wenn ihre
Wahrscheinlichkeiten zusammen mindestens 0,95 ergeben. Andernfalls gilt für
Segmente ab zwei Sekunden dieselbe Schwelle für alle Whisper-Sprachen außer
Deutsch. Das Modell verwendet die wahrscheinlichste Fremdsprache der passenden
Gruppe. In allen übrigen Fällen bleibt es bei Deutsch.

`POST /v1/documentation/extract` verwendet ohne Profil die Standardvorlage.
`prompt_profile` akzeptiert `standard` und `multilingual`. Das zweite Profil
liest `prompt_multilingual.txt` im Verzeichnis der Standardvorlage. Fehlt die
Datei, ergänzt der Commander die vorhandene Vorlage um die Übersetzungsanweisung.
Beide Profile erhalten denselben technischen Vertrag für die gewählten
JSON-Felder. Bei verteiltem Betrieb liefert der LLM-Commander die Prompts.

Ohne Einheit schreibt Whisper „400 zweimal täglich“ oft als „402 mal täglich“. Bei
deutschen Abschnitten trennt die Spracherkennung Dosis und Häufigkeit deshalb wieder,
in `text`, `segments` und `words`. Das gilt nur vor „am Tag“, „pro Tag“, „täglich“ oder
„tgl“ und nur für Zahlen, die als Häufigkeit unmöglich sind: ab 101 mit 0 und einer
Ziffer von 1 bis 4 am Ende oder mit zwei Nachkommastellen wie „2,52 mal“. „22 mal
täglich“ für 20 zweimal täglich bleibt stehen, weil 22 mal möglich ist. Die Antwort
kennzeichnet die Korrektur nicht.

Der [Universalzugang](universal.md) nutzt dieselbe Modellverwaltung und
Authentifizierung für freie Textaufträge, Streaming und WAV-Transkription.

## Wenn etwas nicht funktioniert

| Beobachtung | So grenzen Sie den Fehler ein |
| --- | --- |
| Beim T2med-Aufruf öffnet sich kein Fenster. | Prüfen Sie zuerst [Knopf und Modulaktion](t2med.md#wenn-der-aufruf-scheitert), dann Protokollzuordnung und Freigabe am Arbeitsplatz in [Connect](connect.md#fehlerhilfe). Bei Record auch eine noch offene Sitzung beachten. |
| Das Probediktat gelingt, der Record-Knopf scheitert. | Das Probediktat verwendet keine Akte. Prüfen Sie **Einrichtung prüfen** in Connect, das T2med-Ziel und den CA-Pfad im angemeldeten Record-Konto. |
| **KI-Dienste prüfen** meldet einen Fehler. | Commander-Adresse, optionalen Zugang und Erreichbarkeit vom Arbeitsplatz kontrollieren. Bei einer Aktualisierung das Ende des Serverstarts abwarten. **Wird geladen** oder **Standby** kann zum gewählten Modellbetrieb gehören. |
| Das Servermodul öffnet sich, aber die Akte fehlt. | Prüfen Sie am Server dessen Dienstrolle, FHIR und CDN einschließlich Zertifikaten und zugelassenen Aufrufadressen. Anschließend die Zuordnung mit einer Testakte prüfen. |
| Die lokale Spracherkennung meldet unter Windows einen VAD-Laufzeitfehler. | Prüfen Sie im Setup die Microsoft-Visual-C++-Laufzeit für x64 und die Meldung zur VAD-Prüfung. Bei erforderlichem Neustart anschließend das Setup erneut öffnen. |
| Leise Wörter fehlen oder Text erscheint in Sprechpausen. | Eingabegerät und [Stilleschwelle](bedienung.md#mikrofon-und-pegel) mit einem kurzen Probediktat kontrollieren. |
| Der Ausgang der Übernahme ist unklar. | [Zuerst die T2med-Akte prüfen](bedienung.md#übernahme-unklar-oder-fenster-noch-offen). Keine automatische Wiederholung veranlassen. |

## Technische Grenzen

Im beschriebenen Record-Stand bleiben Aufnahme, Transkript und Entwurf während der Sitzung im Arbeitsspeicher. Eine lokale Wiederherstellung nach dem Schließen ist nicht vorgesehen. Die einzelne Audioanfrage an den Commander ist auf 256 MiB begrenzt, ein Aufnahmeabschnitt auf zwei Stunden. Die Warteschlange des Commanders hat standardmäßig 512 MiB für die Nutzdaten zur Verfügung. Die tatsächlich nutzbare Dauer hängt auch von Hardware, Modell und Auslastung ab.

Connect prüft HTTPS-Ziele und [Zertifikatsbindungen](connect.md#zertifikate-prüfen-und-erneuern). Die Commander-Verbindung verwendet im beschriebenen Aufbau HTTP im kontrollierten Praxisnetz. Ein optionaler Commander-Zugang ersetzt keine Transportverschlüsselung. Geben Sie diese Dienste nicht öffentlich im Internet frei.

Die Installer mit privater Einbindung verwenden den Hersteller-Key. Quellcode-Builds ohne diese Einbindung verwenden den Demo-Key. Geben Sie bei einer [vertraulichen Fehlermeldung](../SECURITY.md#schwachstellen-vertraulich-melden) die Versionen und den betroffenen Arbeitsschritt an und verwenden Sie ausschließlich fiktive Daten.

## Entwicklung

Die Anleitung beschreibt die Installationspakete. Der im Repository sichtbare Quellstand kann vom Inhalt eines Pakets abweichen.

[Beitragen](../CONTRIBUTING.md) · [Release-Checkliste](../RELEASE-CHECKLIST.md) · [Commander-Integrationsnachweis](commander-integration-2026-11-10.md) · [Historische README](archiv/readme-vor-2026-11-15.md)
