# Growstar 3.18.0 – Geräte in Profilvorlagen

Basis: GitHub `spiefer87-del/growstar`, `main`, Commit `166d099c48d13707a73057742349b984a738ecb6` (einschließlich Abluft-Hysterese 3.17.55).

## Bedienung

1. In der Profilverwaltung Vegetation, Blüte oder Trocknung auswählen.
2. Optional „Aktuelle Werte aus [Station] übernehmen“ benutzen. Dies kopiert jetzt auch die gespeicherten Geräteeinstellungen inklusive vorhandener Nachtwerte in den Entwurf.
3. „Geräte · Tag und Nacht“ öffnen. Bei jedem gewünschten Gerät „Gerät mit diesem Profil übernehmen“ einschalten. Andere Geräte bleiben bei Aktivierung unverändert.
4. Tagwerte einstellen: Betriebsart und je nach Modus Leistung/Oszillation, ENV-Überwachung, Grundlüftung, Zeitfenster oder Intervallphasen.
5. Optional „Eigene Nachtwerte verwenden“ aktivieren. Dann lassen sich auch nachts Betriebsart und Gerätewerte separat einstellen. Nacht deaktiviert bedeutet AUS; kein eigenes Nachtprofil bedeutet Übernahme der Tageskonfiguration (inklusive deren Zeitlogik).
6. „Profil speichern“ speichert nur die Vorlage. „Profil aktivieren“ prüft beide Phasen gegen die ausgewählte Station und übernimmt die freigegebenen Werte.

Die Umschaltung nutzt die bestehenden Stationszeiten und deren Sommer-/Winterzeitpolitik. Profillicht im Modus Umgebung bleibt nachts wie bisher aus; der Sonnenverlauf nutzt den ENV-Tageswert. In VPD-AUTO gelten dessen vorhandene Regelvorgaben weiterhin; gespeicherte ENV-Gerätewerte sind keine VPD-Umgehung.

Gerätestufen setzen einen passenden Controller voraus. IPs, Relais, Sensorquellen, Controllerzuordnungen und Schutzgrenzen sind nicht Bestandteil der Gerätevorlage. Ein Profil kann deshalb bei einer Station mit anderer Hardware abgelehnt werden; die Meldung nennt das betreffende Gerät.

Die Vorlagen bleiben wie bisher controllerweit geteilt. Aktivieren wirkt nur auf die gewählte Station. Ein Wechsel zu alten Profilen ohne Geräteauswahl verändert die aktuelle Gerätekonfiguration nicht. Zum ausdrücklichen Ausschalten eines Geräts dieses Gerät ins Profil aufnehmen und die gewünschte Phase auf Deaktiviert stellen.

Direkte Änderungen auf einer Geräteseite ändern die aktuell wirksamen Stationswerte, nicht die gespeicherte Profilvorlage. Bei eigenem Nachtprofil wird nachts die Nachtkonfiguration bearbeitet; die Seite zeigt die Phase an. Wechselt Tag/Nacht während der Bearbeitung, zuerst neu laden.

## Installation: Laptop → GitHub main → Raspberry Pi Connect

ZIP auf dem Laptop entpacken. Die enthaltenen Ordner `core`, `routes`, `templates`, `static`, `tests`, `docs` mit gleicher Struktur im GitHub-Repository hochladen und nach main committen. `config.json`, `profiles.json` und `tent_configs/` sind nicht Teil des Patches und dürfen nicht durch generische Vorlagen ersetzt werden.

Vor dem Update die vorhandenen Laufzeit-Konfigurationsdateien auf dem Raspberry sichern. Danach:

```bash
cd /home/pi5/growstar && \
git pull --ff-only origin main && \
python3 tests/regression/check_profile_devices.py && \
python3 tests/regression/check_profile_draft_management.py && \
python3 tests/regression/check_fan_env_hysteresis.py && \
sudo systemctl restart growstar && \
sudo systemctl status growstar --no-pager -l
```

Nach Installation Profilseite neu laden (auch in der Android-App), damit das neue Editor-Skript geladen wird. Zuerst eine Vorlage bearbeiten und speichern, dann bewusst aktivieren. Auf dem Raspberry wurden hier noch keine Änderungen ausgeführt.

## Rückkehr

Für einen vollständigen Rückweg die Programmdateien aus dem vorherigen main-Stand und die gesicherten Stations-/Profilkonfigurationen wiederherstellen. Nur alte Programmdateien einzuspielen genügt nach Benutzung von Nachtvorlagen nicht: die neuen Nachtkonfigurationen stehen dann bereits in den Stationsdateien.

## Prüfung

Erfolgreich geprüft: Gerätevalidierung, Kopieren/Speichern/Aktivieren, Ablehnung ohne Teiländerung, Tages-/Nachtwerte im tatsächlichen Regelpfad, Night-Edit ohne Veränderung der Tagwerte, getrennte Stationen, Altprofile und ältere Browserclients, Controllerzustände, Abluft-Hysterese, Feuchte-Hysterese, VPD, Safety-Thread, Sommerzeitpolitik und Release-Loader.

Der Geräteeditor wurde in Chromium in 390 Pixel breiter Ansicht getestet: Tag-/Nacht-Dimmung, Nacht AUS, tägliche Zeitfenster und Ein-/Ausschließen eines Geräts. Echte Hardware-/Mobiltelefonprüfung ist nach Installation noch erforderlich.
