#!/usr/bin/env bash
# S15P31E109-190: check the team server's network from outside (any PC with bash and curl; no SSH, no key).
#   bash infra/network/check_network.sh            # expects the API to be deployed: /api/healthz must return 200
#   bash infra/network/check_network.sh --no-api   # before the API exists: /api/healthz 502 is accepted
# Exit status 0 when every required check passes.
# S15P31E109-336 (2026-10-30): the first page now sends visitors to the app (/ -> 302 /app/), and the login
# service (/api/auth/) and app service (/api/app/) run behind Nginx, so those are checked as well.
set -u
HOST=${HOST:-k15e109.p.ssafy.io}
IP=${IP:-13.209.14.22}
EXPECT_API=1
[ "${1:-}" = "--no-api" ] && EXPECT_API=0
fails=0
ok()   { printf '  [ok]   %s\n' "$1"; }
bad()  { printf '  [FAIL] %s\n' "$1"; fails=$((fails + 1)); }
note() { printf '  [info] %s\n' "$1"; }
port_open() { timeout 6 bash -c "echo > /dev/tcp/$1/$2" 2>/dev/null; }
status() { curl -4 -s -m 10 -o /dev/null -w '%{http_code}' "https://$HOST$1"; }

echo "== HTTPS ($HOST)"
code=$(curl -4 -s -m 10 -o /dev/null -w '%{http_code} %{ssl_verify_result} %{redirect_url}' "https://$HOST/")
[ "$code" = "302 0 https://$HOST/app/" ] && ok "https / -> 302 to /app/, certificate valid" || bad "https / -> '$code' (want '302 0 https://$HOST/app/')"
code=$(status /app/)
[ "$code" = "200" ] && ok "/app/ -> 200 (cooking app)" || bad "/app/ -> $code"
code=$(status /legal/privacy)
[ "$code" = "200" ] && ok "/legal/privacy -> 200" || bad "/legal/privacy -> $code"
# S15P31E109-415: hidden paths and dump/script extensions answer 404 (snippets/k15e109-deny.conf), not the app's first
# screen. These two names are not in the fail2ban scan filter, so running this check never bans the PC running it.
for p in /app/.k15e109-check /app/k15e109-check.bak; do
  code=$(status "$p"); [ "$code" = "404" ] && ok "$p -> 404 (hidden or dump file refused)" || bad "$p -> $code (want 404)"
done
expiry=$(curl -4 -sv -m 10 -o /dev/null "https://$HOST/" 2>&1 | sed -n 's/^\*  *expire date: //p' | head -1)
if [ -z "$expiry" ] && command -v openssl >/dev/null; then  # Windows curl (Schannel) does not print the date
  expiry=$(echo | timeout 10 openssl s_client -connect "$IP:443" -servername "$HOST" 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | sed 's/^notAfter=//')
fi
if [ -n "$expiry" ]; then
  days=$(( ( $(date -d "$expiry" +%s) - $(date +%s) ) / 86400 ))
  [ "$days" -ge 14 ] && ok "certificate expires in $days days ($expiry)" || bad "certificate expires in $days days; check certbot renewal"
else
  note "certificate expiry not shown by this curl"
fi

echo "== HTTP"
out=$(curl -4 -s -m 10 -o /dev/null -w '%{http_code} %{redirect_url}' "http://$HOST/")
[ "$out" = "301 https://$HOST/" ] && ok "http -> 301 to https" || bad "http -> '$out'"
out=$(curl -4 -s -m 8 -o /dev/null -w '%{http_code}' "http://$IP/")
[ "$out" = "000" ] && ok "request by IP is dropped (444)" || bad "request by IP -> '$out' (want connection closed)"

echo "== Security headers (/app/)"
headers=$(curl -4 -sI -m 10 "https://$HOST/app/")
for h in 'Strict-Transport-Security' 'X-Content-Type-Options: nosniff' 'X-Frame-Options: SAMEORIGIN' 'Referrer-Policy' 'Content-Security-Policy'; do
  printf '%s' "$headers" | grep -qi "^$h" && ok "$h" || bad "missing header $h"
done
printf '%s' "$headers" | grep -qiE '^Server: nginx/[0-9]' && bad "Nginx version is visible" || ok "Nginx version hidden"

echo "== API"
code=$(status /api/healthz)
if [ "$code" = "200" ]; then ok "/api/healthz -> 200 (request-service)"
elif [ "$EXPECT_API" = 0 ] && [ "$code" = "502" ]; then note "/api/healthz -> 502 (API not deployed yet; accepted with --no-api)"
else bad "/api/healthz -> $code"; fi
if [ "$EXPECT_API" = 1 ]; then
  body=$(curl -4 -s -m 10 "https://$HOST/api/auth/healthz")
  printf '%s' "$body" | grep -q '"status":"ok"' && ok "/api/auth/healthz -> ok (login service, DB and signing key)" || bad "/api/auth/healthz -> '$body'"
  code=$(status /api/auth/.well-known/jwks.json)
  [ "$code" = "200" ] && ok "login public keys (JWKS) -> 200" || bad "JWKS -> $code"
  # app-service has no health path; without a token it must answer 401 (502 would mean it is down)
  code=$(status /api/app/v1/me)
  [ "$code" = "401" ] && ok "/api/app/v1/me without login -> 401 (app-service up, login required)" || bad "/api/app/v1/me without login -> $code (want 401)"
fi

echo "== Ports from outside"
for p in 22 80 443; do port_open "$IP" "$p" && ok "port $p reachable" || bad "port $p not reachable"; done
# PostgreSQL and the three Spring services listen on 127.0.0.1 only
for p in 5432 8000 8010 8020; do port_open "$IP" "$p" && bad "port $p is reachable from outside (must stay closed)" || ok "port $p closed from outside"; done

echo
[ "$fails" -eq 0 ] && echo "all checks passed" || echo "$fails check(s) failed"
exit $(( fails > 0 ))
