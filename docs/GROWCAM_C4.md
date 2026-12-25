# VIVOSUN GrowCam C4 lokal in Growstar

Growstar liest die GrowCam C4 (VSC-GCC4) direkt im lokalen Netzwerk. Dafür
wird weder die VIVOSUN-Cloud noch ein VIVOSUN-Kontokennwort benötigt.

## Lokalen Zugang einrichten

1. Unter **Verbindungen → Kamera-Verbindungen** die lokale IP der jeweiligen
   Kamera mit der aktuellen Router-Zuordnung abgleichen.
2. Port, Pfad, lokalen RTSP-Benutzernamen und gegebenenfalls das lokale
   Gerätekennwort eintragen. Das VIVOSUN-Kontokennwort gehört ausschließlich
   zur Hersteller-App. Für das bisher getestete C4-Modell waren TCP-Port
   `554` und der Pfad `/live/ch00_0` eingerichtet.
3. **Testen und bei Erfolg speichern** prüft ein einzelnes Bild, auch bei
   deaktivierter Kamera. Growstar verwirft das Testbild und übernimmt
   die eingegebenen Verbindungsdaten erst bei Erfolg. Ein leeres Kennwortfeld behält ein
   gespeichertes Kennwort. Zum Löschen den dafür vorgesehenen Haken setzen.
4. Unter **Medien → Kamera** die Kamera aktivieren. Für den Zeitraffer
   genügt anschließend der Aufnahmeplan unter **Medien → Zeitraffer**.

Lokale Kennwörter stehen im Klartext in der nur für das Dienstkonto
lesbaren und schreibbaren `instance/growcam.json` (Dateimodus 0600).
Die Datei enthält private Zugangsdaten und gehört weder in Git noch in
Support-Nachrichten. Growstar übergibt den kennworthaltigen Eingang über
die Standardeingabe an FFmpeg.

Growstar überschreibt bei jeder Aufnahme ausschließlich
`instance/growcam/latest.jpg`. Dadurch entsteht kein unbegrenztes Archiv.
Die lokale Konfiguration liegt mit eingeschränkten Dateirechten unter
`instance/growcam.json`.

## Verbindung nach einer abgelehnten Anmeldung wiederherstellen

Wenn RTSP eine Anmeldung ablehnt (401 oder 403), pausiert Growstar neue
Zugriffe auf diese Kamera. Eine in Version 3.18.19 begonnene Pause bleibt
erhalten. Der genaue Fehlercode ist bei älteren Pausen unbekannt.
Bei einem falschen Pfad (404) oder einem Netzwerkfehler meldet Growstar
den jeweiligen Fehler. Eine bestehende Pause bleibt dabei erhalten.

1. Unter **Verbindungen → Kamera-Verbindungen** die betroffene Kamera
   auswählen. Wenn noch keine Pause besteht, **Für Einrichtung pausieren**
   drücken. Das speichert keine Änderungen am Formular. Laufende Videos
   auslaufen lassen und offene Liveansichten schließen. Der Watchdog kann
   die ausbleibenden Bilder weiterhin melden.
2. Den lokalen Zugang mit VIVOSUN klären. Der RTSP-Fehler allein beweist
   keine Kontosperre. GrowCam PC berichtet von einer Sperre des lokalen
   DVRIP-Benutzers mit Ret=205. Growstar fragt diesen Dienst nicht ab.
3. Nur wenn eine Neueinrichtung erforderlich und der Verlust der bisherigen
   Kameraeinstellungen akzeptabel ist, dem [C4-Handbuch](https://vivosun.com/de-DE/support/guide/growcam-c4)
   folgen. Nach einem Werksreset die Kamera in der VIVOSUN-App neu koppeln,
   Livebild und Router-Zuordnung prüfen und die lokale Anmeldung klären.
4. IP, Port, Pfad und lokalen Benutzer kontrollieren. Bei einer geänderten
   IP, einem neuen Port oder Benutzer ein gespeichertes Kennwort erneut
   eingeben oder ausdrücklich entfernen. Keine Zugangsdaten ins Pfadfeld
   eintragen. Das Kontrollkästchen bestätigen und **Einmal testen und
   fortsetzen** wählen. Nur ein gültiges Bild beendet die Pause. Eine
   zuvor deaktivierte Kamera bleibt deaktiviert. Bei Fehlern vor einem
   weiteren Test zuerst die Ursache klären.

Growstar führt keinen Werksreset aus und entsperrt keine Geräte.
[Dokumentation zum Testgerät von GrowCam PC](https://nick2bad4u.github.io/growcam-pc/docs/growcam-c4-setup)
und [Hinweise zur Wiederherstellung](https://nick2bad4u.github.io/growcam-pc/docs/troubleshooting).

## Kameraverwaltung ab 3.18.24

Unter **Medien → Kamera** gilt jede Einstellung für die ausgewählte Kamera.

- **Kamera aktivieren** schaltet die Kamera für Livebild, Fotos, Videos und
  Zeitraffer frei. Ein bereits gestartetes Video läuft bis zum Ende.
- **Automatische Standbilder** ist bei neuen und bisherigen Kameras zunächst
  aus. Das bisherige Intervall bleibt gespeichert. Nur bei eingeschalteter
  Automatik prüft die Überwachung das Alter der regelmäßigen Standbilder.
  Die Überwachung des Zeitraffers und der Anmeldepause bleibt aktiv.
- **Live** startet auf Klick. Die Medienseite zeigt zuerst das letzte
  gespeicherte Bild und dessen Aufnahmezeit. Bei **Standbild**, beim
  Tabwechsel oder beim Verlassen der Seite endet die Wiedergabe. Die
  Stationsansicht hat einen eigenen LIVE-Knopf. Nach einer Pause dort
  **Live starten** wählen. Das Bild lässt sich im Vollbild vergrößern.

Wenn beide Aufnahmepläne aus sind, startet Growstar im Leerlauf keine
Kameraverbindung. Bei einer fälligen Zeitrafferaufnahme aktualisiert
Growstar auch das letzte Bild. Gleichzeitig fällige Standbilder und
Zeitrafferbilder benötigen nur eine Aufnahme.

## Gemeinsamer Kamerazugriff

Der einzelne Growstar-Worker koordiniert je Kamera-ID einen FFmpeg-Eingang.
Alle Zuschauer erhalten daraus MJPEG. Ohne Zuschauer endet der Livezugriff
nach etwa einer Sekunde. Nach Verbindungsende wartet Growstar vor einem
neuen Zugriff mindestens zwei Sekunden. Starts verschiedener Kameras erfolgen
leicht versetzt. Andere Anwendungen und separat angelegte Kamera-IDs haben
eigene Verbindungen. Dieselbe Verbindung daher nur einmal einrichten.

Während einer Liveübertragung oder Videoaufnahme übernimmt Growstar für Fotos
und Zeitraffer ein höchstens zwei Sekunden altes Bild in Live-Auflösung.
Ohne laufenden Stream öffnet Growstar für ein fälliges Bild kurz die Kamera
in Originalauflösung. Für gleichmäßige Bildgrößen beim Zeitraffer die
Live-Auflösung passend zur Kamera wählen. Eine niedrigere Live-Bildrate
entlastet den Raspberry Pi. Ausschließlich das angeforderte Bild wird gespeichert.

Ein manuelles Video nutzt denselben exklusiven Zugang und kopiert den
Originalstream in die MP4-Datei. Zusätzlich erzeugt FFmpeg eine MJPEG-Vorschau.
Der Wechsel zur Aufnahme und zurück kann das Livebild kurz unterbrechen.
Vor einem Verbindungstest Livebild und Aufnahmen beenden. Der Test prüft
die eingegebenen Einstellungen mit einem eigenen, frischen Bild.

**Kameraverbindungen** zeigt den aktiven Eingang, Zuschauer, Starts,
Fehler und für Aufnahmen übernommene Bilder seit dem Dienststart.
Ein Versuch entspricht dem Start eines Kameraeingangs in Growstar.
Die Kamera kann dabei mehrere RTSP-Nachrichten verarbeiten. Die Zahlen
erfassen keine Zugriffe der VIVOSUN-App.

Ist die aktivierte Kamera einer Station zugewiesen, zeigt deren Grow-Control-
Dashboard neben dem Tag-/Nacht-Symbol automatisch einen `LIVE`-Kameraknopf.
Dieser öffnet ohne Umweg über die Konfiguration einen bildschirmfüllenden Viewer
mit Zoom, Verschieben, Einpassen und optionalem Browser-Vollbild. Der Knopf ist
nur an der tatsächlich zugewiesenen Station sichtbar.

## Durchgang und Zeitraffer

1. Der Kamera einen Pflanzendurchgang zuordnen.
2. **Aufnahmen für Zeitraffer archivieren** aktivieren.
3. Aufnahmeintervall, Aufbewahrungszeit und Video-Bildrate wählen.
4. Nach mindestens zwei Aufnahmen die archivierten Bilder kontrollieren und
   ungeeignete Einzelbilder bei Bedarf entfernen.
5. Direkt vor **Video jetzt erstellen** die Video-Bildrate, Ausgabeauflösung
   und Kompressionsstufe festlegen.

Archivbilder und Videos liegen getrennt je Durchgang unter
`instance/growcam/timelapse/batch_<ID>/`. Alte Einzelbilder werden nach der
gewählten Aufbewahrungszeit automatisch entfernt. Bereits erzeugte MP4-Videos
werden je nach Kameraeinstellung auf 5, 10, 25, 50 oder 100 Dateien je
Durchgang begrenzt oder unbegrenzt behalten. Standard sind 25 Videos. Über den
Medien-Explorer lassen sie sich ansehen, herunterladen und einzeln löschen.
Die MP4-Erstellung läuft im Hintergrund, damit der Growstar-Webserver währenddessen
erreichbar bleibt.

## Abgelehnte Anmeldung

Weist die Kamera die RTSP-Anmeldung mit 401 oder 403 zurück, pausiert
Growstar neue Aufnahmen und Live-Verbindungen dieser Kamera. Die Pause gilt
auch nach einem Dienstneustart und endet nach einem erfolgreichen Einzeltest.
Ein Bild in der Hersteller-App zeigt, dass dieser Zugangsweg funktioniert.
Für die lokale Freigabe und die Zugangsdaten der installierten Firmware
kann der VIVOSUN-Support Auskunft geben.

Unter **Grow Control → Watchdog** wird für jede aktive Kamera die letzte
Aufnahme und ein ausgefallener Zeitraffer angezeigt. Die Telegram-Regel
**Kamera und Zeitraffer** sendet einen Alarm und nach neuen Bildern eine
Entwarnung, wenn Telegram im Benachrichtigungs-Setup verbunden und aktiviert ist.

## Bildarchiv und Export ab 3.18.25

**Medien → Kamera** zeigt die Zahl der archivierten Bilder und den nächsten
geplanten Termin. Über **Aufnahmeplan** oder **Bilder** öffnet sich die
entsprechende Ansicht derselben Kamera. Die Einstellung zur automatischen
Vorschau bleibt unabhängig vom Zeitraffer.

**Aufnahmeplan** bestimmt weiterhin den Durchgang für neue Bilder. Eine
Startuhrzeit legt den Takt fest. Bei 08:15 und stündlichem Intervall liegt
die nächste Aufnahme nach 13:30 um 14:15 Uhr. Ein bereits vorhandener Plan
mit festem Startzeitpunkt behält Vorrang. Die Auswahl unter **Durchgang im
Archiv** gilt ausschließlich für die Ansicht, den Export und die Bildauswahl.

### Zeitraum auswählen

Unter **Video erstellen** gelten Start- und Endtag einschließlich. Für
**Letzte 7 Tage** zählen heute und die sechs vorherigen Kalendertage. Eine
leere Grenze lässt die jeweilige Seite offen. Ohne beide Grenzen werden alle
Bilder des gewählten Durchgangs dieser Kamera berücksichtigt. Maßgeblich
ist die lokale Zeit des Raspberry Pi anhand des Änderungszeitpunkts der
Bilddateien. Beim Kopieren alter Archive die Zeitstempel erhalten.

Growstar zeigt die Anzahl und die ungefähre Videolänge an. **Bilder prüfen**
öffnet die Auswahl im Archiv. **Zeitraum für Video übernehmen** übernimmt
den angewendeten Datumsfilter, unabhängig von den Löschmarkierungen.
Für den Export sind mindestens zwei Bilder erforderlich. Beim Start stellt
Growstar die chronologische Liste der Aufnahmen zusammen. Neue Aufnahmen
bleiben für den nächsten Export verfügbar. Die Aufbewahrungsregeln für
Videos gelten pro Durchgang weiter.

### Markierte Bilder löschen

Unter **Bilder verwalten** nach Datum filtern. Das Vorschaubild öffnet das
Original. Über das Kästchen oder die Zeitangabe wird ein Bild markiert.
**Ganze Seite** erfasst maximal 24 angezeigte Bilder. Die Auswahl gilt nur
auf der aktuellen Seite. Nach **Auswahl löschen** Kamera und Anzahl prüfen.
Eine Bestätigung entfernt die ausgewählten Bilder samt Vorschaudateien
endgültig. Fertige Videos bleiben bestehen. Während eines Exports dieser
Kamera ist das Löschen blockiert. Neue Bilder können weiter hinzukommen.
