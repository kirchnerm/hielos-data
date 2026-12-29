"""Tests für das Sammeln der Webcam-Bilder. Ohne Netz: Der Abruf wird durch eine Attrappe ersetzt.

Ausführen:  python3 -m unittest discover -s tests
"""
import datetime as dt
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webcam"))
import sammeln  # noqa: E402

JPEG = b"\xff\xd8" + b"x" * sammeln.MIN_BYTES + b"\xff\xd9"
WINTER = "Mon, 28 Dec 2026 21:45:02 GMT"   # 22:45 MEZ
SOMMER = "Sat, 29 Aug 2026 08:15:02 GMT"   # 10:15 MESZ


class Ablage(unittest.TestCase):
    def test_ortszeit_im_winter(self):
        when = sammeln.taken_at(WINTER)
        self.assertEqual(sammeln.target("a", "grosse-halle", when),
                         pathlib.Path("a/grosse-halle/2026-12-28/2026-12-28T2245.jpg"))

    def test_ortszeit_im_sommer(self):
        self.assertEqual(sammeln.target("a", "aussenring", sammeln.taken_at(SOMMER)).name, "2026-08-29T1015.jpg")

    def test_kurz_vor_mitternacht_utc_ist_schon_der_naechste_tag(self):
        when = sammeln.taken_at("Thu, 31 Dec 2026 23:30:00 GMT")
        self.assertEqual(sammeln.target("a", "aussenring", when).parent.name, "2027-01-01")

    def test_ohne_kopfzeile_gilt_die_aktuelle_zeit(self):
        now = dt.datetime(2026, 12, 29, 8, 3, tzinfo=dt.timezone.utc)
        for kaputt in (None, "", "gestern"):
            self.assertEqual(sammeln.taken_at(kaputt, now).strftime("%Y-%m-%dT%H%M"), "2026-12-29T0903")


class Jpeg(unittest.TestCase):
    def test_vollstaendig(self):
        self.assertTrue(sammeln.is_jpeg(JPEG))
        self.assertTrue(sammeln.is_jpeg(JPEG + b"\x00\x00"))

    def test_abgeschnitten_zu_klein_oder_fehlerseite(self):
        self.assertFalse(sammeln.is_jpeg(JPEG[:-2]))
        self.assertFalse(sammeln.is_jpeg(b"\xff\xd8\xff\xd9"))
        self.assertFalse(sammeln.is_jpeg(b"<html>" + b"x" * sammeln.MIN_BYTES))


class Sammeln(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = pathlib.Path(tmp.name)
        self.calls = []

    def collect(self, *answers):
        """Lässt den Abruf nacheinander die angegebenen Antworten liefern (Ausnahmen werden geworfen)."""
        queue = list(answers)

        def get(url, since):
            self.calls.append(since)
            answer = queue.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        return sammeln.collect(self.out, "grosse-halle", "http://x", sleep=lambda s: None, get=get)

    def files(self):
        return sorted(p.name for p in self.out.rglob("*.jpg"))

    def test_speichert_und_fragt_danach_bedingt(self):
        self.assertIn("gespeichert", self.collect((JPEG, WINTER)))
        self.assertEqual(self.files(), ["2026-12-28T2245.jpg"])
        self.assertIn("unverändert seit 28.12. 22:45", self.collect(None))
        self.assertEqual(self.calls, [None, WINTER])

    def test_vorhandenes_bild_wird_nicht_ueberschrieben(self):
        self.collect((JPEG, WINTER))
        (self.out / "grosse-halle" / sammeln.STAND).unlink()
        self.assertIn("schon da", self.collect((JPEG + b"\x00", WINTER)))
        path = self.out / "grosse-halle" / "2026-12-28" / "2026-12-28T2245.jpg"
        self.assertEqual(path.read_bytes(), JPEG)

    def test_dateizeit_ist_der_aufnahmezeitpunkt(self):
        self.collect((JPEG, WINTER))
        path = next(self.out.rglob("*.jpg"))
        self.assertEqual(int(path.stat().st_mtime), int(sammeln.taken_at(WINTER).timestamp()))

    def test_halbes_bild_wird_noch_einmal_geholt(self):
        self.assertIn("gespeichert", self.collect(sammeln.Unvollstaendig("halb"), (JPEG, WINTER)))
        self.assertEqual(len(self.calls), 2)

    def test_gibt_nach_drei_versuchen_auf_und_hinterlaesst_nichts(self):
        with self.assertRaises(OSError):
            self.collect(*[OSError("Netz weg")] * sammeln.TRIES)
        self.assertEqual(len(self.calls), sammeln.TRIES)
        self.assertEqual([p.name for p in self.out.rglob("*") if p.is_file()], [])


if __name__ == "__main__":
    unittest.main()
