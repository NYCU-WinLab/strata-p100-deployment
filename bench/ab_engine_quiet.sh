#!/usr/bin/env bash
# bench/ab_engine.sh with the watchdog's timer and the LLM gateway's socket stopped for the whole call, so that the
# watchdog does not act on the stopped service and no gateway request reaches the test engine.  Stopping the socket
# also stops the forwarder (strata-gateway-proxy.service has Requires= on it), which ends the gateway's open
# connections: so the wrapper first waits, up to AB_QUIET_IDLE_WAIT_S (900 s), for strata-q3's /metrics to say it
# serves nothing, and refuses if it does not get there.  A request that comes in between that check and the stop, a
# second or two, is cut.  The units it stopped are given to bench/ab_engine.sh as AB_ENGINE_START_AFTER: it starts them
# once strata-q3 is active again, at its end or by its rescue timer if it is killed.  This wrapper starts them too at
# its end, but only when strata-q3 is active and no test engine runs.  On SIGTERM or SIGINT the signal is passed to
# bench/ab_engine.sh as SIGTERM, and the wrapper waits for it to end.  Same arguments as bench/ab_engine.sh;
# ENGINE_SCREEN_PHASES passes through.
# The call stops strata-q3 for hours: start it apart from any session that could end before it (on 2026-12-07 a
# session's end took the driver with it and left the service down: docs/engine-experiments.md), e.g.
#   setsid nohup bench/ab_engine_quiet.sh ARMS.json TAG:ARM ... > LOG 2>&1 < /dev/null &
# (under nohup, SIGHUP is ignored.)  A first version of this wrapper, with fixed arguments and without these rules, ran
# the backport A/B of 2026-12-07 (results/ab_engine-backports-20261207.log).  Needs sudo -n.
set -u
D=$(cd "$(dirname "$0")/.." && pwd)
TIMER=strata-q3-health.timer
SOCKET=strata-gateway-proxy.socket
URL=http://127.0.0.1:${AB_ENGINE_PORT:-8080}
CFG=${AB_ENGINE_PROD_TREE:-$HOME/dev/strata}/strata-iq3_xxs.json
say() { echo "[$(date +%T)] $*"; }
sudo -n true 2>/dev/null || { say "refusing: needs sudo -n"; exit 1; }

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

units=()
systemctl is-active -q "$TIMER" && units+=("$TIMER")
systemctl is-active -q "$SOCKET" && units+=("$SOCKET")
child=""; launching=0; pending=0
restore() {
  trap '' INT TERM HUP            # a second signal must not stop the restore halfway
  [ ${#units[@]} -gt 0 ] || return 0
  if systemctl is-active -q strata-q3.service && ! systemctl is-active -q strata-ab-engine.service; then
    sudo -n systemctl start "${units[@]}" || { say "ERROR: could not start ${units[*]} again: start them by hand"; return 1; }
    say "started ${units[*]} again"
  else
    say "strata-q3 is $(systemctl is-active strata-q3.service), the test unit $(systemctl is-active strata-ab-engine.service): ${units[*]} stay stopped; bench/ab_engine.sh's rescue timer starts them with strata-q3"
  fi
}
on_signal() {
  if [ -n "$child" ]; then say "signal: passing it on to ab_engine.sh and waiting for it"; kill -TERM "$child" 2>/dev/null
  elif [ $launching = 1 ]; then pending=1           # between the start of ab_engine.sh and its pid: passed on below
  else exit 130; fi
}
trap 'restore || exit 1' EXIT
trap on_signal INT TERM HUP
if [ ${#units[@]} -gt 0 ]; then
  say "stopping ${units[*]} (the gateway's forwarder stops with its socket)"
  sudo -n systemctl stop "${units[@]}" || { say "refusing: could not stop them"; exit 1; }
fi
launching=1
AB_ENGINE_START_AFTER="${units[*]}" "$D/bench/ab_engine.sh" "$@" &
child=$!
[ $pending = 1 ] && { say "signal: passing it on to ab_engine.sh and waiting for it"; kill -TERM "$child" 2>/dev/null; }
while :; do                         # a trapped signal ends `wait` early: wait again until ab_engine.sh itself has ended
  wait "$child"; rc=$?
  kill -0 "$child" 2>/dev/null || break
done
say "ab_engine.sh exit $rc"
exit $rc
