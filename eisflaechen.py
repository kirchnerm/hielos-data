#!/usr/bin/env python3
"""
Eissporthalle Frankfurt: Welche Eisflächen sind wann für den öffentlichen Lauf offen?

Liest die Wochenpläne (SVG-Grafiken) von https://www.eissporthalle-ffm.de/de/eislaufen,
wertet die blauen Balken aus und beantwortet Fragen wie "Was ist morgen um 9:00 offen?".

Nur Standardbibliothek, Python 3.9+.

Beispiele:
  python eisflaechen.py                          # heute, ganzer Tag
  python eisflaechen.py --time 19:00             # heute um 19:00
  python eisflaechen.py --date 2026-12-04        # morgen, ganzer Tag
  python eisflaechen.py --date 2026-12-04 --time 09:30
  python eisflaechen.py --svg plan.svg --week-start 2026-11-30 --debug
  python eisflaechen.py --json schedule.json     # alle Wochen als JSON (für die App)
"""
import argparse
import json
import datetime as dt
import re
import statistics
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

PAGE = "https://www.eissporthalle-ffm.de/de/eislaufen"
AREAS = ["Große Halle", "Kleine Halle", "Außenring", "Außenfläche"]
AREA_IDS = {"Große Halle": "grosse-halle", "Kleine Halle": "kleine-halle",
            "Außenring": "aussenring", "Außenfläche": "aussenflaeche"}
JSON_VERSION = 1
DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
FIRST_HOUR, LAST_HOUR = 7, 23  # Zeitachse der Grafik
UA = {"User-Agent": "Mozilla/5.0 (eisflaechen-script)"}


# ---------------------------------------------------------------- Download
def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", errors="replace")
    except OSError as e:
        sys.exit(f"Abruf fehlgeschlagen ({url}): {e}")


def find_week_svgs(html):
    """Liefert [(start_date, end_date, svg_url), ...] aus dem Seitenquelltext."""
    pat = (r'((?:https?://[^"\'\s)>]+)?/media/site/[^"\'\s)>]*?'
           r'(\d{2}\.\d{2}\.\d{4})-(\d{2}\.\d{2}\.\d{4})\.svg)')
    found = {}
    for url, a, b in re.findall(pat, html):
        d0 = dt.datetime.strptime(a, "%d.%m.%Y").date()
        d1 = dt.datetime.strptime(b, "%d.%m.%Y").date()
        found[(d0, d1)] = urllib.parse.urljoin(PAGE, url)
    # Seit Ende Dez. 2026: belegungsplan_kw53_2026_de.svg (ISO-Kalenderwoche)
    pat_kw = (r'((?:https?://[^"\'\s)>]+)?/media/site/[^"\'\s)>]*?'
              r'_kw(\d{1,2})_(\d{4})(?:_[a-z]{2})?\.svg)')
    for url, kw, year in re.findall(pat_kw, html):
        if url.rsplit("/", 1)[-1].endswith(("_en.svg", "_fr.svg")):
            continue
        try:
            d0 = dt.date.fromisocalendar(int(year), int(kw), 1)
        except ValueError:
            continue
        found.setdefault((d0, d0 + dt.timedelta(days=6)), urllib.parse.urljoin(PAGE, url))
    return sorted((k[0], k[1], v) for k, v in found.items())


# ---------------------------------------------------------------- SVG lesen
def strip_ns(tag):
    return tag.split("}", 1)[-1]


def mat_mul(m, n):
    a1, b1, c1, d1, e1, f1 = m
    a2, b2, c2, d2, e2, f2 = n
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def parse_transform(s):
    m = (1, 0, 0, 1, 0, 0)
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s or ""):
        v = [float(x) for x in re.split(r"[\s,]+", args.strip()) if x]
        if name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "matrix" and len(v) == 6:
            t = tuple(v)
        else:
            continue
        m = mat_mul(m, t)
    return m


def apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def num(s, default=0.0):
    if s is None:
        return default
    mt = re.match(r"\s*(-?\d*\.?\d+(?:[eE][-+]?\d+)?)", str(s))
    return float(mt.group(1)) if mt else default


def parse_color(c):
    if not c:
        return None
    c = c.strip().lower()
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) == 6:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    mt = re.match(r"rgb\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", c)
    if mt:
        return tuple(int(x) for x in mt.groups())
    return None


def is_open_blue(rgb):
    """Dunkles Blau = öffentlicher Eislauf (weiß/hell = Training/Veranstaltung)."""
    if not rgb:
        return False
    r, g, b = rgb
    return r < 110 and b > 110 and (b - r) > 50


def read_svg(svg_text):
    root = ET.fromstring(svg_text)
    css = {}
    for el in root.iter():
        if strip_ns(el.tag) == "style" and el.text:
            for cls, body in re.findall(r"\.([\w-]+)\s*\{([^}]*)\}", el.text):
                css[cls] = body

    def style_fill(el, inherited):
        fill = el.get("fill")
        style = el.get("style", "")
        for cls in (el.get("class") or "").split():
            style += ";" + css.get(cls, "")
        mt = re.search(r"fill\s*:\s*([^;]+)", style)
        if mt:
            fill = mt.group(1)
        return fill if fill else inherited

    rects, texts, lines = [], [], []

    def walk(el, m, fill):
        tag = strip_ns(el.tag)
        m = mat_mul(m, parse_transform(el.get("transform")))
        fill = style_fill(el, fill)
        if tag == "rect":
            x, y = num(el.get("x")), num(el.get("y"))
            w, h = num(el.get("width")), num(el.get("height"))
            x0, y0 = apply(m, x, y)
            x1, y1 = apply(m, x + w, y + h)
            rects.append((min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0),
                          parse_color(fill)))
        elif tag == "line":
            p0 = apply(m, num(el.get("x1")), num(el.get("y1")))
            p1 = apply(m, num(el.get("x2")), num(el.get("y2")))
            lines.append((p0, p1))
        elif tag == "text":
            txt = "".join(el.itertext()).strip()
            if txt:
                x, y = apply(m, num(el.get("x")), num(el.get("y")))
                fs = num(el.get("font-size"), 12.0)
                mt = re.search(r"font-size\s*:\s*([\d.]+)", el.get("style", ""))
                if mt:
                    fs = float(mt.group(1))
                anchor = el.get("text-anchor", "start")
                w = 0.55 * fs * len(txt)
                if anchor == "middle":
                    x_center = x
                elif anchor == "end":
                    x_center = x - w / 2
                else:
                    x_center = x + w / 2
                texts.append((txt, x_center, y - 0.35 * fs))
            return
        for ch in el:
            walk(ch, m, fill)

    walk(root, (1, 0, 0, 1, 0, 0), None)
    return rects, texts, lines


def cluster(values, tol=0.5):
    """Sortierte, zusammengefasste Positionen (Werte näher als tol = eine Position)."""
    out = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= tol:
            out[-1].append(v)
        else:
            out.append([v])
    return [statistics.mean(c) for c in out]


def axis_from_text(texts):
    """Zeitachse über die Stunden-Beschriftungen 7..23 -> (steigung, achsenabschnitt)."""
    hours = {}
    for txt, x, y in texts:
        if re.fullmatch(r"\d{1,2}", txt) and FIRST_HOUR <= int(txt) <= LAST_HOUR:
            n = int(txt)
            if n not in hours or y < hours[n][1]:
                hours[n] = (x, y)
    if len(hours) < 4:
        return None
    ns = sorted(hours)
    xs = [hours[n][0] for n in ns]
    mean_n, mean_x = statistics.mean(ns), statistics.mean(xs)
    slope = (sum((n - mean_n) * (x - mean_x) for n, x in zip(ns, xs))
             / sum((n - mean_n) ** 2 for n in ns))
    return slope, mean_x - slope * mean_n


def axis_from_grid(lines):
    """Zeitachse über das Raster: senkrechte Linien, linke = 7 Uhr, rechte = 23 Uhr."""
    xs = cluster(x0 for (x0, y0), (x1, y1) in lines if abs(x0 - x1) < 0.01 and abs(y0 - y1) > 1)
    if len(xs) < 2 or (len(xs) - 1) % (LAST_HOUR - FIRST_HOUR):
        return None
    steps = [b - a for a, b in zip(xs, xs[1:])]
    if max(steps) - min(steps) > 0.1 * statistics.mean(steps):
        return None  # nicht gleichmäßig -> kein Zeitraster
    slope = (xs[-1] - xs[0]) / (LAST_HOUR - FIRST_HOUR)
    return slope, xs[0] - slope * FIRST_HOUR


def rows_from_grid(lines, bar_h):
    """Zeilenmitten über waagerechte Rasterlinien: Bänder etwa so hoch wie ein Balken."""
    ys = cluster(y0 for (x0, y0), (x1, y1) in lines if abs(y0 - y1) < 0.01 and abs(x0 - x1) > 1)
    bands = [(a + b) / 2 for a, b in zip(ys, ys[1:]) if 0.75 * bar_h <= b - a <= 1.25 * bar_h]
    if len(bands) != 7 * len(AREAS):
        return None
    return [(y, AREAS[i % len(AREAS)]) for i, y in enumerate(bands)]


# ---------------------------------------------------------------- Plan bauen
def build_schedule(svg_text, debug=False):
    """Gibt {(tag_index, bereich): [(start_h, ende_h), ...]} zurück (Stunden als float)."""
    rects, texts, lines = read_svg(svg_text)
    if debug:
        print(f"[debug] {len(rects)} Rechtecke, {len(texts)} Texte, {len(lines)} Linien",
              file=sys.stderr)

    # Zeitachse: aus Beschriftungen, sonst (Text als Pfade exportiert) aus dem Raster
    axis = axis_from_text(texts) or axis_from_grid(lines)
    if not axis:
        raise RuntimeError("Zeitachse nicht gefunden (weder Stunden-Beschriftungen noch Raster).")
    slope, icpt = axis

    def x_to_h(x):
        return (x - icpt) / slope

    # Zeilen: 28 Bereichsbeschriftungen von oben nach unten, sonst Rasterbänder
    rows = sorted((y, txt) for txt, x, y in texts if txt in AREAS)
    if len(rows) != 28:
        blue_h = [h for x, y, w, h, rgb in rects if is_open_blue(rgb)]
        rows = rows_from_grid(lines, statistics.median(blue_h)) if blue_h else None
    if not rows:
        raise RuntimeError("Zeilen (7 Tage x 4 Flächen) nicht gefunden.")
    if debug:
        print(f"[debug] {FIRST_HOUR} Uhr bei x={icpt + FIRST_HOUR * slope:.1f}, "
              f"1 h = {slope:.2f}", file=sys.stderr)
    row_y = [y for y, _ in rows]
    min_gap = min(b - a for a, b in zip(row_y, row_y[1:]))

    sched = {}
    for x, y, w, h, rgb in rects:
        if not is_open_blue(rgb) or w < 2 or h < 0.3 * min_gap or h > 1.5 * min_gap:
            continue
        cy = y + h / 2
        i = min(range(28), key=lambda k: abs(row_y[k] - cy))
        if abs(row_y[i] - cy) > 0.6 * min_gap:
            continue
        key = (i // 4, rows[i][1])
        sched.setdefault(key, []).append((x_to_h(x), x_to_h(x + w)))

    for key, iv in sched.items():
        iv.sort()
        merged = [list(iv[0])]
        for a, b in iv[1:]:
            if a - merged[-1][1] < 1 / 30:  # Lücke < 2 min = durchgehend
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        sched[key] = [tuple(m) for m in merged]
    return sched


# ---------------------------------------------------------------- Ausgabe
def fmt(h):
    mins = int(round(h * 60 / 5) * 5)  # auf 5 Minuten runden
    return f"{mins // 60:02d}:{mins % 60:02d}"


def report(sched, day_idx, date, at=None):
    print(f"{DAYS[day_idx]}., {date.strftime('%d.%m.%Y')}")
    for area in AREAS:
        iv = sched.get((day_idx, area), [])
        if at is not None:
            hit = [(a, b) for a, b in iv if a <= at < b]
            if hit:
                print(f"  OFFEN        {area:<14} {fmt(hit[0][0])}-{fmt(hit[0][1])}")
            else:
                print(f"  geschlossen  {area}")
        else:
            txt = ", ".join(f"{fmt(a)}-{fmt(b)}" for a, b in iv) or "nicht für Publikum offen"
            print(f"  {area:<14} {txt}")
    print("\nHinweis: Zeiten aus der Grafik abgelesen (±5 Min.); Änderungen vorbehalten.")


def week_days(sched, start):
    """{datum_iso: {area_id: [["HH:MM", "HH:MM"], ...]}} für die 7 Tage ab start."""
    days = {}
    for i in range(7):
        day = {}
        for area in AREAS:
            iv = [[fmt(a), fmt(b)] for a, b in sched.get((i, area), [])]
            for a, b in iv:
                if not (f"{FIRST_HOUR:02d}:00" <= a < b <= f"{LAST_HOUR:02d}:00"):
                    raise RuntimeError(f"Unplausibles Intervall {a}-{b} ({area}, Tag {i}).")
            day[AREA_IDS[area]] = iv
        days[(start + dt.timedelta(days=i)).isoformat()] = day
    return days


def build_json(weeks, now=None):
    """weeks: [(start, end, url, svg_text)] -> JSON-Objekt (Schema-Version JSON_VERSION)."""
    now = now or dt.datetime.now(dt.timezone.utc).astimezone()
    days = {}
    for start, end, url, svg in weeks:
        try:
            days.update(week_days(build_schedule(svg), start))
        except (RuntimeError, ET.ParseError) as e:
            raise RuntimeError(f"Woche {start:%d.%m.}-{end:%d.%m.%Y}: {e}") from e
    return {
        "version": JSON_VERSION,
        "generated": now.isoformat(timespec="seconds"),
        "source": PAGE,
        "timezone": "Europe/Berlin",
        "areas": [{"id": AREA_IDS[a], "name": a} for a in AREAS],
        "weeks": [{"start": s.isoformat(), "end": e.isoformat(), "url": u}
                  for s, e, u, _ in weeks],
        "days": dict(sorted(days.items())),
    }


def write_json(path):
    weeks = find_week_svgs(fetch(PAGE))
    if not weeks:
        sys.exit("Keine Wochenpläne auf der Seite gefunden (Seitenstruktur geändert?).")
    try:
        data = build_json([(s, e, u, fetch(u)) for s, e, u in weeks])
    except RuntimeError as e:
        sys.exit(f"SVG konnte nicht ausgewertet werden: {e}")
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if path == "-":
        print(text)
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"{path}: {len(data['days'])} Tage aus {len(weeks)} Wochen", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--date", help="Datum YYYY-MM-DD (Standard: heute)")
    ap.add_argument("--time", help="Uhrzeit HH:MM (ohne Angabe: ganzer Tag)")
    ap.add_argument("--svg", help="lokale SVG-Datei statt Live-Abruf (zum Testen)")
    ap.add_argument("--week-start", help="Montag der Woche (YYYY-MM-DD) bei --svg")
    ap.add_argument("--json", metavar="DATEI", help="alle Wochen als JSON schreiben ('-' = stdout)")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()

    if a.json:
        write_json(a.json)
        return

    date = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    at = None
    if a.time:
        hh, mm = a.time.split(":")
        at = int(hh) + int(mm) / 60

    if a.svg:
        with open(a.svg, encoding="utf-8") as f:
            svg = f.read()
        if a.week_start:
            start = dt.date.fromisoformat(a.week_start)
        else:
            mt = re.search(r"(\d{2}\.\d{2}\.\d{4})-\d{2}\.\d{2}\.\d{4}", a.svg)
            if not mt:
                sys.exit("Bitte --week-start angeben.")
            start = dt.datetime.strptime(mt.group(1), "%d.%m.%Y").date()
    else:
        weeks = find_week_svgs(fetch(PAGE))
        if not weeks:
            sys.exit("Keine Wochenpläne auf der Seite gefunden (Seitenstruktur geändert?).")
        match = [w for w in weeks if w[0] <= date <= w[1]]
        if not match:
            sys.exit("Für %s ist (noch) kein Plan online. Verfügbar: %s" % (
                date, ", ".join(f"{w[0]:%d.%m.}-{w[1]:%d.%m.%Y}" for w in weeks)))
        start, _, url = match[0]
        svg = fetch(url)

    try:
        sched = build_schedule(svg, debug=a.debug)
    except (RuntimeError, ET.ParseError) as e:
        sys.exit(f"SVG konnte nicht ausgewertet werden: {e}\n"
                 "Möglicherweise sind die Balken als Pixelbild eingebettet.")
    report(sched, (date - start).days, date, at)


if __name__ == "__main__":
    main()
