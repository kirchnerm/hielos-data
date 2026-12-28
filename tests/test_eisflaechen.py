"""Tests gegen gespeicherte Wochenpläne. Sollwerte visuell mit der Grafik abgeglichen.

Ausführen:  python3 -m unittest discover -s tests
"""
import datetime as dt
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eisflaechen as ef  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
WEEKS = {
    dt.date(2026, 11, 30): "30.11.2026-06.12.2026.svg",
    dt.date(2026, 12, 7): "07.12.2026-13.12.2026.svg",
    dt.date(2026, 12, 21): "21.12.2026-27.12.2026.svg",
}


def load(start):
    return (FIX / WEEKS[start]).read_text(encoding="utf-8")


def days_of(start):
    return ef.week_days(ef.build_schedule(load(start)), start)


class WeekParsing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days = {}
        for start in WEEKS:
            cls.days.update(days_of(start))

    def test_monday_all_areas(self):
        self.assertEqual(self.days["2026-11-30"], {
            "grosse-halle": [["09:00", "13:15"], ["17:45", "22:00"]],
            "kleine-halle": [["09:00", "14:45"], ["17:15", "17:45"], ["19:45", "22:30"]],
            "aussenring": [["09:00", "18:15"], ["21:00", "22:00"]],
            "aussenflaeche": [["10:45", "17:15"]],
        })

    def test_game_day_big_hall_closed_evening(self):
        # Fr 04.12.: 19:30 Spiel Löwen - Köln
        self.assertEqual(self.days["2026-12-04"]["grosse-halle"],
                         [["09:00", "09:45"], ["11:00", "17:00"]])

    def test_sunday_outdoor_area_closed(self):
        self.assertEqual(self.days["2026-12-06"]["aussenflaeche"], [])

    def test_closed_days(self):
        for day in ("2026-12-09", "2026-12-24"):
            self.assertTrue(all(iv == [] for iv in self.days[day].values()), day)

    def test_christmas_day_from_14(self):
        self.assertEqual(self.days["2026-12-25"], {
            "grosse-halle": [["14:00", "22:30"]],
            "kleine-halle": [["14:00", "22:30"]],
            "aussenring": [["14:30", "22:30"]],
            "aussenflaeche": [],
        })

    def test_every_day_has_all_areas(self):
        self.assertEqual(len(self.days), 21)
        for day, areas in self.days.items():
            self.assertEqual(set(areas), set(ef.AREA_IDS.values()), day)


class PageAndJson(unittest.TestCase):
    def test_find_week_svgs(self):
        weeks = ef.find_week_svgs((FIX / "eislaufen.html").read_text(encoding="utf-8"))
        self.assertEqual([w[0] for w in weeks],
                         [dt.date(2026, 11, 30), dt.date(2026, 12, 7),
                          dt.date(2026, 12, 14), dt.date(2026, 12, 21)])
        self.assertTrue(all(w[2].startswith("https://") and w[2].endswith(".svg") for w in weeks))

    def test_find_week_svgs_kw_names(self):
        # Seit Ende Dez. 2026 heißen die Pläne belegungsplan_kwNN_JJJJ_de.svg
        weeks = ef.find_week_svgs((FIX / "eislaufen_kw.html").read_text(encoding="utf-8"))
        self.assertEqual(weeks[0][:2], (dt.date(2026, 12, 28), dt.date(2027, 1, 3)))
        self.assertEqual(len(weeks), 9)
        self.assertTrue(all(w[2].endswith("_de.svg") for w in weeks))

    def test_build_json(self):
        weeks = [(s, s + dt.timedelta(days=6), "https://example.invalid/" + f, load(s))
                 for s, f in WEEKS.items()]
        now = dt.datetime(2026, 12, 3, 17, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))
        data = json.loads(json.dumps(ef.build_json(weeks, now=now), ensure_ascii=False))
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["generated"], "2026-12-03T17:00:00+01:00")
        self.assertEqual([a["id"] for a in data["areas"]],
                         ["grosse-halle", "kleine-halle", "aussenring", "aussenflaeche"])
        self.assertEqual(list(data["days"]), sorted(data["days"]))
        self.assertEqual(data["days"]["2026-12-25"]["aussenring"], [["14:30", "22:30"]])

    def test_broken_svg_raises(self):
        weeks = [(dt.date(2026, 11, 30), dt.date(2026, 12, 6), "x",
                  '<svg xmlns="http://www.w3.org/2000/svg"></svg>')]
        with self.assertRaises(RuntimeError):
            ef.build_json(weeks)


if __name__ == "__main__":
    unittest.main()
