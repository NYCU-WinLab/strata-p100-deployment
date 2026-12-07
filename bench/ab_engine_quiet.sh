#!/usr/bin/env bash
# bench/ab_engine.sh with the watchdog's timer and the LLM gateway's socket stopped for the whole call, so that only the
# screen reaches the test engine and the watchdog does not act on the stopped service; both are started again at the
# end, also after a failure or an interrupt.  Same arguments as bench/ab_engine.sh; ENGINE_SCREEN_PHASES passes through.
# The call stops strata-q3 for hours: start it apart from any session that could end before it (2026-12-07, a session's
# end took the driver with it and left the service down: docs/engine-experiments.md), e.g.
#   setsid nohup bench/ab_engine_quiet.sh ARMS.json TAG:ARM ... > LOG 2>&1 < /dev/null &
# Needs sudo -n.
set -u
D=$(cd "$(dirname "$0")/.." && pwd)
say() { echo "[$(date +%T)] $*"; }
restore() {
  say "starting the watchdog's timer and the gateway's socket again"
  sudo -n systemctl start strata-q3-health.timer
  sudo -n systemctl start strata-gateway-proxy.socket
  say "strata-q3 $(systemctl is-active strata-q3.service), timer $(systemctl is-active strata-q3-health.timer), gateway socket $(systemctl is-active strata-gateway-proxy.socket)"
}
sudo -n true 2>/dev/null || { say "refusing: needs sudo -n"; exit 1; }
trap restore EXIT
say "stopping the watchdog's timer and the gateway"
sudo -n systemctl stop strata-q3-health.timer
sudo -n systemctl stop strata-gateway-proxy.socket strata-gateway-proxy.service
"$D/bench/ab_engine.sh" "$@"
rc=$?
say "ab_engine.sh exit $rc"
exit $rc
