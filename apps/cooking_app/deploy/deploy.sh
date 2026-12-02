#!/usr/bin/env sh
# Build the web version of the app and copy it to the team server. Run from the repository root after
# `git lfs pull --include="apps/cooking_app/assets/feed/*"` and `npm ci` in apps/cooking_app.
# usage: SSH_KEY=~/.ssh/k15e109.pem DEPLOY_USER=ubuntu sh apps/cooking_app/deploy/deploy.sh
# The key is read from your own file; nothing is printed or stored.
set -eu
HOST="${DEPLOY_HOST:-k15e109.p.ssafy.io}"
USER_="${DEPLOY_USER:?set DEPLOY_USER}"
KEY="${SSH_KEY:?set SSH_KEY to your private key file}"
DEST="${DEPLOY_DIR:-/var/www/cooking_app}"
SRC="apps/cooking_app"
# refuse to bundle LFS pointer files instead of the real clips
if head -c 40 "$SRC/assets/feed/"*.mp4 | grep -q "git-lfs"; then echo "feed clips are LFS pointers: run git lfs pull first" >&2; exit 1; fi
# web export with base URL /app (app.json experiments.baseUrl)
(cd "$SRC" && npx expo export --platform web --output-dir dist)
STAGE="$SRC/dist"
ssh -i "$KEY" "$USER_@$HOST" "sudo mkdir -p '$DEST.new' && sudo chown \$(id -u) '$DEST.new'"
tar -C "$STAGE" -cf - . | ssh -i "$KEY" "$USER_@$HOST" "tar -C '$DEST.new' -xf -"
# swap in one step so phones never load a half-copied app; keep the previous version as .old
ssh -i "$KEY" "$USER_@$HOST" "sudo rm -rf '$DEST.old'; [ -d '$DEST' ] && sudo mv '$DEST' '$DEST.old'; sudo mv '$DEST.new' '$DEST' && sudo chmod -R a+rX '$DEST'"
echo "deployed to https://$HOST/app/"
