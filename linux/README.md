# kienzledoku 1.9.2 für Ubuntu 24.04/26.04 x86_64

## Neu in 1.9.2

- Record zeigt Qualitätsstufe und Modellname für jedes installierte LLM. Eine neue Aufnahme beginnt mit dem residenten Modell. Über „Neu zusammenfassen“ lässt sich dasselbe Transkript mit einem anderen Modell vergleichen.
- Bei einer Nachanalyse misst der Commander nach dem Entladen des bisherigen LLM den freien Speicher auf der Ziel-GPU. Der Richtwert des neuen Modells plus 1.024 MiB Reserve entscheidet, ob Audio-Modelle auf dieser GPU Platz machen. Alternativ lässt sich beim Installieren „bei jedem Modellwechsel“ wählen.
- Für pyannote stehen „Immer im Grafikspeicher halten“, „Gemeinsam mit Whisper laden und entladen“ und „Nur zur Sprechertrennung laden“ zur Wahl.
- KienzleBench 1.4 liegt bei. Die Checkbox „pyannote für den Benchmark entladen“ gilt bis zum Ende oder Ablauf der jeweiligen Sitzung. Der Commander meldet das Entladen und die Wiederherstellung.
- Bei der Installation können abgewählte LLM-Dateien nach Einzelwahl und Bestätigung von der Festplatte entfernt werden. Der Installer prüft die Dateien und schützt gemeinsam benötigte Modellteile.

Unter „Sehr gründlich“ steht zusätzlich Qwen4 35B-A3B UD-IQ4_XS ohne MTP zur Wahl (32.768 Token, gemessene Prozessspitze 19.714 MiB im Kontexttest). Für UD-Q4_K_M mit MTP empfiehlt der Installer mehr als 24 GB Grafikspeicher. Die Auswahl ist auf kleineren Karten weiterhin möglich.

## Neu in 1.9

Beim Aufruf aus T2med fordert Record den Vordergrund an und gibt der Dokumentation den Tastaturfokus. Unter Wayland verwendet Record das Aktivierungstoken des aufrufenden Desktops.

Vor der Übernahme in T2med die Dokumentation prüfen, bei Bedarf korrigieren und das Kontrollkästchen bestätigen. Bei „Aufnahme fortsetzen“ und „Neu zusammenfassen“ ist eine neue Bestätigung erforderlich.

Für „Sehr gründlich“ stehen drei weitere Modelle zur Wahl. Bonsai 2 27B PTQ1_0 läuft ohne Thinking mit 8.192 Token Kontext. Qwen4 35B-A3B UD-IQ3_XXS läuft ohne MTP, UD-Q4_K_M mit integriertem MTP. Beide Qwen4-Profile verwenden 32.768 Token. Der Installer lädt bei Qwen4 beide GGUF-Teile und baut die zur Auswahl passende CUDA-Laufzeit. Die VRAM-Angaben beziehen sich auf die gemessene Prozessspitze des einzelnen LLM. [VRAM-Rechner und Messungen](https://kienzledoku.de/benchmarks.html#vram)

Das Archiv entpacken, ein Terminal im entpackten Ordner öffnen und ausführen:

```sh
./install_linux.sh
```

Für **client** oder **both** als normaler, angemeldeter Desktop-Benutzer
starten. Nur der Server-Helfer fordert dann bei Bedarf Administratorrechte über
sudo an. Ein Root-Start ist ausschließlich für **server** erlaubt; dort wird
kein weiteres sudo verwendet. Client und Server können auf demselben Rechner
laufen.

Für ein Probediktat Record im Anwendungsmenü starten und in den Einstellungen
**Testpatient öffnen** wählen. Mit der gespeicherten Commander-Adresse lassen sich
Aufnahme, Transkription und Dokumentation ohne T2med ausprobieren.

Serverauswahl als normaler Benutzer (sudo wird nur für den geschützten
Server-Schritt aufgerufen):

```sh
./install_linux.sh --components server
```

In einer bereits geöffneten Root-Shell gilt derselbe Befehl; auch dort wird
kein sudo vorangestellt.

Client: GTK4/WebKitGTK, PortAudio, Python und Connect. Die benötigten Pakete und
eine eigene Python-Umgebung werden eingerichtet. Der Ubuntu-Schutz für
Benutzernamensräume bleibt erhalten; nur das native Aufnahmefenster erhält das
gezielte AppArmor-Profil. Die Aufnahme läuft ohne lokale Entwurfsablage.

Für den Server ist ein funktionierender NVIDIA-Treiber mit Compute Capability 7.5
oder neuer erforderlich (beispielsweise GTX 1650, RTX 2070 oder RTX 3090).

Wählen Sie für Whisper, pyannote Community-1 und das LLM jeweils die GPU.
Mehrere Dienste dürfen dieselbe Karte verwenden. Bei einer einzelnen Karte
zeigt der Installer die Zuordnung an. Beim Update übernimmt er den bisherigen
GPU-Index als Vorschlag für jeden lokalen Dienst. Nach der Bestätigung speichert
er die GPU-UUIDs, damit die Dienste auch bei geänderter Nummerierung auf der
gewählten Karte starten.

Whisper Large v3 und Large v3 Turbo arbeiten beide mit CUDA INT8/FP32.
Ab 1.8.8 unterstützt der Whisper-Endpunkt `/v1/asr/final-block` das optionale
Formularfeld `kienzlefon_vad`. Mit `true` aktiviert der Aufrufer die
Sprachaktivitätserkennung. Das Ergebnisfeld `vad_no_speech` zeigt an, ob
der Filter die gesamte Aufnahme als Stille eingestuft hat. Ohne Angabe
bleibt die Sprachaktivitätserkennung ausgeschaltet.

Sie wählen das Whisper-Modell, die zu installierenden LLMs und deren Betriebsart.
Die Liste enthält auch Gemma 4 E4B QAT Q4_0. Der Installer vergleicht die
gemessene Prozessspitze für das jeweilige Modell mit dem physischen VRAM der
zugewiesenen GPU. Modelle über dieser Grenze bleiben auswählbar. Auch unterhalb
der Grenze können weitere Dienste, der Desktop oder der Treiber den verfügbaren
Speicher einschränken. Bei Speichermangel kann der gewählte Dienst beim Laden
oder bei der Verarbeitung scheitern.

Vergleichen Sie komplette Modellkombinationen im
[VRAM-Rechner](https://kienzledoku.de/benchmarks.html#vram). Für die Offline-Anzeige
verwendet der Installer die Messungen vom 26. November 2026 bei dem angegebenen
LLM-Kontext. Für Whisper Turbo stammt die Prozessspitze von der GTX 1660 SUPER,
für Large und pyannote von der RTX 3090 (pyannote mit 2.048 MiB Allocator-Budget).
Die Modelle werden beim Download anhand der hinterlegten Prüfsummen geprüft.

Der Commander läuft als systemd-Dienst. Den Status zeigt
`systemctl status kienzledoku-commander`.

T2med-Aktivierung: **Drittanbieter-Zugriffe verwalten → Per Produktcode aktivieren →
Produktcode `kienzledoku` eingeben und bestätigen**. Danach erscheint
**Dr. Thomas Kienzle - KienzleDoku** mit einem **grünen Statuspunkt**.
Das Linux-Paket 1.9.2 enthält den endgültigen Hersteller-Key in kompilierten
Binärdateien. Für die URL den aktivierten **KienzleDoku**-Eintrag verwenden.
Öffentliche Quellcode-Builds ohne privaten Build-Eingang verwenden weiterhin den Demo-Key. Die verlinkte GitHub-Anleitung zeigt alle Schritte mit Bildern.

Nach der Clienteinrichtung zeigt das Terminal die vollständige T2med-Adresse
zum Kopieren sowie die Drittanbieter-Anleitung:
[Einrichtung auf GitHub](https://github.com/thomaskien/kienzledoku#t2med-einrichten-und-verwenden).

`./install_linux.sh --self-test` prüft das Paket ohne Installation.
`./install_linux.sh --components both --plan` zeigt den vorgesehenen Umfang
ohne Systemänderungen. Der Plan ist auch als root rein beschreibend; eine echte
Clientinstallation als root bleibt gesperrt.

## Deinstallation

Der Textassistent kann Client, Server oder beide Komponenten gezielt entfernen:

```sh
./install_linux.sh --uninstall --components client
./install_linux.sh --uninstall --components server
./install_linux.sh --uninstall --components both
```

Client und **both** als angemeldeter Desktop-Benutzer starten. Bei **server**
fordert der Assistent bei Bedarf sudo an; in einer Root-Shell wird kein sudo
benötigt. Vor dem Löschen zeigt er eine Zusammenfassung und verlangt eine
Bestätigung. Heruntergeladene Kienzledoku-Modelle sowie technische Einstellungen
und Protokolle bleiben standardmäßig erhalten und werden nur nach getrennter
ausdrücklicher Auswahl gelöscht. Externe Modellarchive, Hugging-Face-Caches,
Treiber, Systempakete sowie gemeinsam verwendete GTK-/AppArmor-Helfer bleiben
unverändert.

Eine offene Aufnahme oder laufende Serverinstallation blockiert die
Deinstallation. Gleichnamige fremde Dienste und Dateien werden nicht entfernt;
bei unsicherer Zuordnung oder Symlinks bricht der Assistent vor Änderungen ab.

Ein vollständiger Desktop-/GPU-Installationslauf dieser Ausgabe steht aus. Ein
vorhandener produktiver Server wird durch das Bauen des Pakets nicht verändert;
der spätere Installer richtet seine systemd-Dienste ein.

## Ubuntu 26.04

Unterstützt werden Ubuntu 24.04 und 26.04 LTS auf x86_64. Auf 26.04 richtet
der Installer eine eigene, per SHA-256 geprüfte Python-3.12-Laufzeit für Client
und KI-Worker ein. Das System-Python bleibt unverändert. Vorhandene
KI-Python-Umgebungen werden bei einem Wechsel des Basisinterpreters neu erstellt;
Modelle und Einstellungen bleiben erhalten. Für den CUDA-Build wird auf 26.04
Toolkit 13.4 aus der offiziellen ubuntu2604-Paketquelle verwendet. Ein passender
NVIDIA-Treiber muss bereits installiert sein; das Setup installiert nur das Toolkit.

Nach einem Betriebssystem-Upgrade den Installer erneut ausführen. Der Client
wird neu gebaut, die KI-Python-Umgebungen werden geprüft und llama.cpp für das
aktuelle Betriebssystem neu kompiliert.

## KienzleBench starten

Ab Linux 1.8.10 richtet der Installer für Client, Server und kombinierte
Installationen den Shell-Befehl `kienzlebench` ein. Er funktioniert aus jedem
Verzeichnis. Im Record-Client öffnet **Einstellungen → KienzleBench starten**
dieselbe Browseroberfläche. Mit `kienzlebench -version` lässt sich die
beigelegte Version 1.4 prüfen.

Beim Start über SSH gibt `kienzlebench -no-open -stay` eine lokale URL aus.
Leiten Sie den darin angezeigten Port per SSH auf Ihren Arbeitsplatz weiter
und öffnen Sie dort die vollständige URL. Berichte und KienzleBench-Einstellungen
liegen pro Benutzer unter `~/.local/share/kienzlebench/` (bei gesetztem
`XDG_DATA_HOME` unter `$XDG_DATA_HOME/kienzlebench/`).

Die Serverprüfung unterstützt den aktuellen Status von Whisper Large v3 und
Turbo. Sie wartet bei einem Modellwechsel auf einen stabilen Status und prüft
die Modellidentität auch nach der Rückkehr aus dem Standby.
