# Record bedienen

[Übersicht](../README.md) · [Connect einrichten](connect.md#arztzimmer-mit-record-und-befundwand) · [Record-Knopf in T2med](t2med.md#record)

## Probediktat ohne T2med

Mit einem Mikrofon und einem erreichbaren Commander können Sie Aufnahme und Dokumentation ausprobieren. Verwenden Sie für die Probe frei erfundene Angaben.

1. Öffnen Sie **KienzleDoku record** über das Anwendungsmenü oder auf dem Mac unter **Programme** (in 1.9.2 heißt die App **KienzleDoku**). Ohne Patientenaufruf öffnet sich die Einstellungsseite.
2. Geben Sie die **Commander-Adresse** und bei Bedarf den Commander-Zugang ein. Wählen Sie **Speichern** und dann **KI-Dienste prüfen**. Für diesen Test kann die T2med-Adresse auf dem Vorgabewert bleiben.
3. Über **Mikrofone anzeigen** wählen Sie das Eingabegerät aus. Mit **Mikrofon 3 Sekunden testen** prüfen Sie das Signal. Speichern Sie die Auswahl, bevor Sie **Testpatient öffnen** wählen.
4. Achten Sie im neuen Fenster auf den Hinweis **Testpatient**. Wählen Sie **Aufnahme starten**, sprechen Sie einige Sätze und wählen Sie **Aufnahme stoppen**. Warten Sie auf Transkript und Entwurf.

In der Testsitzung ist die Übernahme nach T2med gesperrt. Sie können den Text bearbeiten, neu zusammenfassen und das Fenster anschließend schließen. Ein erfolgreiches Probediktat bestätigt noch keine Verbindung zu T2med.

## Aufnahme mit einer T2med-Akte

1. Öffnen Sie die richtige Akte in T2med und drücken Sie den [Record-Knopf](t2med.md#record), sobald Sie zur Aufnahme bereit sind. **Beim Aufruf aus T2med beginnt die Aufnahme automatisch.**
2. Prüfen Sie den angezeigten Namen und das Geburtsdatum. Bei einer Abweichung die Aufnahme stoppen und die Zuordnung klären. Übernehmen Sie in diesem Fall keinen Text.
3. Wählen Sie **Aufnahme stoppen**. Record schließt die Spracherkennung ab, ordnet bei aktivierter Sprechertrennung die Stimmen zu und erstellt einen Entwurf.
4. Vergleichen Sie **Diarisiertes Gespräch** und **LLM-Dokumentation** mit dem Gespräch. Prüfen Sie besonders Verneinungen, Zahlen, Zuordnungen zu Sprechern und nicht erwähnte Angaben. Korrigieren Sie die Dokumentationsfelder direkt.
5. Prüfen Sie unter **T2med-Ausgabe konfigurieren** die Ausgabeform. Bei **Strukturierte Einträge** gehen die Inhalte in die eingerichteten Felder. Bei **Ein gemeinsamer Freitext-Eintrag** wählen Sie das gewünschte Kürzel für den Einzelblock.
6. Bestätigen Sie nach der abschließenden ärztlichen Prüfung das Häkchen unter dem Entwurf. Erst dann wird **In T2med übernehmen** aktiv. Mit diesem Knopf veranlassen Sie die Übertragung.

### Dosierungsvorschläge prüfen

Record markiert mögliche Erkennungsfehler bei Dosierungen im deutschen Gespräch. Die Vorschläge werden lokal erstellt. Vergleichen Sie die Stelle mit dem Gesagten. Sie können den Vorschlag anklicken oder mit dem Stift eine eigene Formulierung eintragen. Wenn das Transkript stimmt, lassen Sie den Wortlaut stehen.

Bestätigte Änderungen sind grün markiert und lassen sich rückgängig machen. Prüfen Sie Dosis, Einheit und Häufigkeit auch im fertigen Entwurf vor der Übernahme in T2med.

### Etwas ergänzen oder neu formulieren lassen

| Situation | Vorgehen |
| --- | --- |
| Ein einzelnes Wort im Entwurf ist falsch. | Korrigieren Sie es direkt unter **LLM-Dokumentation** und prüfen Sie die übrigen Felder. |
| Im Gespräch fehlt ein Satz oder die Sprecher sind vertauscht. | Korrigieren Sie den Text unter **Diarisiertes Gespräch** und wählen Sie **Neu zusammenfassen**. Änderungen am Gespräch erscheinen erst durch die neue Zusammenfassung im Entwurf. |
| Sie möchten eine andere Modellfassung vergleichen. | Wählen Sie unter **Verarbeitung** ein anderes verfügbares Modell und dann **Neu zusammenfassen**. Bei einer einzigen Option gibt es keine Auswahlliste. |
| Sie möchten noch etwas aufnehmen. | Wählen Sie **Aufnahme fortsetzen** und stoppen Sie nach dem Nachtrag erneut. |

Eine neue Zusammenfassung erzeugt einen neuen Entwurf. Frühere manuelle Korrekturen können dadurch verloren gehen. Nach **Aufnahme fortsetzen** oder **Neu zusammenfassen** ist das Prüfhäkchen wieder leer. Prüfen Sie die neue Fassung vor der Bestätigung vollständig.

### Übernahme unklar oder Fenster noch offen

Bei **Schreibausgang unklar** zuerst in der zugehörigen T2med-Akte nachsehen. Ist der Eintrag vorhanden, beenden Sie den Vorgang ohne erneute Übernahme. Nur wenn sicher kein Eintrag angelegt wurde, bestätigen Sie dies in Record und prüfen den Entwurf vor einer Wiederholung erneut. Bei Zweifeln die Übertragung gesperrt lassen.

**Fenster schließen und verwerfen** löscht die offene Arbeit in Record. Es gibt keine lokale Wiederherstellung des Entwurfs nach dem Schließen oder einem Absturz. Ein zweiter Patientenaufruf ersetzt die laufende Sitzung nicht. Schließen Sie die bisherige Arbeit ab und rufen Sie den nächsten Patienten erneut aus T2med auf.

## Mikrofon und Pegel

Öffnen Sie während einer Aufnahme **Aufnahme-Einstellungen**. Der Balken zeigt das ungefilterte Mikrofonsignal. Auch wenn der Balken ausschlägt, kann ein Ton unterhalb der eingestellten Schwelle liegen.

![Eingangspegel und Griff zum Verschieben der Stilleschwelle während einer Aufnahme](images/pegel.png)

1. Bleiben Sie kurz still und beobachten Sie die Höhe der Raumgeräusche.
2. Sprechen Sie so leise wie im Gespräch mit einem Patienten. Verschieben Sie den Griff zwischen den Hintergrundpegel und den Pegel leiser Sprache.
3. Testen Sie ein paar Sätze. Fehlen leise Wörter, schieben Sie die Schwelle zu negativeren Werten. Erscheint in Pausen erfundener Text, erhöhen Sie die Schwelle vorsichtig.

**−60 dBFS ist empfindlicher als −40 dBFS.** Bei der Ersteinrichtung sind −50 dBFS und **Sprache erkennen (VAD)** voreingestellt. VAD prüft zusätzlich, ob Sprache vorliegt. Die Stilleschwelle wirkt auch bei ausgeschaltetem VAD. Änderungen werden für diesen Client gespeichert und gelten ab dem nächsten Audioblock. Die Mikrofonlautstärke bleibt gleich.

## Mehrsprachige Gespräche

Für diese Funktion brauchen Sie Record und einen Commander mit mehrsprachiger Vorlage, wie in den aktuellen Paketen für alle drei Plattformen.

In der Titelleiste schaltet **Mehrsprachig** (Globus) die Spracherkennung
für das aktuelle Fenster um. Die Änderung wirkt ab dem nächsten verarbeiteten
Audioblock. **Einstellungen** legt den Startwert für neue Fenster fest.
Bei der Erstinstallation ist er aus. Bei einem älteren Commander ohne
mehrsprachigen Prompt bleibt Record im deutschen Modus und blendet den Schalter aus.

Unter **Aufnahme-Einstellungen** lässt sich während der Aufnahme die **VAD-Pause**
zwischen 0,2 und 3 Sekunden einstellen. Record merkt sich beide Werte getrennt.
Bei Deutsch sind 2 Sekunden voreingestellt, bei Mehrsprachig 0,5 Sekunden.
Kürzere Pausen helfen, wenn Frage und Antwort in verschiedenen Sprachen erfolgen.

Whisper schreibt erkannte Abschnitte in der Originalsprache mit. Für kurze
Antworten unter zwei Sekunden prüft Record neben Deutsch auch Englisch,
Französisch, Italienisch, Spanisch, Polnisch, Rumänisch, Russisch, Ukrainisch,
Türkisch und Arabisch. Für längere Abschnitte kommen weitere Whisper-Sprachen
hinzu. Bei Unsicherheit bevorzugt Record Deutsch.

Sobald das Gespräch einen mehrsprachig transkribierten Abschnitt enthält,
verwendet Commander für den Gesamttext und erneute Zusammenfassungen den
mehrsprachigen Prompt. Die Voreinstellung verlangt eine deutsche Dokumentation.
Das Ausschalten des Globus stellt neue Audioabschnitte wieder auf Deutsch.

- Mehrsprachige Entwürfe nur von jemandem prüfen lassen, der die Sprache des
  Patienten versteht. Nur so lässt sich die Übersetzung mit dem Wortlaut im
  Transkript vergleichen.
- Übersetzte Angaben besonders genau prüfen, vor allem Dosierungen, Verneinungen
  und Zeitangaben. Das Transkript zeigt den Wortlaut in der Originalsprache.
- Dosierungen mit Einheit aussprechen lassen oder auf Deutsch mit Einheit wiederholen.
  Aus „vierhundert zweimal täglich“ macht Whisper leicht „402-mal täglich“. Auf Deutsch
  trennt die Spracherkennung das wieder, in anderen Sprachen nicht. Mit „vierhundert
  Milligramm zweimal täglich“ passierte das im Test nicht.
- Arabisch erkennt Whisper deutlich schlechter als die übrigen Sprachen. Auf einen
  solchen Entwurf nicht verlassen.
- Nach einer Frage etwa eine halbe Sekunde Pause lassen und **Sprache erkennen (VAD)**
  eingeschaltet lassen. Sonst landen Frage und Antwort in einem Abschnitt, der nur
  einer Sprache zugeordnet wird.
- Einzelne Wörter wie „Ja“ oder „Nein“ lassen sich keiner Sprache sicher zuordnen und
  können falsch im Transkript stehen. Wichtige Antworten auf Deutsch wiederholen.
- Erkennt ein älterer Spracherkennungsdienst die Umschaltung trotz aktuellem
  Commander nicht, zeigt Record eine Warnung. Vor einer erneuten Zusammenfassung
  das erhaltene Transkript prüfen.

## Längere Gespräche

Ein Aufnahmeabschnitt endet spätestens nach zwei Stunden. Warten Sie das Ende der Verarbeitung ab und wählen Sie bei Bedarf **Aufnahme fortsetzen**. Eine Markierung trennt die Abschnitte im Gespräch. Die Sprecherkennungen können sich zwischen den Abschnitten ändern. Die Markierung wird nicht als Befund übernommen.

Der Speicherbedarf hängt von Länge, Hardware und Modellen ab. Lange Aufnahmen wurden nicht auf jeder Plattform über die volle Dauer erprobt. Falls die Sprecherzuordnung fehlschlägt, bleibt erkannter Text im offenen Fenster bearbeitbar.

[Fehlerhilfe zu Record und Commander](technik.md#wenn-etwas-nicht-funktioniert) · [Fehlerhilfe zu Connect](connect.md#fehlerhilfe) · [Video zur Erstvorstellung](https://www.youtube.com/watch?v=6l1U047NSwg)
