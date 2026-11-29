# Installation

[Zur Übersicht](../README.md) · [T2med einrichten](../README.md#t2med-einrichten-und-verwenden)

KienzleDoku 1.8.10 umfasst den **Client** für die Aufnahme am Arbeitsplatz und den **Commander** für die KI-Verarbeitung. Mehrere Arbeitsplätze können denselben Commander im Praxisnetz verwenden. Für die Übergabe an eine echte Akte richten Sie T2med ein. Für ein Probediktat genügt **Testpatient öffnen** in den Record-Einstellungen.

[Installationspakete für alle Plattformen](https://github.com/thomaskien/kienzledoku/releases/tag/v1.8.10) · [SHA-256-Prüfsummen](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.10/SHA256SUMS)

## Hugging-Face-Token einrichten

Der KI-Server benötigt für den Download geschützter Modelle einen Hugging-Face-Zugang,
insbesondere für die **Sprechertrennung mit pyannote Community-1**. Ein reiner Client
an einem bereits eingerichteten Server benötigt dafür keinen eigenen Token. Unter Windows können Sie vollständige lokale Modelle oder ein vollständiges Modellarchiv für die Sprechertrennung auch ohne Token verwenden.

1. Bei [Hugging Face](https://huggingface.co/join) ein Konto erstellen oder anmelden.
2. Die [Modellseite von pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) öffnen, die angezeigten Bedingungen lesen und akzeptieren. Die abgefragten Angaben ausfüllen und die Zugriffsfreigabe abwarten. **Token und Modellfreigabe müssen zum selben Konto gehören.**
3. Unter [Settings → Access Tokens](https://huggingface.co/settings/tokens) auf **New token** klicken. Als Namen beispielsweise `KienzleDoku` und als Typ **Read** wählen. Schreibrechte sind für den Download nicht erforderlich. Alternativ ist ein **Fine-grained**-Token mit Lesezugriff auf die benötigten, freigeschalteten Modell-Repositories möglich. [Token-Typen bei Hugging Face](https://huggingface.co/docs/hub/security-tokens).
4. Den erzeugten Token kopieren; er beginnt mit `hf_`. Im grafischen Installer unter **Sprache → Hugging-Face-Token** einfügen und die Installation fortsetzen. Der Linux-Installer fragt nach dem **Hugging-Face-Read-Token**: Die Eingabe bleibt unsichtbar, auch beim Einfügen; anschließend Enter drücken.

**Falls der Download scheitert:** Modellseite mit demselben Konto öffnen und prüfen,
ob der Zugriff freigegeben ist. Danach Token, Leserechte und vollständiges Einfügen
prüfen. Ein Token allein ersetzt die Modellfreigabe nicht. Bei weiteren geschützten
Modellen gelten die Bedingungen auf deren jeweiliger Modellseite.
[Hilfe zu Modellfreigaben](https://huggingface.co/docs/hub/models-gated).

Den Token wie ein Passwort behandeln und nicht in Screenshots oder Fehlermeldungen
veröffentlichen. Vorhandene Tokens können bei Updates wiederverwendet werden.
Die Modellverarbeitung läuft nach dem Download auf der eigenen Hardware.

## Windows

**Client:** Windows 10/11 x64 und ein Mikrofon. Python und Audio-Laufzeit sind im
Setup enthalten. Fehlende WebView2- und Microsoft-Visual-C++-Laufzeiten richtet
der neue Installer bei Bedarf ein; dafür kann eine Administratorfreigabe nötig sein.

**Eigener KI-Server:** Windows 11 x64, unterstützte NVIDIA-GPU ab 4 GB VRAM,
passender NVIDIA-Treiber und aktivierte CPU-Virtualisierung. WSL/Ubuntu und
benötigte Linux-Komponenten werden eingerichtet. Für diesen Schritt sind
Administratorrechte und gegebenenfalls ein Neustart erforderlich. RAM und
freier Speicherplatz richten sich nach den gewählten Modellen.

1. Die Windows-x64-Setup-Datei aus den [Releases](https://github.com/thomaskien/kienzledoku/releases) laden und starten.
2. Client, Server oder beides wählen. Den Assistenten bis zur Zusammenfassung durchgehen.
3. Installation starten und bis zur abschließenden Prüfung warten.
4. Bei Clientinstallation die angezeigte Adresse in [T2med einrichten](../README.md#t2med-einrichten-und-verwenden).

[Unter Windows installieren](https://www.youtube.com/watch?v=RlPRxwvj6ks)
· [GPU-Unlock unter Windows](https://www.youtube.com/watch?v=k0Zndclce9A)

## macOS

| Was soll dieser Mac tun? | Paket und Voraussetzungen |
| --- | --- |
| Gespräche aufnehmen und einen vorhandenen Commander verwenden | [Universal-Client](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.10/KienzleDoku-1.8.10-macOS-Universal-nur-Client.dmg) für Intel und Apple Silicon. Sie benötigen ein Mikrofon und die Adresse Ihres Commanders. |
| Die KI-Modelle lokal ausführen | [Client und Commander](https://github.com/thomaskien/kienzledoku/releases/download/v1.8.10/KienzleDoku-1.8.10-macOS-Apple-Silicon-mit-Serverkomponente.dmg) für Apple Silicon, macOS 14 oder neuer und mindestens 16 GB gemeinsamen Arbeitsspeicher. Größere Modelle benötigen mehr Speicher. Die Client-App ist ebenfalls enthalten. |

### Python 3.12 installieren

Beide Pakete verwenden ein **extern installiertes CPython 3.12** für den Prozessor des Mac. Lassen Sie Python installiert, solange Sie KienzleDoku verwenden.

- **Mit Homebrew** installieren Sie die gepflegte 3.12-Reihe im Terminal mit `brew install python@3.12`. Eine vorhandene Homebrew-Installation dieser Version aktualisieren Sie mit `brew upgrade python@3.12`. [Homebrew-Formel](https://formulae.brew.sh/formula/python@3.12)
- **Mit grafischem Installer** wählen Sie bei Python.org **macOS 64-bit universal2 installer** und öffnen die geladene `.pkg` per Doppelklick. Dieser Installer ist Version 3.12.10. Spätere Sicherheitskorrekturen der 3.12-Reihe sind darin nicht enthalten. [Python.org-Download](https://www.python.org/downloads/release/python-31210/)

### Arbeitsplatz einrichten

1. Öffnen Sie das passende DMG und ziehen Sie **KienzleDoku.app** nach **Programme**. Alternativ können Sie den Programme-Ordner Ihres Benutzers verwenden.
2. Starten Sie die kopierte App. Beim ersten Start tragen Sie die Commander-Adresse und gegebenenfalls den Commander-Zugang ein. Für den Praxisbetrieb geben Sie auch die T2med-Verbindung an. Vorhandene Arbeitsplatz-Einstellungen übernimmt die App.
3. Speichern Sie die Einrichtung. Öffnen Sie die App ohne Patientenaufruf, um zu den Einstellungen zu gelangen. Wählen Sie **Testpatient öffnen**, starten Sie ein kurzes Diktat und erlauben Sie bei der ersten Aufnahme den Mikrofonzugriff. Nach dem Stoppen erscheinen Transkript und Dokumentationsentwurf. In der Testsitzung sind T2med-Aktionen gesperrt.
4. Für echte Akten hinterlegen Sie den zur Betriebsart passenden Aufruf in T2med. **KienzleDoku.app** verarbeitet sowohl Record- als auch Connect-Aufrufe. Öffnet sich noch ein alter Starter, beenden Sie die App und starten Sie sie bei gedrückter **Wahltaste (⌥)**. Ab macOS 12 können Sie **Zuordnen** wählen. [T2med einrichten](../README.md#t2med-einrichten-und-verwenden)

### Commander auf Apple Silicon einrichten

1. Öffnen Sie das DMG **Client und Commander**. Starten Sie darin **Commander installieren.app**.
2. Wählen Sie Dienste und Modelle für diesen Mac. Für geschützte Modelle halten Sie den Hugging-Face-Lesezugang bereit. Soll der Commander weitere Arbeitsplätze bedienen, wählen Sie die Freigabe fürs Praxisnetz. [Hugging-Face-Zugang einrichten](#hugging-face-token-einrichten)
3. Soll dieser Mac auch aufnehmen, aktivieren Sie **Diesen Mac auch als Arbeitsplatz einrichten**. Der Assistent speichert die Verbindung für den angemeldeten Benutzer. Kopieren Sie **KienzleDoku.app** nach **Programme** und öffnen Sie sie dort.
4. Tragen Sie auf weiteren Arbeitsplätzen die angezeigte LAN-Adresse und bei aktiviertem Zugriffsschutz den zugehörigen Commander-Zugang ein.

### Wenn macOS den ersten Start blockiert

Die Apps sind lokal signiert. Eine Apple-Notarisierung liegt für diese Ausgabe nicht vor. Haben Sie die App aus diesem Release geladen und ihre Prüfsumme bestätigt, versuchen Sie, die betreffende App zu öffnen. Bei einer Warnung zum nicht verifizierten Entwickler können Sie sie unter **Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen** einzeln freigeben. Für Client und Commander kann macOS jeweils eine eigene Bestätigung verlangen. Bei erlaubtem Schreibtischzugriff liegen technische Einrichtungsprotokolle auf dem Schreibtisch. [Apple-Anleitung zur App-Freigabe](https://support.apple.com/de-de/102445)

### Mac aktualisieren oder deinstallieren

Schließen Sie laufende Aufnahmen und beenden Sie die Client-App. Kopieren Sie beim Update die neue **KienzleDoku.app** nach **Programme** und ersetzen Sie die bisherige App. Öffnen Sie zum Aktualisieren des lokalen Servers **Commander installieren.app** aus dem Server-DMG.

Zum Entfernen des Clients wählen Sie in seinen Einstellungen **Client deinstallieren …**. Prüfen Sie den angezeigten Installationsort und bestätigen Sie das Verschieben in den Papierkorb. Sie können dabei zusätzlich Client-Einstellungen und den gespeicherten Commander-Zugang entfernen. Die Deinstallation des lokalen Commanders und die Auswahl seiner Modelldaten erfolgen im Commander-Installer.

## Linux

**Linux-Installer:** Sie wählen die GPU für Whisper, pyannote und das LLM getrennt.
Large v3 und Large v3 Turbo stehen beide mit INT8/FP32 zur Wahl. Der Installer
zeigt auch Modelle, deren gemessene Prozessspitze den physischen VRAM der gewählten
Karte übersteigt. Für Kombinationen verwenden Sie den [VRAM-Rechner](https://kienzledoku.de/benchmarks.html#vram).
Bei einem Update dient die bisherige GPU als Vorgabe für die lokalen Komponenten.
Die bestätigte Zuordnung wird anhand der GPU-UUID gespeichert. [Linux-Paketanleitung](../linux/README.md)

Vorgesehen für **Ubuntu 24.04 oder 26.04 LTS x86_64**. Der lokale KI-Server benötigt eine
unterstützte NVIDIA-GPU mit Compute Capability 7.5 oder neuer (z. B. GTX 1650, RTX 20) mit mindestens 4 GiB VRAM und 20 GiB RAM,
einen funktionierenden NVIDIA-Treiber ab Version 580 sowie Speicherplatz für die ausgewählten
Modelle. Der Client benötigt eine Desktop-Sitzung und ein Mikrofon. Der
Download-Starter benötigt `bash`, `wget` und `python3`.

### Server mit einem kurzen Aufruf installieren

```bash
wget -O install_linux.sh https://kienzledoku.de/install_linux.sh && \
bash install_linux.sh --components server
```

Der Starter ermittelt die neueste veröffentlichte, nicht als Vorabversion
markierte Linux-Ausgabe. Er lädt das fertige Archiv und die zugehörige
SHA-256-Datei, prüft beide, entpackt in ein eigenes temporäres Verzeichnis und
startet den enthaltenen Installer. Bei fehlendem Paket, Downloadfehler oder
abweichender Prüfsumme endet er vor der Installation.

Die verwendeten Dateien stammen aus demselben Release; eine reine Windows-Ausgabe
verändert die Auswahl des Linux-Pakets nicht.

### Client mit einem kurzen Aufruf installieren

Am Arbeitsplatz mit Desktop-Sitzung und Mikrofon als angemeldeter Benutzer ausführen:

```bash
wget -O install_linux.sh https://kienzledoku.de/install_linux.sh && \
bash install_linux.sh --components client
```

Der Client benötigt die Adresse des vorhandenen KI-Servers und die T2med-Anbindung.
Auch dieser Aufruf wartet auf ein freigegebenes Linux-Paket. Nicht als root starten.

### Weitere Komponentenauswahl

Ohne Komponentenvorgabe öffnet der Installer seine Auswahl:

```bash
bash install_linux.sh
```

Für **Client** oder **beides** den Starter als angemeldeter Desktop-Benutzer
aufrufen. Systemrechte fordert der Installer bei Bedarf über `sudo` an. In einer
Root-Shell ausschließlich `--components server` verwenden. Ein Wechsel nach
`/root` ist nicht erforderlich.

### Bereits heruntergeladenes Paket

Wer das Archiv und dessen `.sha256`-Datei manuell aus demselben Release lädt,
prüft die Prüfsumme, entpackt das Archiv und startet darin `./install_linux.sh`.
Der im Paket enthaltene Installer und der Download-Starter haben denselben Namen;
der Starter lädt das Paket, der enthaltene Installer führt die Einrichtung aus.

[Unter Mac und Linux installieren](https://www.youtube.com/watch?v=_Mn_QjbPdmc)
· [Quellcode des Download-Starters](../bootstrap/install_linux.sh)

## Modelle und Verbindungen

Der Assistent zeigt die zur Hardware passenden Modelle und die Stufen
**Basis**, **Gründlich** und **Sehr gründlich**. Modelle, Felder und Prompt
werden am Commander eingerichtet. Der Client verwendet dessen gemeinsame
Adresse, normalerweise `http://SERVER:8185` – keine einzelnen KI-Dienstadressen.

Internet wird für benötigte Komponenten und Modelle gebraucht. Geschützte
Hugging-Face-Modelle erfordern die Annahme der Modellbedingungen und ein
Lesetoken: [Hugging-Face-Token Schritt für Schritt einrichten](#hugging-face-token-einrichten). Vorhandene Tokens und Konfigurationswerte werden bei Updates als
Vorgaben übernommen; Tokenwerte nicht in Screenshots oder Protokollen weitergeben.

[Benchmarks und Modelle](https://kienzledoku.de/benchmarks.html)
· [Grafikkartenauswahl](https://kienzledoku.de/grafikkarten.html)

## Aktualisieren und deinstallieren

Schließen Sie vor einem Update die laufende Aufnahme. Für macOS gilt die [Anleitung für Update und Deinstallation](#mac-aktualisieren-oder-deinstallieren). Unter Windows und Linux starten Sie den neuen Installer und wählen die gewünschten Komponenten. Prüfen Sie die übernommenen Einstellungen und Modelle in der Zusammenfassung.

Der Windows-Assistent bietet die Deinstallation für Client, Server oder beide Komponenten an. Unter Linux starten Sie die Deinstallation im entpackten Paket, beispielsweise für den Server:

```bash
./install_linux.sh --uninstall --components server
```

Für `client` und `both` als Desktop-Benutzer starten. Offene Aufnahmen nicht durch
eine Deinstallation beenden.

### Verteilte Sprechertrennung und kleine Grafikkarten (1.8.1)

Für die Sprechertrennung kann im Installer eine eigene **Commander-Adresse** mit
optionalem Token angegeben werden, genau wie für die Dokumentation. Ohne Adresse
bleibt sie lokal. Der Zielrechner kann die Rolle „Nur Sprechertrennung“ oder
„Dokumentation und Sprechertrennung“ übernehmen. ASR-Audio wird unverändert mit
seinen Pausen weitergereicht; die lokale Diarisierung wird dafür nicht geladen.

Im gemeinsamen Installer 1.8.10 stehen für 4 GB VRAM **Gemma 4 E2B QAT Q4_0** (8.192 Kontexttoken) und das bereits
vorhandene **Qwen3.5 4B Q4** (32.768 Kontexttoken) zur Wahl. Dazu **Whisper Large v3
Turbo · 8 Bit**, **verschärft seriell** und **serielle Sprechertrennung** wählen.
Andere GPU-Nutzer benötigen ebenfalls Speicher; die gesamte Kartenkapazität ist
keine Zusage, dass neben anderen Anwendungen genügend Speicher frei bleibt.
Vorhandene Installationen behalten ihre bisherige Whisper-Auswahl beim Update.

Das Gemma-Paket entspricht dem [4-GB-Benchmark](https://kienzledoku.de/benchmarks/data/gemma-4gb-2026-11-09/gemma4-e2b-qat-q4-review.html):
[Text-GGUF von xbill9](https://huggingface.co/xbill9/gemma-4-E2B-it-qat-q4_0-exact-gguf).
Linux/WSL nutzt [faster-whisper Turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo)
mit `int8_float32`; Apple Silicon die [MLX-8-Bit-Variante](https://huggingface.co/mlx-community/whisper-large-v3-turbo-8bit).
Downloads sind auf feste Revisionen und Prüfsummen festgelegt. Audio bleibt bei
Turbo im Speicher; der bisherige VAD- und Zeitstempelvertrag bleibt erhalten.

### Ubuntu 26.04 und Betriebssystem-Upgrades

Seit Version 1.8.2 unterstützt KienzleDoku auch Ubuntu 26.04. Client und KI-Worker erhalten
dort eine eigene geprüfte Python-3.12-Laufzeit; das Ubuntu-System-Python wird
nicht geändert. Auf 24.04 bleibt die bisherige Python-3.12-Einrichtung erhalten.
Der CUDA-Build verwendet auf 26.04 Toolkit 13.4 aus der passenden NVIDIA-Paketquelle.
Nach einem Ubuntu-Upgrade den Installer erneut starten, damit Python-Umgebungen
und native Programme geprüft beziehungsweise neu erstellt werden. Vorhandene
Modelle und Einstellungen werden übernommen.

### RAM-Planung auf Apple Silicon

Der Commander-Installer zeigt die RAM-Einschätzung im Schritt „Modelle auswählen“. Das Modell mit dem höchsten Bedarf unter den aktiven Qualitätsstufen bestimmt die Empfehlung. Weitere heruntergeladene LLMs belegen erst beim Laden Arbeitsspeicher. Dienste auf einem anderen Commander werden dort eingeplant.

Die LLM-Werte sind RSS-Spitzen aus GP60-Läufen auf einem Mac mini M4 mit 32 GiB, einem Slot und 32.768 eingestellten Kontextplätzen. Beim E2B verwendet der Installer 8.192 Plätze. Für Whisper Large v3 wurden 3,53 GiB RSS gemessen, für Turbo 8-Bit 1,14 GiB RSS und 2,49 GiB physischer Speicherbedarf. Bei Turbo fließen 2,49 GiB in die Planung ein. pyannote erreichte 5,2 GiB physischen Speicherbedarf in einem Kurztest. Dafür sind 6 GiB veranschlagt.

Je Betriebsart zählt die Phase mit dem höchsten Bedarf. Der Richtwert ist die Summe ihrer gleichzeitig geladenen Komponenten plus 8 GiB für macOS, weitere Anwendungen und freie Reserve, mindestens jedoch der katalogisierte Gesamt-RAM des jeweiligen LLM. Die 8 GiB sind eine Planungsannahme. Für große Akten, lange Mehrsprechergespräche und Macs mit hoher Hintergrundlast kann der tatsächliche Bedarf höher liegen. Messhinweise bei einzelnen Profilen ergänzen den rechnerischen Vergleich.

Für Gemma 4 E4B QAT Q4_0 setzt der Installer 16 GiB als geschätzte Untergrenze an, für Gemma 4 26B-A4B QAT Q4_0 sind es 32 GiB. Beim 26B-Modell waren sechs von zwölf Antworten im GP60-Test formal gültig. Alle sechs langen Antworten scheiterten an der JSON-Prüfung. Das früher vermessene 31B-Modell entfällt seit 1.8.7.
