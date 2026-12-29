#!/bin/bash
# Richtet das Sammeln der Webcam-Bilder auf dem Server ein, der auch camaleon und die Besucherzählung bedient.
# Siehe README.md in diesem Ordner. Lässt sich gefahrlos erneut ausführen, z. B. nach einer Änderung am Skript.
#
#   webcam/setup.sh kirchner@<server>
#
# Vom Mac aus aufrufen. Das Skript kopiert sich und die Dateien auf den Server und läuft dort mit sudo weiter.
set -euo pipefail

NAME=eisgude-webcam
LIB=/usr/local/lib/$NAME
DATA=/var/lib/$NAME

remote() {
  local dir="$1" login="${SUDO_USER:-}"

  # 1. Voraussetzung: Python 3.9+ mit Zeitzonen-Daten
  python3 -c 'import sys, zoneinfo; assert sys.version_info >= (3, 9); zoneinfo.ZoneInfo("Europe/Berlin")' \
    || { echo "Python 3.9+ mit Zeitzonen-Daten (tzdata) fehlt." >&2; exit 1; }

  # 2. Benutzer und Datenverzeichnis
  id $NAME >/dev/null 2>&1 || useradd --system --home-dir $DATA --shell /usr/sbin/nologin $NAME
  install -d -o $NAME -g $NAME -m 750 $DATA
  # Wer sich anmeldet, soll die Bilder ohne sudo abholen können (rsync). Gilt ab der nächsten Anmeldung.
  if [ -n "$login" ] && [ "$login" != root ]; then
    case " $(id -nG "$login") " in
      *" $NAME "*) ;;
      *) echo "→ $login in die Gruppe $NAME aufnehmen"; usermod -aG $NAME "$login" ;;
    esac
  fi

  # 3. Skript
  install -d -m 755 $LIB
  install -m 644 "$dir/sammeln.py" $LIB/sammeln.py

  # 4. systemd: Dienst und Zeitgeber
  local changed=0
  for unit in $NAME.service $NAME.timer; do
    if ! cmp -s "$dir/$unit" /etc/systemd/system/$unit; then
      install -m 644 "$dir/$unit" /etc/systemd/system/$unit
      changed=1
    fi
  done
  [ $changed = 0 ] || systemctl daemon-reload
  systemctl enable $NAME.timer >/dev/null 2>&1
  systemctl restart $NAME.timer

  # 5. Gleich einmal laufen lassen, damit Fehler sofort auffallen
  echo "→ Erster Lauf"
  if ! systemctl start $NAME.service; then
    journalctl --no-pager -u $NAME.service -n 15
    echo "Der erste Lauf ist fehlgeschlagen, der Zeitgeber läuft trotzdem weiter." >&2
    exit 1
  fi
  journalctl --no-pager -u $NAME.service -n 6 -o cat
  echo
  systemctl --no-pager list-timers $NAME.timer
  echo
  echo "Fertig. Bilder liegen in $DATA ($(du -sh $DATA | cut -f1), frei: $(df -h --output=avail $DATA | tail -1 | tr -d ' '))."
}

if [ "${1:-}" = "--remote" ]; then
  [ "$(id -u)" = 0 ] || { echo "Auf dem Server mit sudo ausführen." >&2; exit 1; }
  remote "$(dirname "$0")"
  exit 0
fi

[ $# = 1 ] || { echo "Aufruf: $0 <benutzer>@<server>" >&2; exit 1; }
HOST="$1"
HERE=$(cd "$(dirname "$0")" && pwd)

DIR=$(ssh "$HOST" mktemp -d)
scp -q "$HERE/setup.sh" "$HERE/sammeln.py" "$HERE/$NAME.service" "$HERE/$NAME.timer" "$HOST:$DIR/"
ssh -t "$HOST" "sudo bash $DIR/setup.sh --remote; rc=\$?; rm -rf $DIR; exit \$rc"
