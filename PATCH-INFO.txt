# Growstar 3.18.22

Basis: GitHub main e53ca3176bbda52080d67c7f6ad7bde049a64a43 (3.18.21).
Dieses Update betrifft ausschließlich Growstar, nicht FactoryOS.

## Energie

Alle vier Kacheln sind anklickbar. Sie öffnen die zugehörige Detailgruppe
und springen zur Detailkarte:
- Aktuelle Leistung: Aktuelle Geräteleistung
- Heute: Tagesverbrauch seit Reset
- Gesamtverbrauch: Gesamtverbrauch je Gerät
- Letzter Gesamt-Reset: Zeitpunkt, Erläuterung und Link zu Einstellungen

Die ersten drei Kacheln beziehen sich auf die Gesamtanlage. Ein eventuell
gesetzter Gerätefilter wird daher beim Klick auf diese Kacheln zurückgesetzt.
Die historische Zeitraum-Auswahl bleibt unangetastet. Die Live-Aktualisierung
läuft weiter. Beim Scrollen wird die Einstellung für reduzierte Bewegungen
berücksichtigt. Keine Reset- oder Messdaten werden verändert.

## Kamera

Die ausgewählte Station wird bereits bei der serverseitigen Darstellung
berücksichtigt. Beim Wechsel der Station werden die Verbindungen neu geladen;
das geöffnete Verbindungsmodul bleibt über den URL-Anker erhalten.
Kameras anderer Stationen werden nicht als Formulare gerendert.
Ohne Kamera wird das Formular zum Hinzufügen angezeigt; die Station ist
fest vorgegeben. Speichern, Test und Pause bleiben bei der Kamera/Station.
Wurde eine Kamera in der Zwischenzeit einer anderen Station zugeordnet,
wird eine Aktion aus dem alten Formular abgewiesen.

Das zentrale Kamera-Menü zeigt weiterhin alle Kameras und ermöglicht die
Stationszuordnung. Die Links zur Verbindungsbearbeitung und Wiederherstellung
öffnen die jeweils passende Station. Die vorhandenen Rollenrechte gelten
weiterhin. Keine Kamera, kein Kennwort und keine Bildaufnahme werden
durch das Update gelöscht oder neu eingerichtet. Keine Änderungen an
RTSP-Zugriff, Pico-Firmware, Energie-Erfassung oder Datenbank.

## Übernahme

ZIP unter Beibehaltung seiner Ordnerstruktur in den Growstar-Projektstamm
auf GitHub main übernehmen. Anschließend auf dem Raspberry Pi über LAN
oder Raspberry Pi Connect:

    cd ~/growstar &&
    git switch main &&
    git pull --ff-only origin main &&
    test -f core/releases/r_3_18_22_energy_camera.py &&
    sudo systemctl restart growstar.service &&
    systemctl is-active growstar.service

Der Neustart unterbricht Growstar kurz. Bitte Zeitpunkt passend zur
laufenden Regelung wählen. Browser danach einmal neu laden.

## Prüfung

Lokal: Python-Kompilierung, Jinja-Parser, isolierter Flask-Regressionstest
für Stationen/POST-Kontext, Chromium mit simulierten API-Antworten bei
390 und 1280 Pixel Breite. Die vollständige Growstar-Installation und
physische Kameras wurden nicht ausgeführt bzw. getestet.

Auf dem Pi optional mit der Python-Umgebung von Growstar:
    python3 tests/regression/check_energy_camera_navigation.py
    python3 tests/regression/check_hardware_module_navigation.py
    python3 tests/regression/check_growcam_auth.py
    python3 tests/regression/check_growcam_multi_camera.py
    python3 tests/regression/check_energy_periods.py
