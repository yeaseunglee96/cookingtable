#!/bin/sh
# S15P31E109-284: 로그인 토큰 서명 키를 서버에서 만듭니다. 개인키는 서버 밖으로 나가지 않습니다.
#   sudo sh make-signing-key.sh            → /etc/robotable-auth/keys/signing-YYYYMMDD-HHMMSS.pem
# 출력은 경로와 공개 정보(kid 계산용 지문)뿐이고, 개인키 내용은 화면에 찍지 않습니다.
# 이미 있는 파일은 덮어쓰지 않습니다. 새 키로 바꾸는 순서는 README "서명 키 바꾸기"를 봅니다.
set -eu
DIR="${AUTH_KEY_DIR:-/etc/robotable-auth/keys}"
GROUP="${AUTH_KEY_GROUP:-robotable-auth}"
umask 077
install -d -o root -g "$GROUP" -m 750 "$DIR"
OUT="$DIR/signing-$(date -u +%Y%m%d-%H%M%S).pem"
[ -e "$OUT" ] && { echo "exists: $OUT" >&2; exit 1; }
TMP=$(mktemp "$DIR/.new-key.XXXXXX")
trap 'rm -f "$TMP"' EXIT
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$TMP" 2>/dev/null
# the service reads PKCS#8 ("BEGIN PRIVATE KEY"); refuse anything else before it is put in place
head -1 "$TMP" | grep -qx -- '-----BEGIN PRIVATE KEY-----' || { echo "unexpected key format" >&2; exit 1; }
chown root:"$GROUP" "$TMP" && chmod 640 "$TMP"
mv "$TMP" "$OUT"
trap - EXIT
echo "key: $OUT"
echo "public key sha256: $(openssl pkey -in "$OUT" -pubout -outform DER 2>/dev/null | sha256sum | cut -c1-16)"
echo "next: set AUTH_SIGNING_KEY_FILE=$OUT in /etc/robotable-auth/auth-service.env, then systemctl restart robotable-auth"
