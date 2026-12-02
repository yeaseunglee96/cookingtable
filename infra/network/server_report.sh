#!/usr/bin/env bash
# S15P31E109-190: weekly read-only report of the team server (SSAFY asks for a weekly usage check).
#   K15_KEY=/path/to/K15E109T.pem bash infra/network/server_report.sh
# Changes nothing on the server. Prints usage (disk, data transfer), updates, services, SSH blocking,
# certificate, Nginx errors and any port that listens on a public address besides 22/80/443.
# S15P31E109-336 (2026-10-30): also the three Spring services (state, restarts, errors in 24 h), the daily DB backup
# (last run and which robotable_* databases it covered) and memory.
# S15P31E109-361 (2026-10-30): security updates, the off-server backup copy and weekly restore drill (-339), every
# fail2ban jail and 429s (-347), whether each config/page in this repository is what the server actually runs, and on the
# Windows PC that pulls backups, its last pull. Prints a summary and exits 1 when any line says WARNING.
# S15P31E109-415 (2026-11-05, OWASP A09): security events of the last 24 h from the Nginx log (refused logins, rate
# limits, scanner probes and the addresses behind them) and who fail2ban banned for scanning.
set -u
HOST=${HOST:-k15e109.p.ssafy.io}
KEY=${K15_KEY:-}
[ -n "$KEY" ] && [ -f "$KEY" ] || { echo "set K15_KEY to the server key file (it is never stored in the repository)"; exit 2; }

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
# repository file -> server path. Only files the server should run unchanged; certbot edits sites-available/default,
# so that one is left out. Paths have no spaces. Lines that are only a comment (#...) or blank are ignored on both
# sides, so a note added in the repository alone is not a difference; for HTML nothing is ignored. Windows line endings
# (a checkout with core.autocrlf) are not a difference either.
MAP="
infra/network/server/nginx/snippets/k15e109-api.conf /etc/nginx/snippets/k15e109-api.conf
infra/network/server/nginx/snippets/k15e109-proxy-headers.conf /etc/nginx/snippets/k15e109-proxy-headers.conf
infra/network/server/nginx/snippets/k15e109-security-headers.conf /etc/nginx/snippets/k15e109-security-headers.conf
infra/network/server/nginx/snippets/k15e109-web.conf /etc/nginx/snippets/k15e109-web.conf
infra/network/server/nginx/conf.d/k15e109-hardening.conf /etc/nginx/conf.d/k15e109-hardening.conf
infra/network/server/nginx/conf.d/k15e109-limits.conf /etc/nginx/conf.d/k15e109-limits.conf
infra/network/server/nginx/snippets/k15e109-cooking-app.conf /etc/nginx/snippets/k15e109-cooking-app.conf
infra/network/server/nginx/snippets/k15e109-site-csp.conf /etc/nginx/snippets/k15e109-site-csp.conf
infra/network/server/nginx/snippets/k15e109-app-csp.conf /etc/nginx/snippets/k15e109-app-csp.conf
infra/network/server/nginx/snippets/k15e109-deny.conf /etc/nginx/snippets/k15e109-deny.conf
infra/network/server/ssh/sshd_config.d/60-k15e109-hardening.conf /etc/ssh/sshd_config.d/60-k15e109-hardening.conf
infra/network/server/sysctl/99-k15e109-network.conf /etc/sysctl.d/99-k15e109-network.conf
infra/network/server/fail2ban/jail.d/k15e109-sshd.local /etc/fail2ban/jail.d/k15e109-sshd.local
infra/network/server/fail2ban/jail.d/k15e109-nginx-auth.local /etc/fail2ban/jail.d/k15e109-nginx-auth.local
infra/network/server/fail2ban/jail.d/k15e109-scan.local /etc/fail2ban/jail.d/k15e109-scan.local
infra/network/server/fail2ban/filter.d/k15e109-scan.conf /etc/fail2ban/filter.d/k15e109-scan.conf
infra/network/server/backup/k15e109-db-backup /usr/local/sbin/k15e109-db-backup
infra/network/server/backup/k15e109-db-restore-drill /usr/local/sbin/k15e109-db-restore-drill
infra/network/server/backup/k15e109-db-backup.service /etc/systemd/system/k15e109-db-backup.service
infra/network/server/backup/k15e109-db-restore-drill.service /etc/systemd/system/k15e109-db-restore-drill.service
infra/network/server/backup/k15e109-db-restore-drill.timer /etc/systemd/system/k15e109-db-restore-drill.timer
infra/network/server/www/legal/privacy.html /var/www/legal/privacy.html
infra/network/server/www/legal/terms.html /var/www/legal/terms.html
"
# what counts: everything but comment-only and blank lines (HTML pages are compared as they are)
body() { tr -d '\r' | case "$1" in *.html) cat ;; *) grep -vE '^[[:space:]]*(#|$)' ;; esac; }
# "md5:server-path" words for the remote side; a file missing here is reported, not compared
EXPECT=""
while read -r rel dst; do
  [ -n "$rel" ] || continue
  if [ -f "$ROOT/$rel" ]; then EXPECT="$EXPECT $(body < "$ROOT/$rel" "$dst" | md5sum | cut -c1-32):$dst"; else EXPECT="$EXPECT missing:$dst"; fi
done <<< "$MAP"

OUT=$(mktemp)
ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=15 "ubuntu@$HOST" "bash -s -- $EXPECT" <<'REMOTE' | tee "$OUT"

section() { printf '\n== %s\n' "$1"; }
echo "report time (UTC): $(date -u '+%Y-%m-%d %H:%M')   host: $(hostname)   up since: $(uptime -s)"

section "Disk and memory"
df -h / | awk 'NR==2 {print "  disk used " $3 " of " $2 " (" $5 "), free " $4}'
free -m | awk '/^Mem:/ {print "  memory used " $3 " MB of " $2 " MB, available " $7 " MB"}'

section "Data transfer (vnstat, kept across reboots)"
if command -v vnstat >/dev/null; then
  echo "  monthly:"; vnstat -m 2>&1 | grep -vE '^\s*$' | tail -6 | sed 's/^/    /'
  echo "  last 7 days:"; vnstat -d 7 2>&1 | grep -vE '^\s*$' | tail -9 | sed 's/^/    /'
else echo "  vnstat not installed"; fi
awk '/ens5/ {printf "  since boot: received %.2f GB, sent %.2f GB\n", $2/1e9, $10/1e9}' /proc/net/dev

section "Updates"
echo "  upgradable packages: $(apt list --upgradable 2>/dev/null | grep -c upgradable)"
sec=$(apt list --upgradable 2>/dev/null | grep -c -- '-security')
[ "$sec" -gt 0 ] && echo "  WARNING security updates waiting: $sec" || echo "  ok: no security update waiting"
[ -f /var/run/reboot-required ] && echo "  reboot required (agree on a time with the DB owner first)" || echo "  no reboot required"

section "Services"
for s in nginx postgresql fail2ban vnstat certbot.timer; do printf '  %-14s %s\n' "$s" "$(systemctl is-active "$s" 2>/dev/null)"; done

section "Team services (127.0.0.1 only, behind Nginx)"
for s in robotable-request robotable-app robotable-auth; do
  st=$(systemctl is-active "$s" 2>/dev/null); rs=$(systemctl show "$s" -p NRestarts --value 2>/dev/null)
  er=$(sudo journalctl -u "$s" --since -24h -p err -q --no-pager 2>/dev/null | wc -l)
  printf '  %-18s %-8s restarts %-3s error lines (24 h) %s
' "$s" "$st" "${rs:-?}" "$er"
done

section "DB backup (k15e109-db-backup, daily)"
last=$(systemctl show k15e109-db-backup.service -p ExecMainExitTimestamp --value 2>/dev/null)
code=$(systemctl show k15e109-db-backup.service -p ExecMainStatus --value 2>/dev/null)
echo "  last run: ${last:-never}   exit status: ${code:-?}   next: $(systemctl show k15e109-db-backup.timer -p NextElapseUSecRealtime --value 2>/dev/null)"
dbs=$(sudo -u postgres psql -XAtq -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname LIKE 'robotable_%' ORDER BY 1" 2>/dev/null)
for db in $dbs; do
  sudo journalctl -u k15e109-db-backup.service --since -36h -q --no-pager 2>/dev/null | grep -q "ok $db "     && echo "  ok      $db backed up in the last 36 h" || echo "  WARNING $db has no successful backup in the last 36 h"
done
echo "  on this disk: $(sudo du -sh /var/backups/k15e109-db 2>/dev/null | cut -f1) in /var/backups/k15e109-db"
# off-server copy (-339): the encrypted file the PC pulls must be from the last 36 h
newest=$(sudo find /var/backups/k15e109-db-offsite -name '*.tar.age' -mmin -2160 2>/dev/null | sort | tail -1)
[ -n "$newest" ] && echo "  ok      encrypted copy for the PC: $(basename "$newest")" || echo "  WARNING no encrypted copy for the PC in the last 36 h (/var/backups/k15e109-db-offsite)"
dl=$(systemctl show k15e109-db-restore-drill.service -p ExecMainExitTimestamp --value 2>/dev/null)
dc=$(systemctl show k15e109-db-restore-drill.service -p ExecMainStatus --value 2>/dev/null)
dn=$(systemctl show k15e109-db-restore-drill.timer -p NextElapseUSecRealtime --value 2>/dev/null)
if [ -z "$dl" ]; then echo "  restore drill: not run yet, next $dn"
elif [ "$dc" = 0 ]; then echo "  ok      restore drill passed $dl, next $dn"
else echo "  WARNING restore drill failed ($dc) $dl — sudo journalctl -u k15e109-db-restore-drill"; fi

section "Blocking (fail2ban, every jail)"
jails=$(sudo fail2ban-client status 2>/dev/null | sed -n 's/.*Jail list:[[:space:]]*//p' | tr ',' ' ')
[ -n "$jails" ] || echo "  WARNING fail2ban has no jail"
for j in $jails; do
  printf '  %-16s %s\n' "$j" "$(sudo fail2ban-client status "$j" 2>/dev/null | grep -E 'Currently failed|Total failed|Currently banned|Total banned' | sed 's/^[ |`-]*//' | tr -s ' \t' ' ' | paste -sd',' -)"
done

section "Certificate"
sudo certbot certificates 2>/dev/null | grep -E 'Expiry Date' | sed 's/^ */  /'

section "Nginx today"
today=$(date '+%d/%b/%Y')
log=/var/log/nginx/access.log
if sudo test -f "$log"; then
  total=$(sudo grep -c "$today" "$log"); errs=$(sudo grep "$today" "$log" | awk '$9 ~ /^5/' | wc -l)
  lim=$(sudo grep "$today" "$log" | awk '$9 == 429' | wc -l)
  echo "  requests $total, 5xx responses $errs, 429 (rate limit) $lim"
  echo "  top paths:"; sudo grep "$today" "$log" | awk '{print $7}' | cut -d'?' -f1 | sort | uniq -c | sort -rn | head -5 | sed 's/^/    /'
fi

section "Security events, last 24 h (Nginx access log)"
# combined log: $1 address, $4 [time, $7 path, $9 status. access.log and access.log.1 cover at least the last day.
since=$(date -u -d '24 hours ago' '+%s')
ev=$(sudo cat /var/log/nginx/access.log.1 /var/log/nginx/access.log 2>/dev/null | awk -v s="$since" '
  BEGIN { split("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec", m, " "); for (i = 1; i <= 12; i++) mon[m[i]] = i }
  { split(substr($4, 2), d, "[/:]"); t = mktime(d[3] " " mon[d[2]] " " d[1] " " d[4] " " d[5] " " d[6]); if (t >= s) print }')
for c in 401 403 429 444; do printf '  %s %s' "$c" "$(awk -v c="$c" '$9 == c' <<< "$ev" | wc -l)"; done; echo "   (401 login needed, 403 refused, 429 rate limit, 444 dropped)"
scan=$(grep -E '"[A-Z]+ /([^" ]*/)?(\.env|\.git/|\.aws/|\.ssh/|wp-login|wp-admin|xmlrpc|phpmyadmin|phpinfo|[^" /]+\.php)' <<< "$ev")
echo "  scanner probes $(printf '%s' "$scan" | grep -c .) from $(printf '%s' "$scan" | awk 'NF {print $1}' | sort -u | grep -c .) addresses; most:"
printf '%s' "$scan" | awk 'NF {print $1}' | sort | uniq -c | sort -rn | head -3 | sed 's/^/    /'
if sudo fail2ban-client status k15e109-scan >/dev/null 2>&1; then
  echo "  k15e109-scan jail: $(sudo fail2ban-client status k15e109-scan | grep -E 'Currently banned|Total banned' | sed 's/^[ |`-]*//' | paste -sd',' -)"
else echo "  WARNING fail2ban jail k15e109-scan is not running (scanners are not banned)"; fi

section "Public listening ports (TCP 22, 80, 443 expected; UDP 68 is the DHCP client)"
sudo ss -tulnH | awk '{print $5}' | grep -vE '^(127\.|\[::1\]|\[?::ffff:127\.)' | sed -E 's/.*[:.]([0-9]+)$/\1/' | sort -un | tr '\n' ' ' | sed 's/^/  /'; echo
extra=$(sudo ss -tlnH | awk '{print $4}' | grep -vE '^(127\.|\[::1\]|\[?::ffff:127\.)' | sed -E 's/.*:([0-9]+)$/\1/' | sort -un | grep -vxE '22|80|443')
[ -n "$extra" ] && echo "  WARNING: TCP ports listening on a public address: $extra (check UFW and who started them)" || echo "  ok: no extra public TCP port"

section "UFW"
sudo ufw status | sed -n '/^To/,$p' | sed 's/^/  /'

section "Repository copy = what the server runs (md5)"
body() { tr -d '\r' | case "$1" in *.html) cat ;; *) grep -vE '^[[:space:]]*(#|$)' ;; esac; }
for pair in "$@"; do
  want=${pair%%:*}; f=${pair#*:}
  if [ "$want" = missing ]; then echo "  WARNING $f: not in this checkout (sparse or moved?)"; continue; fi
  have=$(sudo cat "$f" 2>/dev/null | body "$f" | md5sum | cut -c1-32)
  if ! sudo test -f "$f"; then echo "  WARNING $f: not on the server"
  elif [ "$have" = "$want" ]; then echo "  ok      $f"
  else echo "  WARNING $f: differs from the repository (someone changed one side; compare before editing)"; fi
done
REMOTE

# the Windows PC that keeps the off-server copy (-339); skipped elsewhere
if command -v powershell.exe >/dev/null 2>&1; then
  printf '\n== Backup pull on this PC\n' | tee -a "$OUT"
  info=$(powershell.exe -NoProfile -Command "\$i = Get-ScheduledTaskInfo -TaskName k15e109-backup-pull -ErrorAction SilentlyContinue; if (\$i) { '{0:yyyy-MM-dd HH:mm} {1}' -f \$i.LastRunTime, \$i.LastTaskResult }" 2>/dev/null | tr -d '\r')
  if [ -z "$info" ]; then echo "  (no k15e109-backup-pull task on this PC)" | tee -a "$OUT"
  elif [ "${info##* }" = 0 ]; then echo "  ok      last pull ${info% *}" | tee -a "$OUT"
  else echo "  WARNING last pull ${info% *} ended with ${info##* }" | tee -a "$OUT"; fi
fi

n=$(grep -c WARNING "$OUT")
printf '\n== Summary: %s warning(s)\n' "$n"
grep WARNING "$OUT" | sed 's/^ */  /'
rm -f "$OUT"
[ "$n" -eq 0 ]
