#!/bin/bash
# detached: tools/refresh_report.sh  -> reruns export every 60 s; stop with tools/refresh_report.sh stop
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-$(realpath -s ../venv/bin/python 2>/dev/null)}; [ -x "$PY" ] || PY=python3
if [ "$1" = stop ]; then kill "$(cat /tmp/murphy_refresh.pid 2>/dev/null)" 2>/dev/null; exit 0; fi
if [ "$1" != loop ]; then nohup setsid "$0" loop >/tmp/murphy_refresh.log 2>&1 & echo $! >/tmp/murphy_refresh.pid; echo started; exit 0; fi
while true; do $PY -I dataset/export.py "${@:2}"; sleep 60; done
