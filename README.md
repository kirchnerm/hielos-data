# hielos-data

Liest die Wochenpläne (SVG) der Eissporthalle Frankfurt
(https://www.eissporthalle-ffm.de/de/eislaufen) aus und veröffentlicht die Zeiten für den
öffentlichen Eislauf als JSON über GitHub Pages. Datenquelle für die iOS-App
[hielos](https://github.com/kirchnerm/hielos). Inoffiziell, ohne Gewähr.

- **Live:** `https://kirchnerm.github.io/hielos-data/schedule.json` (alle 6 Stunden neu)
- **Web-App:** `https://kirchnerm.github.io/hielos-data/` – die Action holt `web/` aus
  [hielos](https://github.com/kirchnerm/hielos) und baut sie bei jedem Lauf mit dem frischen Plan.
  Nach Änderungen an der Web-App: Action von Hand starten (`gh workflow run update.yml -R kirchnerm/hielos-data`).
  Schlägt der Bau fehl, geht nur der Plan online (mit `index.html` aus diesem Repo).
- **Warnung:** Schlägt ein Lauf fehl oder reicht der Plan nicht bis übermorgen (`tools/coverage.py`),
  öffnet die Action ein Issue mit dem Label `plan-fehlt` (zugewiesen an den Repo-Besitzer → Mail/GitHub-App).
  Der nächste erfolgreiche Lauf schließt es.
- **Historie:** `schedule.json` im Repo (wird nur bei inhaltlichen Änderungen committet)

## Lokal

```sh
python3 eisflaechen.py                        # heute
python3 eisflaechen.py --date 2026-12-04 --time 19:00
python3 eisflaechen.py --json -               # JSON auf stdout
python3 -m unittest discover -s tests         # Tests
```

Nur Python-Standardbibliothek (3.9+).

## JSON-Schema (version 1)

```json
{
  "version": 1,
  "generated": "2026-12-03T17:12:28+01:00",
  "source": "https://www.eissporthalle-ffm.de/de/eislaufen",
  "timezone": "Europe/Berlin",
  "areas": [{"id": "grosse-halle", "name": "Große Halle"}, …],
  "weeks": [{"start": "2026-11-30", "end": "2026-12-06", "url": "…"}, …],
  "days": {
    "2026-12-04": {
      "grosse-halle": [["09:00", "09:45"], ["11:00", "17:00"]],
      "kleine-halle": [["09:00", "15:45"], ["18:15", "22:30"]],
      "aussenring": [["09:00", "22:30"]],
      "aussenflaeche": [["09:00", "12:45"], ["17:00", "22:30"]]
    }
  }
}
```

- Zeiten sind Ortszeit (`timezone`), auf 5 Minuten gerundet, Intervalle halboffen `[von, bis)`.
- Jeder Tag enthält alle Flächen; `[]` = nicht für Publikum offen.
- Schlägt das Auslesen fehl, wird nichts veröffentlicht – die letzte gültige Datei bleibt online.
- Bei inkompatiblen Änderungen wird `version` erhöht.
