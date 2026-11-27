# KienzleDoku

![KienzleDoku: Gespräch und strukturierter Dokumentationsentwurf](docs/images/kienzledoku-record.jpg)

KienzleDoku ist **Open Source und kostenlos**. Die Software erstellt aus dem
Arzt-Patienten-Gespräch einen strukturierten
Dokumentationsentwurf für **T2med**. Die KI verarbeitet das Gespräch auf dem
eigenen Rechner oder einem eigenen Server innerhalb der Praxis. Sie prüfen und
bearbeiten den Entwurf und übernehmen ihn anschließend bewusst in die Patientenakte.

## Download und Installation

KienzleDoku 1.8.6 enthält KienzleBench 1.3 für Linux, Windows und macOS. Der Bericht zeigt das bestätigte Whisper-Modell und den gemessenen Speicherverbrauch. [Commander und KienzleBench](docs/commander-kienzlebench-1.8.6.md)

Der Mac-Commander-Installer 1.8.5 zeigt bei der Modellauswahl Messwerte für Apple Silicon und eine RAM-Empfehlung für den seriellen oder parallelen Betrieb. Die Berechnung ist in der [Installationsanleitung](docs/installation.md#ram-planung-auf-apple-silicon) beschrieben.

**KienzleDoku 1.8.3** ist für macOS, Windows und Ubuntu verfügbar. Wählen Sie das Paket für Ihren Arbeitsplatz oder KI-Server.

| System und Einsatz | Download | Anleitung |
| --- | --- | --- |
| Mac mit Intel oder Apple Silicon · Arbeitsplatz an einem vorhandenen Commander | [Universal-Client (DMG)](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.3/KienzleDoku-1.8.3-macOS-Universal-nur-Client.dmg) | [Mac einrichten](docs/installation.md#macos) |
| Mac mit Apple Silicon · eigener KI-Server, optional auch Arbeitsplatz | [Client und Commander (DMG)](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.3/KienzleDoku-1.8.3-macOS-Apple-Silicon-mit-Serverkomponente.dmg) | [Commander auf dem Mac einrichten](docs/installation.md#commander-auf-apple-silicon-einrichten) |
| Windows x64 · Client oder Server | [Setup (EXE)](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.3/kienzledoku-1.8.3-windows-x64-setup.exe) · [dasselbe Setup als ZIP](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.3/kienzledoku-1.8.3-windows-x64.zip) | [Windows installieren](docs/installation.md#windows) |
| Ubuntu 24.04 oder 26.04 LTS x86_64 · Client oder Server | [Installationsarchiv](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.3/kienzledoku-1.8.3-linux-x86_64.tar.gz) | [Linux installieren](docs/installation.md#linux) |

**Am Mac zuerst CPython 3.12 installieren.** Beide DMGs enthalten dieselbe `KienzleDoku.app` für Record und Connect. Ziehen Sie sie nach **Programme**. Das Server-DMG enthält zusätzlich **Commander installieren.app** für Apple Silicon ab macOS 14 mit mindestens 16 GB gemeinsamem Arbeitsspeicher.

Für ein Probediktat wählen Sie in den Record-Einstellungen **Testpatient öffnen**. Ein Mikrofon und ein erreichbarer Commander genügen für Aufnahme, Transkription und Dokumentation. Die fiktive Sitzung greift nicht auf T2med zu.

[Release 1.8.3](https://github.com/thomaskien/kienzledoku/releases/tag/v1.8.3) · [SHA-256-Prüfsummen](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.3/SHA256SUMS) · [Hugging-Face-Zugang für die Sprechertrennung](docs/installation.md#hugging-face-token-einrichten)

Der Linux-Kurzaufruf für einen Server lautet:

```bash
wget -O install_linux.sh https://kienzledoku.de/install_linux.sh && \
bash install_linux.sh --components server
```

Der Starter lädt ein freigegebenes Linux-Paket und dessen SHA-256-Prüfsumme,
prüft und entpackt es und startet den enthaltenen Installer. Bei fehlendem Paket oder abweichender Prüfsumme endet er vor der Installation.
[Linux-Voraussetzungen und weitere Optionen](docs/installation.md#linux).

## Videos

| Reihenfolge | Video |
| --- | --- |
| 1 | [Unter Windows installieren](https://www.youtube.com/watch?v=RlPRxwvj6ks) |
| 2 | [Unter Mac und Linux installieren](https://www.youtube.com/watch?v=_Mn_QjbPdmc) |
| 3 | [KienzleDoku mit 8 GB Grafikspeicher](https://www.youtube.com/watch?v=09TLE3R1GjU) |
| 4 | [Mikrofontest](https://www.youtube.com/watch?v=spvwjsQWLHA) |
| 5 | [GPU-Unlock unter Windows](https://www.youtube.com/watch?v=k0Zndclce9A) |
| 6 | [Lasttest](https://www.youtube.com/watch?v=-isFceLORfQ) |
| 7 | [Erstvorstellung KienzleDoku](https://www.youtube.com/watch?v=6l1U047NSwg) |

## Hardware und Modelle

Modellgröße, Grafikspeicher und Arbeitsspeicher bestimmen, welche Modelle passen
und wie schnell sie arbeiten. Mit passenden Modellen und seriellem Modellwechsel
ist der NVIDIA-Serverbetrieb mit den 4-GB-Modellen und Whisper Turbo ab
**4 GB Grafikspeicher** vorgesehen; Apple Silicon
verwendet gemeinsamen Arbeitsspeicher. Die Benchmarks vergleichen Qualität,
Laufzeiten und Speicherbedarf und kennzeichnen Messwerte und Schätzungen.

[Benchmarks und Modelle](https://kienzledoku.de/benchmarks.html): Qualität und Geschwindigkeit der Sprachmodelle.

[Grafikkarten Kaufberatung](https://kienzledoku.de/grafikkarten.html)
· [Voraussetzungen](docs/installation.md)

Bitte Netzteil beachten, 750W sinnvoll (ab 50 Euro)

## Technischer Ablauf

Gespräch aufnehmen → Sprache als Text erkennen → optional Sprecher zuordnen →
Dokumentationsentwurf erstellen → **ärztlich prüfen** → in T2med übernehmen.
Der **Commander** steuert die KI-Dienste; **Connect** vermittelt den T2med-Aufruf.
„Parallel geladen“ bedeutet, dass Modelle gleichzeitig im Speicher bleiben.
Die Verarbeitungsschritte folgen weiterhin aufeinander.

<img src="docs/images/ki-ablauf.svg" width="600" alt="Gesprächsablauf mit seriellem Modellwechsel oder gleichzeitig geladenen Modellen; anschließend ärztliche Prüfung und Übernahme in T2med.">

[Technik und Betriebsarten](docs/technik.md)

## Pegel einstellen

![Aufnahme-Einstellungen mit Stilleschwelle und Eingangspegel](docs/images/pegel.png)

Bitte die **Stilleschwelle** so einstellen, dass auch leise Sprache erkannt wird.
Eine zu empfindliche Einstellung kann Halluzinationen bei der Texterkennung
begünstigen – also Text, der gar nicht gesprochen wurde.

Die Schwelle sollte über den Hintergrundgeräuschen und unter leiser Sprache
liegen. **−60 dBFS ist empfindlicher als −40 dBFS.** „Sprache erkennen (VAD)“
hilft zusätzlich, Geräusche von Sprache zu unterscheiden. Die Stilleschwelle
wirkt auch ohne VAD. Einstellungen werden für diesen Client gespeichert.

## T2med einrichten und verwenden

Die folgenden Schritte richten den Zugriff auf echte T2med-Akten ein.
Die älteren Quellcode-Installer sind separat im
[Archiv](docs/archiv/direktbetrieb.md) beschrieben.


Nach der Client-Installation wird kienzledoku record in T2med als
Drittanbieter-URL hinterlegt. Die Darstellung kann je nach T2med-Version
geringfügig abweichen.

1. In der T2med-Suche `dritt` eingeben und
   **Drittanbieter-Zugriffe verwalten** öffnen.

   ![T2med-Suche nach der Verwaltung von Drittanbieter-Zugriffen](docs/images/t2med-drittanbieter-suche.png)

2. **Per Produktcode aktivieren** wählen.

   ![Per Produktcode aktivieren in T2med](docs/images/t2med-produktcode-aktivieren.png)

3. In das Feld **Produktcode** genau `kienzledoku` eingeben und die Aktivierung
   bestätigen.

   ![Produktcode kienzledoku eingeben](docs/images/t2med-produktcode-kienzledoku.png)

4. In der Liste erscheint **Dr. Thomas Kienzle - KienzleDoku** mit einem
   **grünen Statuspunkt**. Daran ist die erfolgreiche Aktivierung erkennbar.

   ![KienzleDoku nach der Aktivierung mit grünem Statuspunkt](docs/images/t2med-kienzledoku-aktiv.png)

5. Den Eintrag für die URL-Einrichtung über das Stiftsymbol bearbeiten.
   Für den gemeinsamen Installer den zuvor aktivierten Eintrag **KienzleDoku** verwenden.
6. Eine neue URL hinzufügen. Für den Aufruf über **Connect** diese vollständige
   Zeile kopieren und unverändert einfügen:

   ```text
   kienzledoku://record?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}
   ```

7. Als Bezeichnung **kienzledoku record** eintragen.
8. Den URL-Eintrag und anschließend den Drittanbieterzugriff jeweils mit dem
   Häkchen speichern. Der Eintrag sollte danach als aktiv angezeigt werden.

   ![T2med-Drittanbieter-URL für Kienzledoku eintragen](docs/images/t2med-drittanbieter-url.png)

   Der Screenshot zeigt einen älteren Eintrag mit der Bezeichnung `Whisper7`
   und einer alten URL. Bitte die passende aktuelle URL aus Schritt 6 verwenden.

9. Einen **Knopf in der Menüleiste einrichten** und ihm den soeben angelegten
   Drittanbieter-Eintrag **kienzledoku record** zuweisen. Damit wird Record für
   den aktuell geöffneten Patienten gestartet.

T2med ersetzt die Platzhalter selbst. Hinweise zu älteren Einträgen und zum
Direktbetrieb stehen im [Archiv](docs/archiv/direktbetrieb.md).

Aufnahme, Transkript und Entwurf bleiben im neuen Installerstand im Arbeitsspeicher.
**Schließen verwirft die offene Arbeit.** Erst die bewusste Übernahme schreibt
in T2med; vorher alle Felder ärztlich prüfen.

[Aufnahme, Prüfung und Übernahme im Detail](docs/bedienung.md)

## Weiterführende Informationen

- [Installation, Updates und Deinstallation](docs/installation.md)
- [Technik, Konfiguration und Fehlerhilfe](docs/technik.md)
- [Historisches zu Direktbetrieb und Connect](docs/archiv/direktbetrieb.md)
- [Änderungsverlauf](CHANGELOG.md) · [Sicherheit](SECURITY.md)

Entwicklungs- und Integrationsstand. Vor dem Einsatz den gesamten Ablauf mit
Testpatienten in der eigenen Umgebung prüfen.
