"""Exit 0, wenn der Plan heute und die nächsten Tage abdeckt (Ortszeit Europe/Berlin).

  python tools/coverage.py site/schedule.json            # heute bis übermorgen
  python tools/coverage.py site/schedule.json --days 6   # heute plus 6 Tage
"""
import argparse
import datetime as dt
import json
import pathlib
import sys
from zoneinfo import ZoneInfo

ap = argparse.ArgumentParser()
ap.add_argument("schedule")
ap.add_argument("--days", type=int, default=2, help="so viele Tage nach heute müssen drin sein")
ap.add_argument("--today", help="YYYY-MM-DD statt heute (zum Testen)")
a = ap.parse_args()

today = (dt.date.fromisoformat(a.today) if a.today
         else dt.datetime.now(ZoneInfo("Europe/Berlin")).date())
days = json.loads(pathlib.Path(a.schedule).read_text(encoding="utf-8"))["days"]
missing = [d.isoformat() for d in (today + dt.timedelta(n) for n in range(a.days + 1))
           if d.isoformat() not in days]
if missing:
    last = max(days) if days else "–"
    sys.exit(f"Plan fehlt für {', '.join(missing)} (letzter Tag im Plan: {last}).")
print(f"Plan reicht bis {max(days)}.")
