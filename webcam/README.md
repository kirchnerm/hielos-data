# Webcam-Bilder sammeln

Die Eissporthalle Frankfurt zeigt zwei Webcams (https://www.eissporthalle-ffm.de/de/location#webcams),
aber immer nur das aktuelle Bild. `sammeln.py` hebt die Bilder auf, damit sich daraus später die Auslastung
schätzen lässt. Es läuft auf dem Hetzner-Server, der auch camaleon und die Besucherzählung bedient.

- **Kameras:** Große Halle (`images1.jpg`, 1280×960) und Außenring (`images2.jpg`, 1280×480).
  Für Kleine Halle und Außenfläche gibt es keine.
- **Takt:** Die Kameras laden zur vollen Viertelstunde hoch. Der Zeitgeber fragt um :03, :18, :33 und :48, rund um
  die Uhr. Steht die Kamera (nachts), antwortet die Halle mit „unverändert“ und es wird nichts gespeichert.
- **Ablage:** `/var/lib/eisgude-webcam/<kamera>/<tag>/<tag>T<hhmm>.jpg`, Ortszeit der Aufnahme.
  Vorhandene Bilder werden nie überschrieben.
- **Platz:** etwa 240 kB je Viertelstunde, also rund 13 MB am Tag und 1 GB bis Saisonende. Aufgeräumt wird nicht
  von selbst. Sind weniger als 2 GB frei, speichert das Skript nichts mehr und der Lauf schlägt fehl
  (`--min-frei`), damit camaleon nie der Platz ausgeht.
- **Nicht öffentlich:** Caddy liefert den Ordner nicht aus, lesen dürfen nur der Dienst und die Gruppe
  `eisgude-webcam`. Die Bilder gehören der Halle und zeigen Menschen. Sie gehören deshalb auch nicht in dieses
  (öffentliche) Repo: `webcam/archiv/` steht in `.gitignore`.

## Dateien

- `sammeln.py`: holt beide Bilder. Nur Standardbibliothek, läuft auch auf dem Mac (`python3 webcam/sammeln.py --out webcam/archiv`).
- `eisgude-webcam.service`, `eisgude-webcam.timer`: systemd-Dienst (eigener Benutzer `eisgude-webcam`) und Zeitgeber.
- `setup.sh`: richtet alles ein. Lässt sich gefahrlos erneut ausführen, z. B. nach einer Änderung am Skript.

## Einrichten

    webcam/setup.sh <benutzer>@<server>

Das Skript arbeitet auf dem Server mit sudo (fragt nach dem Passwort, falls eines nötig ist), legt Benutzer, Ordner und Zeitgeber an, nimmt `<benutzer>` in die Gruppe
`eisgude-webcam` auf (zum Abholen ohne sudo) und startet gleich einen ersten Lauf.

## Nachsehen und abholen

    ssh <benutzer>@<server> systemctl list-timers eisgude-webcam.timer     # letzter und nächster Lauf
    ssh <benutzer>@<server> 'ls /var/lib/eisgude-webcam/*/$(date +%F)'     # Bilder von heute
    ssh -t <benutzer>@<server> sudo journalctl -u eisgude-webcam -n 20 -o cat   # was die letzten Läufe getan haben
    rsync -a --info=stats1 <benutzer>@<server>:/var/lib/eisgude-webcam/ webcam/archiv/

Das Protokoll braucht sudo, die anderen Befehle nicht.

## Abschalten

    ssh -t <benutzer>@<server> sudo systemctl disable --now eisgude-webcam.timer

Die Bilder bleiben liegen. Ganz entfernen: zusätzlich `/var/lib/eisgude-webcam`, `/usr/local/lib/eisgude-webcam`,
die beiden Dateien in `/etc/systemd/system/` und den Benutzer `eisgude-webcam` löschen.
