#!/usr/bin/env bash
# bench/ab_engine.sh with the watchdog's timer and the LLM gateway's socket stopped for the whole call, so that the
# watchdog does not act on the stopped service and no new gateway connection reaches the test engine.  Connections
# the gateway already has stay open: bench/ab_engine.sh waits for the service to serve nothing before it stops it.
# Each of the two is started again at the end if it ran before, also after a failure; on SIGTERM, SIGINT or SIGHUP the
# signal is passed to bench/ab_engine.sh as SIGTERM, and the two are started again only once it has restored the
# service and ended.  Same arguments as bench/ab_engine.sh; ENGINE_SCREEN_PHASES passes through.
# The call stops strata-q3 for hours: start it apart from any session that could end before it (on 2026-12-07 a
# session's end took the driver with it and left the service down: docs/engine-experiments.md), e.g.
#   setsid nohup bench/ab_engine_quiet.sh ARMS.json TAG:ARM ... > LOG 2>&1 < /dev/null &
# A first version of this wrapper, with fixed arguments and without these signal and restore rules, ran the backport
# A/B of 2026-12-07 (results/ab_engine-backports-20261207.log).  Needs sudo -n.
set -u
D=$(cd "$(dirname "$0")/.." && pwd)
TIMER=strata-q3-health.timer
SOCKET=strata-gateway-proxy.socket
say() { echo "[$(date +%T)] $*"; }
sudo -n true 2>/dev/null || { say "refusing: needs sudo -n"; exit 1; }
timer_was=$(systemctl is-active "$TIMER"); socket_was=$(systemctl is-active "$SOCKET")
child=""
restore() {
  local bad=0
  if [ "$timer_was" = active ]; then sudo -n systemctl start "$TIMER" || bad=1; fi
  if [ "$socket_was" = active ]; then sudo -n systemctl start "$SOCKET" || bad=1; fi
  say "strata-q3 $(systemctl is-active strata-q3.service), $TIMER $(systemctl is-active "$TIMER") (was $timer_was), $SOCKET $(systemctl is-active "$SOCKET") (was $socket_was)"
  [ $bad = 0 ] || say "ERROR: could not start one of them again: start it by hand"
  return $bad
}
trap 'restore || exit 1' EXIT
trap 'if [ -n "$child" ]; then say "signal: passing it on to ab_engine.sh and waiting for it"; kill -TERM "$child" 2>/dev/null; else exit 130; fi' INT TERM HUP
say "stopping $TIMER and $SOCKET"
sudo -n systemctl stop "$TIMER" "$SOCKET" || { say "refusing: could not stop them"; exit 1; }
"$D/bench/ab_engine.sh" "$@" &
child=$!
while :; do                         # a trapped signal ends `wait` early: wait again until ab_engine.sh itself has ended
  wait "$child"; rc=$?
  kill -0 "$child" 2>/dev/null || break
done
say "ab_engine.sh exit $rc"
exit $rc
