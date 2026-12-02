#!/usr/bin/env sh
# Local end-to-end check: real login service (services/auth-service) tokens against this service's prod-jwt profile.
# Builds the login service's jar from the given checkout without changing it, then runs AuthServiceEndToEndTest.
# Everything is local: throwaway RSA keys and PostgreSQL 16, a loopback fake Kakao, no server or real keys.
#
#   scripts/auth_service_e2e.sh [path/to/services/auth-service]   (default: ../auth-service next to this service)
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
auth=$(cd "${1:-$here/../auth-service}" && pwd)
[ -x "$auth/mvnw" ] || { echo "auth-service checkout not found: $auth" >&2; exit 2; }

(cd "$auth" && ./mvnw -q package -DskipTests)
jar=$(ls "$auth"/target/auth-service-*.jar | grep -v '\.original$' | head -n 1)
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) jar=$(cygpath -w "$jar") ;; esac
echo "auth-service $(git -C "$auth" rev-parse --short HEAD 2>/dev/null || echo '?') jar: $jar"

cd "$here"
./mvnw -q test -Dtest=AuthServiceEndToEndTest "-Dauth.service.jar=$jar"
cat target/surefire-reports/com.robotable.service.AuthServiceEndToEndTest.txt
