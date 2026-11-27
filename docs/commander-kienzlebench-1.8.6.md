# Übergabe an KienzleBench 1.3 · Commander 1.8.6

Der Entwicklungszweig `prepare/commander-1.8.6` baut auf `791279c` (Windows und Linux 1.8.4) auf und enthält die Mac-Installerauswahl aus 1.8.5. Der Commander implementiert die folgenden additiven Felder in der gemeinsamen Python-Laufzeit und in der Linux-/WSL-Auslieferung. Die portable Beilage Kienzlebench 1.3 wertet diese Felder im kopierbaren Ergebnisbericht aus.

## Schnittstellen

| Abfrage | Daten |
| --- | --- |
| `GET /v1/runtime/capabilities` | `runtime_components`, `runtime_memory` und `benchmark_memory_statistics` sind boolesch. `completed_memory_sessions` gibt die Zahl abrufbarer abgeschlossener Sitzungen an. |
| `GET /v1/runtime/components` | `components` ist ein Objekt mit einem Eintrag für jede lokale aktivierte Rolle aus `asr`, `llm`, `diar` sowie für `commander`. |
| `GET /v1/runtime/memory` | Komponentenwerte und unabhängig gemessene Systemwerte. Diese Abfrage funktioniert auch vor einem Test und während der Nachkühlung. |
| `GET /v1/benchmark/session` | Das zusätzliche Objekt `memory_statistics` gehört zur Sitzung im Header `X-Kienzledoku-Benchmark-Session`. Auch Start, Keepalive und Ende liefern die Sitzungsansicht. |

Es gilt der vorhandene optionale Bearer-Token. `context.commander_instance` ist pro Commander-Prozess eindeutig und ändert sich beim Neustart. Der Client ordnet die primäre Antwort seiner abgefragten Adresse zu. Bei getrennten Diensten stehen die Antworten anderer Commander unter `remote_llm` bzw. `remote_diar`, jeweils mit `source`, `status` und `data`. Alle Komponenten und Systemzähler innerhalb einer Antwort gehören zum selben Host. Für entfernte Dienste eröffnet KienzleBench wie bisher eigene Sitzungen.

Die Beispieldatei enthält vier vollständige HTTP-Antwortkörper eines lokalen Test-Commanders mit synthetischen Workern und eingespeisten Speicherwerten. [JSON-Beispiele](examples/commander-memory-1.8.6.json)

## Modell und Laufzeit

`configured_model` und `label` beschreiben die Konfiguration. `actual_model` enthält eine bestätigte Identität oder `null`. Die Herkunft steht in `identity_source` (`worker_confirmed`, `configured_only`, `commander`, `unavailable`). Für den Bericht bevorzugt der Client `actual_model` und beschriftet einen Rückgriff auf `configured_model` als „konfiguriert“. `state` beschreibt u. a. `unloaded`, `loading`, `unloading`, `ready`, `working`, `error` oder `unknown`. `backend`, `backend_version`, `precision`, `precision_source`, `devices` und UTC-`measured_at` ergänzen die Angaben.

- Der native CT2-Worker prüft beim erfolgreichen Laden, ob die Gewichtedatei noch denselben Fingerabdruck wie bei der Prüfsummenprüfung des Installers hat. Ein fehlender oder überholter Nachweis ergibt `actual_model: null`. Beim MLX-Worker und beim kombinierten Whisper-Worker wird die geladene Modellarchitektur anhand der Dimensionen geprüft. Die bestätigten Varianten heißen `large-v3` und `large-v3-turbo`.
- Der lokale LLM-Prozess bestätigt den geladenen Modellpfad über seine Backend-Eigenschaften. Der Commander gibt die zugehörige Modellkennung aus. Wenn sich die GGUF-Quantisierung aus dem Dateinamen ergibt, lautet `precision_source` ausdrücklich `model_filename`.
- Der pyannote-Worker meldet die Community-1-Kennung beim geladenen verwalteten Repository. Der Mac-Worker prüft hierzu die bekannte Pipeline-Konfiguration vor und nach dem Laden. Die Geräteangabe eines CUDA-Workers kann dessen lokale Nummerierung verwenden. Bei einer gespeicherten GPU-Zuordnung enthält `assigned_gpu` den aufgelösten physischen Index, falls verfügbar.

## Speicherzähler

Alle maschinenlesbaren Speichergrößen sind ganzzahlige Bytes. Jede Komponente und `system` besitzen `ram` und `gpus`. Ein Zähler enthält `bytes`, `source`, `status` und `reason`. Ein verfügbarer Wert hat `status: available`. Für fehlende oder mehrdeutige Messungen gilt `bytes: null`, `status: unavailable` mit Grund. `process_instance` trennt Prozessgenerationen anhand von PID und Startzeit auf demselben Host. `measured_at` bezeichnet die Stichprobe, deren Einzelabfragen zeitlich nahe beieinanderliegen.

| Quelle | Bedeutung und Grenzen |
| --- | --- |
| `proc.smaps_rollup.pss` | Linux und WSL. Proportionaler residenter Speicher des Prozesses und seiner zuordenbaren Kinder. Gemeinsam belegte Seiten werden anteilig verrechnet. Ein nicht lesbarer erforderlicher Prozess macht den Rollenwert unbekannt. Der Commander wird mit seinem eigenen Prozess gemessen. |
| `nvidia-smi.compute-apps` | NVIDIA unter nativem Linux. Prozess-VRAM je physischer Karte, mit nahen Prozessabfragen derselben Stichprobe zugeordnet. Eine fehlende Prozesszeile ist unbekannt. Unter WSL wird die Einzelzuordnung bei unbestätigter Host-/Gast-PID-Abbildung als `wsl_host_pid_mapping_unverified` ausgewiesen. |
| `proc.meminfo.total_minus_available` und `nvidia-smi.memory.used` | Gesamt-RAM des Linux-Systems bzw. WSL-Gasts und separat vom Treiber gemeldeter Gesamtverbrauch jeder zugänglichen GPU. Andere Anwendungen können darin enthalten sein. |
| `ps.rss_sum` | macOS. Residenter Speicher der zugeordneten Prozesse. Gemeinsame Seiten können in mehreren RSS-Werten enthalten sein. |
| `hw.memsize_minus_vm_stat_free` | Physischer Mac-Speicher abzüglich freier Seiten. Darin sind u. a. wiederverwendbare Seiten enthalten. Die Linux-Definition verwendet dagegen `MemAvailable`. |
| `mlx.active_memory` und `torch.mps.current_allocated_memory` | Vom jeweiligen Mac-Worker gelieferte aktive MLX-Allokationen bzw. von PyTorch für MPS-Tensoren belegter Speicher. Die Zähler erfassen einen Teil der Prozessbelegung. Exakter LLM-Metal-Verbrauch und systemweiter Metal-Verbrauch bleiben ohne zuverlässige Quelle unbekannt. |

Auf Apple Silicon sind `unified_memory` und `ram_gpu_overlap` wahr. RAM und Metal bleiben in getrennt beschrifteten Spalten. Weder diese Werte noch Komponenten-Spitzen aus verschiedenen Zeitpunkten addieren. Die Gesamtmessung steht unter `system`.

## Sitzungen und Wärmetests

Der Commander sammelt ungefähr einmal je Sekunde sowie bei Lade- und Auftragswechseln. Rasch aufeinanderfolgende Signale können in einer Stichprobe zusammenfallen. Es gibt keine zusätzliche Inferenz. Nach Sitzungsende wartet der Commander auf aktive Aufträge und die letzte Stichprobe, bevor er die normale Belegung wiederherstellt. Liefert `POST /v1/benchmark/session/end` zunächst `restoring`, mit derselben ID den Sitzungsstatus bis `completed` und auf `restoration_error` prüfen. Die Abschlusswerte bleiben im Speicher für die letzten 32 abgeschlossenen Sitzungen abrufbar. Nach einem Neustart beginnt ein neuer Messkontext.

- Das Statistikobjekt enthält `commander_instance`, `session_id`, `model_id`, `mode`, `kind: observed_samples`, `started_at`, `ended_at`, `samples`, `failed_samples`, `excluded_samples`, `dropped_series` und `series`. Ausgeschlossene Stichproben können noch das vorherige LLM enthalten. Pro Sitzung sind bis zu 512 Messreihen vorgesehen.
- Jede Reihe enthält `component`, `configured_model`, `actual_model`, `process_instance`, `device` (`ram` oder Kartenkennung), `source`, `first_sample_at`, `last_sample_at`, `valid_samples` und `failed_samples`. `minimum_loaded_bytes` mit `minimum_at` berücksichtigt die Zustände `ready` und `working`. `maximum_observed_bytes` mit `maximum_at` berücksichtigt auch beobachtetes Laden. Ein entladener Dienst liefert kein künstliches Null-Minimum. In der Systemreihe gelten alle gültigen Stichproben des Messfensters.
- Für einen Wärmetest jede abgeschlossene Sitzung zeitnah abrufen und nach Commander-Instanz und Sitzungs-ID genau einmal übernehmen. Vergleichbare Quellen, Rollen, Modelle, Geräte und Betriebsarten gruppieren, die kleinsten gültigen Minima und größten gültigen Maxima mit ihrem jeweiligen Zeitpunkt übernehmen und gültige bzw. fehlende Stichproben über unterschiedliche Sitzungen summieren. Prozesswechsel bleiben als getrennte Teilreihen sichtbar. Unbekannte Werte bleiben unbekannt. Die spätere Nachkühlung separat über die Live-Abfrage darstellen.

## Prüfstand und Beilage

Die Python-Vertragstests prüfen die Trennung von Konfiguration und Bestätigung, Parken und Laden, Prozesswechsel, mehrere GPUs, fehlende Messungen, verteilte Rollen, Tokenschutz, unabhängige Abtastung, Sitzungswechsel und eingefrorene Abschlusswerte. Die Gegenprobe auf macOS erfasste reale Prozess- und Systemspeicherwerte. In isolierten Ubuntu-24.04- und 26.04-x86_64-Gästen liefen die Linux-Programmausgabe von KienzleBench, der Installer-Selbsttest und die Commander-Speichertests mit realen Linux-PSS-Abfragen. NVIDIA- und WSL-Prozesszuordnung wurden mit Testdaten geprüft. Ein vollständiger Lauf mit physischen NVIDIA-Karten oder geladenen Metal-Modellen steht aus.

Die ausgelieferte Mac-Beilage KienzleBench 1.3 hat mit dem Commander-Code aus dem Server-DMG 36 serielle und parallele Benchmarkfälle mit simulierten Workern durchlaufen. Der gespeicherte Bericht enthielt die bestätigte Whisper-Variante, Backend, Präzision und die eingespeisten Speicherspannen. Beim kontrollierten Ende des Wärmetests wurden die Wiederherstellung der Sitzungen und die erste Nachkühlminute in derselben Berichtsdatei geprüft.

Das Manifest unter `bundled/kienzlebench/build-manifest.json` enthält Dateinamen, Plattform, Architektur und SHA-256 jeder Beilage. Im Linux-Archiv liegt die ausführbare x86_64-Datei. Das Windows-Setup und die ZIP enthalten die x64-EXE. Beide Mac-DMGs enthalten dieselbe Universaldatei für Apple Silicon und Intel. Die Dateien in den fertigen Paketen stimmen mit den drei Originalen von KienzleBench 1.3 überein.
