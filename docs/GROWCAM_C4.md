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
4. Unter **Pflanzenmanagement → Kamera** bei Bedarf die automatischen
   Standbilder wieder aktivieren.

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

## Livestream

Die GrowCam liefert HEVC, das Browser nicht zuverlässig direkt anzeigen.
Growstar transkodiert den Stream deshalb nur während einer geöffneten
Live-Ansicht in MJPEG. Wählbar sind bis zu den bestätigten 2560 × 1440 Pixeln
und 15 Bildern pro Sekunde. Das beansprucht deutlich mehr CPU und Bandbreite;
bei Fernzugriff sind 960 oder 1280 Pixel oft flüssiger. Mit **Standbild** wird
die Live-Transkodierung für diesen Browser sofort beendet.

Die Live-Frames laufen nur durch den Arbeitsspeicher und werden nicht
gespeichert. Ein Klick auf das Livebild öffnet die Vollbildansicht. Dort lässt
sich bis 500 Prozent zoomen und das vergrößerte Bild per Maus oder Touch
verschieben.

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
