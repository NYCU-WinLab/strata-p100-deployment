#!/usr/bin/env bash
# bench/ab_engine.sh with the watchdog's timer and the LLM gateway's socket stopped for the whole call, so that the
# watchdog does not act on the stopped service and no gateway request reaches the test engine.  Stopping the socket
# also stops the forwarder (strata-gateway-proxy.service has Requires= on it), which ends the gateway's open
# connections: so the wrapper first waits, up to AB_QUIET_IDLE_WAIT_S (900 s), for strata-q3's /metrics to say it
# serves nothing, and refuses if it does not get there.  A request that comes in between that check and the stop is
# cut.  Each of the two units is started again at the end if it ran before, also after a failure: on SIGTERM or SIGINT
# the signal is passed to bench/ab_engine.sh as SIGTERM, and they are started only once it has restored the service
# and ended.  If the wrapper itself is killed, a system timer started here (strata-ab-quiet-rescue) starts them within
# 10 minutes of the wrapper's end.  Same arguments as bench/ab_engine.sh; ENGINE_SCREEN_PHASES passes through.
# The call stops strata-q3 for hours: start it apart from any session that could end before it (on 2026-12-07 a
# session's end took the driver with it and left the service down: docs/engine-experiments.md), e.g.
#   setsid nohup bench/ab_engine_quiet.sh ARMS.json TAG:ARM ... > LOG 2>&1 < /dev/null &
# (under nohup, SIGHUP is ignored.)  A first version of this wrapper, with fixed arguments and without these rules, ran
# the backport A/B of 2026-12-07 (results/ab_engine-backports-20261207.log).  Needs sudo -n.
set -u
D=$(cd "$(dirname "$0")/.." && pwd)
TIMER=strata-q3-health.timer
SOCKET=strata-gateway-proxy.socket
RESCUE=strata-ab-quiet-rescue
URL=http://127.0.0.1:${AB_ENGINE_PORT:-8080}
CFG=${AB_ENGINE_PROD_TREE:-$HOME/dev/strata}/strata-iq3_xxs.json
say() { echo "[$(date +%T)] $*"; }
sudo -n true 2>/dev/null || { say "refusing: needs sudo -n"; exit 1; }
timer_was=$(systemctl is-active "$TIMER"); socket_was=$(systemctl is-active "$SOCKET")
units=()
[ "$timer_was" = active ] && units+=("$TIMER")
[ "$socket_was" = active ] && units+=("$SOCKET")

# strata-q3 idle: its /metrics, with the first key of the deployed config (as scripts/strata-health.sh reads it)
idle() {
  python3 -I - "$CFG" "$URL" <<'EOF' 2>/dev/null
import json, sys, urllib.request
cfg, url = sys.argv[1:3]
v = json.load(open(cfg)).get("api_key")
keys = [k.strip() for k in (v if isinstance(v, list) else str(v or "").split(",")) if str(k).strip()]
h = {"Authorization": f"Bearer {keys[0]}"} if keys else {}
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
live = json.load(opener.open(urllib.request.Request(url + "/metrics", headers=h), timeout=10))["live"]
sys.exit(0 if live.get("state") == "idle" and not live.get("running") and not live.get("queued") else 1)
EOF
}
wait_s=${AB_QUIET_IDLE_WAIT_S:-900}
for _ in $(seq 1 $(( (wait_s + 9) / 10 ))); do idle && break; sleep 10; done
idle || { say "refusing: strata-q3 did not become idle in $wait_s s (or its /metrics cannot be read): its gateway clients' replies would be cut"; exit 1; }

child=""; launching=0; pending=0
restore() {
  local bad=0
  if [ ${#units[@]} -gt 0 ]; then sudo -n systemctl start "${units[@]}" || bad=1; fi
  sudo -n systemctl stop "$RESCUE.timer" 2>/dev/null
  say "strata-q3 $(systemctl is-active strata-q3.service), $TIMER $(systemctl is-active "$TIMER") (was $timer_was), $SOCKET $(systemctl is-active "$SOCKET") (was $socket_was)"
  [ $bad = 0 ] || say "ERROR: could not start one of them again: start it by hand"
  return $bad
}
on_signal() {
  if [ -n "$child" ]; then say "signal: passing it on to ab_engine.sh and waiting for it"; kill -TERM "$child" 2>/dev/null
  elif [ $launching = 1 ]; then pending=1           # between the start of ab_engine.sh and its pid: passed on below
  else exit 130; fi
}
trap 'restore || exit 1' EXIT
trap on_signal INT TERM HUP
if [ ${#units[@]} -gt 0 ]; then
  # the rescue: every 10 minutes, once this wrapper's process is gone, start the units it stopped and end itself
  sudo -n systemctl stop "$RESCUE.timer" 2>/dev/null
  sudo -n systemd-run --unit="$RESCUE" --collect --on-active=10min --on-unit-active=10min --timer-property=AccuracySec=10s \
    /bin/sh -c "kill -0 $$ 2>/dev/null || { systemctl start ${units[*]}; systemctl stop $RESCUE.timer; }" > /dev/null ||
    { say "refusing: could not arm the rescue timer"; exit 1; }
fi
say "stopping $TIMER and $SOCKET (the forwarder stops with the socket)"
sudo -n systemctl stop "$TIMER" "$SOCKET" || { say "refusing: could not stop them"; exit 1; }
launching=1
"$D/bench/ab_engine.sh" "$@" &
child=$!
[ $pending = 1 ] && { say "signal: passing it on to ab_engine.sh and waiting for it"; kill -TERM "$child" 2>/dev/null; }
while :; do                         # a trapped signal ends `wait` early: wait again until ab_engine.sh itself has ended
  wait "$child"; rc=$?
  kill -0 "$child" 2>/dev/null || break
done
say "ab_engine.sh exit $rc"
exit $rc
