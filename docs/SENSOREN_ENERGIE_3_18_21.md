# Growstar 3.18.21

Der Patch basiert auf GitHub main (06d4a33b, Version 3.18.20). Die Dateien
mit ihrer Ordnerstruktur in den Projektstamm übernehmen. Die Pico-Firmware
bleibt unverändert.

## Sensoren

Im Grow Station Setup gilt jede Kombination aus Quelle und Messgröße
stationsübergreifend für genau eine explizite Zuordnung. Temperatur und
Feuchte desselben Geräts dürfen getrennt verwendet werden. Getrennte
Fühler mit eigenen Quell-IDs sind voneinander unabhängig. Primär- und
Fallbackplätze zählen beide.

Bereits gespeicherte Konflikte bleiben bis zur Entscheidung sichtbar.
Wenn Pico Sensor 2 in Zelt 2 die Wassertemperatur liefern soll, dort auf
**Hier behalten** tippen und die Änderung mit **OK** bestätigen. Der
Temperatur-Fallback desselben Fühlers entfällt. Abbrechen lässt die
Konfiguration unverändert.

Beim Verschieben eines Primärsensors übernimmt am alten Platz ein dort
hinterlegter Fallback die Primärrolle. Ohne Ersatz wird der Platz frei.
Bei Raumtemperatur und Luftfeuchte kann das die Regelung unterbrechen.
Vor dem Bestätigen den Hinweis lesen und anschließend die Sensorwerte
und den LIVE-Preflight der betroffenen Stationen prüfen.

## Energie

**Verbrauch im Zeitraum** zeigt die Gesamtanlage oder eine einzelne
Station. Die Woche beginnt montags. Monate, Quartale und Jahre folgen dem
Kalender. Die Pfeile wechseln zum vorigen oder nächsten Zeitraum. Ein
Tipp auf die Datumszeile springt zum aktuellen Zeitraum. Bei **Frei** sind
beide ausgewählten Energietage eingeschlossen. Der Tag beginnt zur
eingestellten Reset-Uhrzeit. Bei 05:30 zählt beispielsweise 04:00 noch
zum Vortag.

Die Kosten beruhen auf dem aktuell eingestellten Strompreis. Der
Durchschnitt berücksichtigt nur Tage mit Daten, inklusive des laufenden
Tages. Zeiträume über 62 Tage erhalten eine monatliche Aufschlüsselung.
Ein Strich bedeutet fehlende Daten, ein Stern eine Schätzung oder Lücke.

Die vorhandene SQLite-Datenbank erhält beim ersten Aufruf automatisch
zwei zusätzliche Tabellen. energy_days speichert Tageswerte dauerhaft.
energy_meter_cursor merkt sich den letzten physischen Zählerstand je
Messpunkt. Die regulären Geräteabfragen genügen. Ein manueller Reset in
Growstar verändert die Anzeige der zurückgesetzten Zähler, das Archiv
bleibt erhalten. Bei einem Zählerrücksprung oder Gerätewechsel wird die
Zeitspanne als lückenhaft markiert. Kurze Messintervalle über eine
Tagesgrenze werden zeitanteilig aufgeteilt.

Growstar übernimmt die noch vorhandene Kurzzeithistorie einmalig. Für
jeden Energietag wird der höchste gespeicherte laufende Tagesstand nach
der aktuellen Tagesgrenze verwendet. Das sind Näherungswerte, insbesondere
bei früheren manuellen Tagesresets, Ausfällen oder geänderter Resetzeit.
Bereits gelöschte Daten lassen sich nicht rekonstruieren.

Der letzte Reset der Gesamtanlage stammt aus der Konfiguration oder
einem protokollierten Gesamt-Reset in der Ereignishistorie. Einzelne
Stationen und Geräte haben eigene Teilresets. Fehlt ein Nachweis, zeigt
Growstar „Kein Zeitpunkt gespeichert“. Für die Übernahme ist kein Reset
erforderlich.
