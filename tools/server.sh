#!/usr/bin/env bash
# Murphy server on 127.0.0.1:9790. Usage: tools/server.sh start|stop|restart|status
cd /home/hatem/pan2hack/murphy || exit 1
PY=/home/hatem/pan2hack/venv/bin/python
LOG=runs/_server.log; PIDF=runs/_server.pid
mkdir -p runs
status() { if [ -f $PIDF ] && kill -0 "$(cat $PIDF)" 2>/dev/null; then echo "running pid $(cat $PIDF)"; curl -s -m 3 http://127.0.0.1:9790/api/health; echo; else echo stopped; return 1; fi; }
start() { status >/dev/null && { echo "already running"; return; }; setsid nohup $PY -I -m server.app >>$LOG 2>&1 < /dev/null & echo $! > $PIDF; sleep 2; status; }
stop() { [ -f $PIDF ] && kill "$(cat $PIDF)" 2>/dev/null; rm -f $PIDF; echo stopped; }
case "$1" in start) start;; stop) stop;; restart) stop; sleep 1; start;; status) status;; *) echo "usage: $0 start|stop|restart|status";; esac
