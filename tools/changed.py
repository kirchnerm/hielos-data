"""Exit 0, wenn sich der Plan (ohne Zeitstempel 'generated') gegenüber der alten Datei geändert hat."""
import json
import pathlib
import sys

new, old = (pathlib.Path(p) for p in sys.argv[1:3])
if not old.exists():
    sys.exit(0)
strip = lambda p: {k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if k != "generated"}
sys.exit(0 if strip(new) != strip(old) else 1)
