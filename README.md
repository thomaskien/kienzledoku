# KienzleDoku

KienzleDoku verbindet **T2med** mit den Programmen Ihrer Praxis. **Record** erstellt aus dem Arzt-Patienten-Gespräch einen Dokumentationsentwurf. Sie prüfen und bearbeiten ihn vor der Übernahme in die Patientenakte. Die KI läuft auf dem eigenen Rechner oder einem Server im Praxisnetz. KienzleDoku ist Open Source und kostenlos.

[Installation](docs/installation.md) · [Connect einrichten](docs/connect.md) · [T2med einrichten](#t2med-einrichten-und-verwenden) · [Record bedienen](docs/bedienung.md) · [Fehlerhilfe](docs/connect.md#fehlerhilfe)

![KienzleDoku Record mit Gespräch und strukturiertem Dokumentationsentwurf](docs/images/kienzledoku-record.jpg)

## Download und Installation

Der gemeinsame Installer richtet je nach Auswahl Arbeitsplatz, Praxisserver oder KI-Server ein. [Anleitung für alle Plattformen](docs/installation.md) · [Änderungsprotokoll](CHANGELOG.md)

| Plattform | Download |
| --- | --- |
| [macOS 2.2.3](docs/installation.md#macos) · Arbeitsplatz für Intel und Apple Silicon | [Universal-Client (DMG)](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/KienzleDoku-2.2.3-macOS-Universal-nur-Client.dmg) |
| [macOS 2.2.3](docs/installation.md#commander-auf-apple-silicon-einrichten) · Apple Silicon mit lokalem Commander | [Mit Serverkomponente (DMG)](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/KienzleDoku-2.2.3-macOS-Apple-Silicon-mit-Serverkomponente.dmg) |
| Ubuntu 24.04 oder 26.04 LTS · [Linux 2.2.3 x86_64](docs/installation.md#linux) | [Komplettpaket (tar.gz)](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/kienzledoku-2.2.3-linux-x86_64.tar.gz) |
| [Windows 2.2.3 x64](docs/installation.md#windows) · Arbeitsplatz, Server oder beides | [Setup (EXE)](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/kienzledoku-2.2.3-windows-x64-setup.exe) · [ZIP-Paket](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/kienzledoku-2.2.3-windows-x64.zip) |

[GitHub-Release](https://github.com/thomaskien/kienzledoku/releases/tag/v2.2.3) · [SHA-256-Prüfsummen](https://github.com/thomaskien/kienzledoku/releases/download/v2.2.3/SHA256SUMS) · [Hugging-Face-Zugang für die Sprechertrennung](docs/installation.md#hugging-face-token-einrichten)

**Quellcode der jeweiligen Pakete** · [macOS 2.2.3](https://github.com/thomaskien/kienzledoku/tree/e45a7c2acc82a327936c0e38d523086127bf8713) · [Linux 2.2.3](https://github.com/thomaskien/kienzledoku/tree/68c4503340c47ad92a924441311a62bc28a015ba) · [Windows 2.2.3](https://github.com/thomaskien/kienzledoku/tree/d8b54ee42bf8bb0928531cd0f770f74594cea815)

Für die Installation das passende Paket aus der Tabelle verwenden. Die drei Quellstände enthalten die jeweiligen plattformspezifischen Anpassungen. Der gemeinsame Entwicklungsstand unter `main` führt die Änderungen an Record und Commander zusammen. Die automatisch erzeugten Quellarchive auf der Release-Seite enthalten diesen gemeinsamen Stand.

**Beim Update auf 2.2.3** aktualisieren Sie Commander und alle Arbeitsplätze mit Record zusammen. Record zeigt [Vorschläge zu Dosierungen](docs/bedienung.md#dosierungsvorschläge-prüfen) zur Bestätigung an. Den deutschen Whisper-Vorlauf können Sie am Commander einstellen. Die zusätzliche Sozialanamnese ist standardmäßig ausgeschaltet.

**Am Mac** die „KienzleDoku Installer.app“ direkt im geöffneten DMG starten. Für Record, Diktat, SMS und die lokale Befundwand wird externes [CPython 3.12](docs/installation.md#python-312-installieren) benötigt. Der lokale Commander erfordert Apple Silicon und macOS ab 14.

**Bei Nutzung der Datenpflege zuerst den Server auf 1.1.1 aktualisieren**, danach die Arbeitsplätze auf Connect 2.2.0. Bei einer Neueinrichtung ist die IP-Beschränkung der iPad-Verwaltung ausgeschaltet. Ohne Beschränkung kann jeder Rechner mit Zugriff auf den Dienst ohne Verwaltungs-PIN iPads für die gesamte Praxis hinzufügen oder löschen. Bestehende Beschränkungen bleiben beim Update voreingestellt. [Datenpflege einrichten](docs/installation.md#datenpflege-einrichten-oder-aktualisieren)

**Unter Linux** können Sie auch den [Kurzaufruf für Commander oder Record](docs/installation.md#server-mit-einem-kurzen-aufruf-installieren) verwenden.

**Erstes Probediktat.** Sie brauchen ein Mikrofon und die Adresse eines erreichbaren Commanders. Öffnen Sie Record, speichern Sie die Verbindung und wählen Sie **Testpatient öffnen**. Die fiktive Sitzung greift auf keine T2med-Akte zu.

## Was möchten Sie tun?

Mit Connect 2.2 können Sie für jedes dieser sechs Module einen eigenen Knopf in T2med anlegen. Für einen Arbeitsplatz am Empfang mit SumUp und Datenpflege genügen Connect und die passenden Modulserver.

| Modul | Aufgabe und Anleitung |
| --- | --- |
| **Record** | [Ein Gespräch aufnehmen und dokumentieren](docs/bedienung.md#probediktat-ohne-t2med) |
| **OCR** | [Text aus Dokumenten erkennen](docs/connect.md#arbeitsplatz-und-ocr-dienst-auf-demselben-rechner) |
| **Befundwand** | [Vorhandene Befunde lesen](docs/connect.md#arztzimmer-mit-record-und-befundwand) |
| **SumUp** | [Kartenzahlungen vorbereiten](docs/connect.md#anmeldung-mit-sumup-sms-und-datenpflege) |
| **SMS** | [SMS aus der Patientenakte vorbereiten](docs/connect.md#anmeldung-mit-sumup-sms-und-datenpflege) |
| **Datenpflege** | [Stammdaten am iPad prüfen lassen](docs/connect.md#ipads-zuordnen-und-koppeln) |

## KienzleDoku Connect einrichten

**Connect** öffnet das zum T2med-Knopf passende Modul. Die Modulverwaltung installiert Programme und Dienste. In Connect legen Sie fest, welche davon dieser Rechner verwenden darf und wie sie T2med erreichen.

1. Öffnen Sie **KienzleDoku Connect**. Prüfen Sie oben die [FHIR-Adresse und den CDN-Port](docs/connect.md#t2med-verbindung). Beide gehören zu T2med.
2. Klappen Sie unter **Module** den gewünschten Namen auf. An einem Arbeitsplatz mit vorhandenem Praxisserver genügt für das jeweilige Servermodul **An diesem Arbeitsplatz verwenden**. **Dienst auf diesem Rechner freigeben** gehört auf den Rechner, auf dem dieser Dienst läuft.
3. Prüfen Sie die Einrichtung, speichern Sie und legen Sie anschließend die [Knöpfe in T2med](#t2med-einrichten-und-verwenden) an.

[![Connect im Arztzimmer mit Record und Befundwand, dargestellt mit fiktiven Praxisdaten](docs/images/connect-uebersicht.png)](docs/connect.md)

Im Beispiel sind Record und die Befundwand aktiv. Die [bebilderte Connect-Anleitung](docs/connect.md) zeigt auch die [Zertifikatsprüfung](docs/connect.md#zertifikate-prüfen-und-erneuern), die [Anmeldung mit zwei iPads](docs/connect.md#ipads-zuordnen-und-koppeln) und einen [kombinierten Arbeitsplatz und Server](docs/connect.md#arbeitsplatz-und-ocr-dienst-auf-demselben-rechner).

## T2med einrichten und verwenden

Für alle Module genügt die einmalige Aktivierung des Produktcodes. Ist **Dr. Thomas Kienzle - KienzleDoku** bereits aktiv, beginnen Sie bei Schritt 5. Die Darstellung kann je nach T2med-Version abweichen.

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

5. Den aktivierten Eintrag mit dem Stiftsymbol öffnen. Einen funktionierenden Record-Aufruf beibehalten. Für jedes weitere Modul eine **neue URL** anlegen.
6. Die [passende URL aus der Liste unter den Screenshots](#t2med-deep-links-zum-kopieren) vollständig einfügen. Alle drei Dollarzeichen müssen erhalten bleiben.
7. Einen eindeutigen Namen wie **Gespräch aufnehmen** oder **Befundwand** vergeben.
8. Erst die URL, dann den Drittanbieterzugriff jeweils mit dem Häkchen speichern. Der folgende ältere Screenshot zeigt die Position der Felder. Verwenden Sie für Name und URL die aktuellen Angaben aus Schritt 6 und 7.

   ![Älterer T2med-Dialog mit den Feldern für Bezeichnung und Drittanbieter-URL](docs/images/t2med-drittanbieter-url.png)

9. Einen **Knopf in der Menüleiste** einrichten und ihm den passenden Eintrag zuweisen. Den Aufruf mit einer Testakte prüfen. Bei Record beginnt die Aufnahme mit dem Patientenaufruf.

### T2med-Deep-Links zum Kopieren

Kopieren Sie für jeden Knopf **eine vollständige Zeile**. T2med ersetzt beim Aufruf die drei Platzhalter `${kontextId}`, `${fhirBasisUrl}` und `${oAuthToken}`. **Prüfen Sie auch bereits gespeicherte URLs.** Fehlt vor einer öffnenden Klammer das Dollarzeichen, ergänzen Sie es und speichern Sie die URL und den Drittanbieterzugriff erneut.

Für Record genügt eine der beiden ersten Vorlagen. Die weiteren Module setzen Connect 2.1 oder neuer voraus.

**Record · ab KienzleDoku 1.9.2**

```text
kienzledoku://record?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}
```

**Record · alternativ ab Connect 2.1**

```text
kienzledoku://?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}
```

**OCR**

```text
kienzledoku://?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}&aktion=ocr
```

**Befundwand**

```text
kienzledoku://?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}&aktion=befundwand
```

**SumUp**

```text
kienzledoku://?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}&aktion=sumup
```

**SMS**

```text
kienzledoku://?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}&aktion=sms
```

**Datenpflege · Standardgerät**

```text
kienzledoku://?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}&aktion=datenpflege
```

**Datenpflege · iPad Nr. 2**

```text
kienzledoku://?kontextId=${kontextId}&fhirBasisUrl=${fhirBasisUrl}&oAuthToken=${oAuthToken}&aktion=datenpflege&geraet=2
```

[Hinweise zu den einzelnen Knöpfen und Fehlerhilfe](docs/t2med.md) · [iPads zuordnen und koppeln](docs/connect.md#ipads-zuordnen-und-koppeln)

## Pegel einstellen

![Aufnahme-Einstellungen mit Stilleschwelle und Eingangspegel](docs/images/pegel.png)

Öffnen Sie während der Aufnahme **Aufnahme-Einstellungen**. Beobachten Sie den Pegel bei Raumgeräuschen und bei leiser Sprache. Setzen Sie die **Stilleschwelle** dazwischen. −60 dBFS ist empfindlicher als −40 dBFS. [Mikrofon und Spracherkennung einstellen](docs/bedienung.md#mikrofon-und-pegel)

## Technischer Ablauf

**Record** nimmt auf. Der **Commander** koordiniert Spracherkennung, optionale Sprechertrennung und Dokumentationsmodell. **Connect** vermittelt den Zugriff auf T2med. Vor der Übernahme prüfen Sie den Entwurf und setzen das Bestätigungshäkchen in Record.

<img src="docs/images/ki-ablauf.svg" width="600" alt="Schritte vom Gespräch bis zur Übernahme in T2med bei seriell oder parallel geladenen Modellen">

[Aufnahme, Prüfung und Übernahme](docs/bedienung.md) · [Technik und Betriebsarten](docs/technik.md)

## Hardware und Modelle

[Mehrsprachige Gespräche mit Record](docs/bedienung.md#mehrsprachige-gespräche) · [Commander für Chat und Transkription](docs/universal.md)

Die Wahl des KI-Modells hängt vor allem vom verfügbaren Speicher des Commanders ab. Für kleine NVIDIA-Karten gibt es [Profile ab 4 GB Grafikspeicher](docs/installation.md#modelle-und-verbindungen). Apple Silicon verwendet [gemeinsamen Arbeitsspeicher](docs/installation.md#ram-planung-auf-apple-silicon). Bei einem externen Commander übernimmt der Server die KI-Berechnung. KienzleBench 1.4 starten Sie unter Windows über das Startmenü, auf dem Mac und unter Linux über die Record-Einstellungen.

[Benchmarks und Modelle](https://kienzledoku.de/benchmarks.html) · [Grafikkarten und Kaufberatung](https://kienzledoku.de/grafikkarten.html) · [Hugging-Face-Zugang](docs/installation.md#hugging-face-token-einrichten)

## Sicherheitsgrenzen

- Erproben Sie den gesamten Ablauf in Ihrer eigenen Umgebung mit einer Testakte. Wählen Sie für SMS und Zahlungen eine simulierte Gegenstelle. Prüfen Sie bei jedem Patientenwechsel die Zuordnung im geöffneten Modul.
- Prüfen und korrigieren Sie jeden Dokumentationsentwurf ärztlich. **Fenster schließen und verwerfen** beendet die offene Arbeit in Record. Bei unklarer Übernahme zuerst in T2med nachsehen, ob der Eintrag schon vorhanden ist.
- Vergleichen Sie Zertifikatsfingerabdrücke vor einer Freigabe über einen unabhängigen Weg. Behandeln Sie geöffnete T2med-Links, Sitzungsadressen und Zugangsdaten vertraulich. [Technische Grenzen](docs/technik.md#technische-grenzen) · [Schwachstelle vertraulich melden](SECURITY.md#schwachstellen-vertraulich-melden)

## Videos

Die Videos zeigen zum Teil frühere Versionen. Die Schritte für die Modulverwaltung und Connect finden Sie in der [Installationsanleitung](docs/installation.md).

| Reihenfolge | Video |
| --- | --- |
| 1 | [Unter Windows installieren](https://www.youtube.com/watch?v=RlPRxwvj6ks) |
| 2 | [Unter Mac und Linux installieren](https://www.youtube.com/watch?v=_Mn_QjbPdmc) |
| 3 | [KienzleDoku mit 8 GB Grafikspeicher](https://www.youtube.com/watch?v=09TLE3R1GjU) |
| 4 | [KienzleDoku auf Proxmox & verschlüsseltes (auch Offsite-)Backup auf derselben Maschine.](https://www.youtube.com/watch?v=eprTQF6fTEU) |
| 5 | [Mikrofontest](https://www.youtube.com/watch?v=spvwjsQWLHA) |
| 6 | [GPU-Unlock unter Windows](https://www.youtube.com/watch?v=k0Zndclce9A) |
| 7 | [Lasttest](https://www.youtube.com/watch?v=-isFceLORfQ) |
| 8 | [Erstvorstellung KienzleDoku](https://www.youtube.com/watch?v=6l1U047NSwg) |

## Weiterführende Informationen

- [Installation, Updates und Deinstallation](docs/installation.md)
- [Connect für die Praxis](docs/connect.md) und [Verwaltung eines Servers ohne Desktop](docs/technik.md#grafische-verwaltung-auf-linux-ohne-desktop)
- [T2med-Vorlagen für alle Module](docs/t2med.md) und [Bedienung von Record](docs/bedienung.md)
- [Technik, Konfiguration und Fehlerhilfe](docs/technik.md)
- [Historisches zu Direktbetrieb und Connect](docs/archiv/direktbetrieb.md)
- [Änderungsverlauf](CHANGELOG.md) · [Sicherheit](SECURITY.md)
