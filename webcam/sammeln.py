#!/usr/bin/env python3
"""
Eissporthalle Frankfurt: Webcam-Bilder sammeln.

Die Halle zeigt unter https://www.eissporthalle-ffm.de/de/location#webcams nur das jeweils aktuelle Bild
(alle 15 Minuten ein neues). Dieses Skript holt beide Bilder und legt sie unter dem Zeitpunkt der Aufnahme ab:

  <out>/grosse-halle/2026-12-29/2026-12-29T1445.jpg
  <out>/aussenring/2026-12-29/2026-12-29T1445.jpg

Aus dem Archiv soll später die Auslastung geschätzt werden. Ein Bild, das schon da ist, wird nicht noch einmal
geladen (bedingte Abfrage) und nie überschrieben. Das Skript kann also beliebig oft laufen, auch nachts, wenn
die Kameras stillstehen.

Nur Standardbibliothek, Python 3.9+.

Beispiele:
  python sammeln.py --out archiv                 # beide Kameras
  python sammeln.py --out archiv --min-frei 0    # ohne Prüfung des freien Speicherplatzes
"""
import argparse
import datetime as dt
import email.utils
import http.client
import os
import pathlib
import shutil
import sys
import time
import urllib.error
import urllib.request
import zoneinfo

# Schlüssel wie die Flächen in schedule.json. Für Kleine Halle und Außenfläche gibt es keine Kamera.
CAMS = {
    "grosse-halle": "https://www.eissporthalle-ffm.de/webcam/images1.jpg",
    "aussenring": "https://www.eissporthalle-ffm.de/webcam/images2.jpg",
}
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
UA = "Mozilla/5.0 (webcam-archiv)"
STAND = ".stand"          # je Kamera: Last-Modified des zuletzt gespeicherten Bildes
MIN_BYTES = 5_000         # kleiner ist kein Kamerabild, sondern eine Fehlerseite oder ein Rest
TRIES, PAUSE = 3, 10      # ein Bild, das die Kamera gerade hochlädt, kommt unvollständig an


class Unvollstaendig(Exception):
    pass


def is_jpeg(data):
    """Vollständiges JPEG? Prüft Anfang, Ende und eine Mindestgröße."""
    return len(data) >= MIN_BYTES and data[:2] == b"\xff\xd8" and data.rstrip(b"\x00")[-2:] == b"\xff\xd9"


def taken_at(last_modified, now=None):
    """Zeitpunkt der Aufnahme in Ortszeit, aus dem Last-Modified-Kopf. Fehlt er, gilt die aktuelle Zeit."""
    if last_modified:
        try:
            return email.utils.parsedate_to_datetime(last_modified).astimezone(TZ)
        except (TypeError, ValueError):
            pass
    return (now or dt.datetime.now(dt.timezone.utc)).astimezone(TZ)


def target(out, cam, when):
    """Ablageort eines Bildes: <out>/<kamera>/<tag>/<tag>T<hhmm>.jpg"""
    day = when.strftime("%Y-%m-%d")
    return pathlib.Path(out) / cam / day / f"{day}T{when.strftime('%H%M')}.jpg"


def fetch(url, since=None):
    """Liefert (daten, last_modified) oder None, wenn sich das Bild seit `since` nicht geändert hat."""
    headers = {"User-Agent": UA}
    if since:
        headers["If-Modified-Since"] = since
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            data = r.read()
            if not is_jpeg(data):
                raise Unvollstaendig(f"kein vollständiges JPEG ({len(data)} Bytes)")
            return data, r.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None
        raise


def collect(out, cam, url, sleep=time.sleep, get=fetch):
    """Holt das aktuelle Bild einer Kamera. Liefert eine Meldung für das Protokoll, wirft bei Fehlern OSError."""
    folder = pathlib.Path(out) / cam
    folder.mkdir(parents=True, exist_ok=True)
    stand = folder / STAND
    since = stand.read_text(encoding="ascii").strip() if stand.exists() else None

    for attempt in range(1, TRIES + 1):
        try:
            got = get(url, since)
            break
        except (Unvollstaendig, OSError, http.client.HTTPException) as e:
            if attempt == TRIES:
                raise OSError(f"{e} (nach {TRIES} Versuchen)") from e
            sleep(PAUSE)
    if got is None:
        return f"{cam}: unverändert seit {taken_at(since):%d.%m. %H:%M}"

    data, last_modified = got
    when = taken_at(last_modified)
    path = target(out, cam, when)
    if path.exists():
        note = f"{cam}: {path.name} ist schon da"
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Erst daneben schreiben, dann umbenennen: Im Archiv liegt nie ein halbes Bild.
        # Bewusst kein tempfile: Das legt Dateien mit 0600 an, die Gruppe soll aber lesen können (rsync).
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_bytes(data)
        os.utime(tmp, (when.timestamp(), when.timestamp()))
        os.replace(tmp, path)
        note = f"{cam}: gespeichert {path.name} ({len(data) // 1000} kB)"
    if last_modified:
        stand.write_text(last_modified + "\n", encoding="ascii")
    return note


def main():
    ap = argparse.ArgumentParser(description="Webcam-Bilder der Eissporthalle Frankfurt sammeln.")
    ap.add_argument("--out", required=True, help="Ordner für das Archiv")
    ap.add_argument("--min-frei", type=int, default=2000, metavar="MB",
                    help="nichts speichern, wenn weniger frei ist (Standard: 2000 MB, 0 = nicht prüfen)")
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(out).free // 1_000_000
    if free < args.min_frei:
        sys.exit(f"Nur noch {free} MB frei (Grenze: {args.min_frei} MB), es wird nichts gespeichert.")

    failed = False
    for cam, url in CAMS.items():
        try:
            print(collect(out, cam, url))
        except OSError as e:
            failed = True
            print(f"{cam}: Abruf fehlgeschlagen: {e}", file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
