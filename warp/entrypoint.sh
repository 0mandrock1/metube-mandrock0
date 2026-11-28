#!/bin/sh
# Cloudflare WARP as a local SOCKS5 proxy for yt-dlp (wgcf + wireproxy).
# The account lives in /state so restarts reuse it. There is no timed rotation,
# because rotating cuts running downloads. Instead a watchdog re-registers and
# restarts the proxy after three failed checks in a row.
set -eu
mkdir -p /state
cd /state
roll() {
  rm -f wgcf-account.toml wgcf-profile.conf
  wgcf register --accept-tos >/dev/null
  wgcf generate >/dev/null
  printf '\n[Socks5]\nBindAddress = 0.0.0.0:1080\n' >>wgcf-profile.conf
  echo "warp: registered a new account"
}
[ -s wgcf-profile.conf ] || roll
wireproxy --config wgcf-profile.conf &
proxy=$!
fails=0
while sleep "${WARP_CHECK_SECONDS:-120}"; do
  if curl -fsS --max-time 15 -x socks5h://127.0.0.1:1080 https://www.cloudflare.com/cdn-cgi/trace 2>/dev/null | grep -q '^warp=on'; then
    fails=0
    continue
  fi
  fails=$((fails + 1))
  echo "warp: check failed ($fails/3)"
  [ "$fails" -ge 3 ] || continue
  kill "$proxy" 2>/dev/null || true
  wait "$proxy" 2>/dev/null || true
  roll
  wireproxy --config wgcf-profile.conf &
  proxy=$!
  fails=0
done
