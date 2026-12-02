# Builds the Android release APK inside a Linux container (Windows paths are too long for the native C++ build).
# Run from apps/cooking_app (Git Bash). S15P31E109-983 (장효준 11-22 "빌드캐시 지우지 말고 위치 기억했다가 계속 쓸 수 있도록"): the downloads are kept in
# named Docker volumes and reused, so only the first build fetches the Android SDK·NDK, Node, the Gradle distribution and the npm/Gradle packages:
#   tr -d '\r' < tools/build-apk.sh > dist-native/b.sh     # Windows checkouts have CRLF; mounting one file from Git Bash can fail, so copy it next to the output
#   MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/src:ro" -v "$PWD/dist-native:/out" \
#     -v recipick-apk-sdk:/sdk -v recipick-apk-gradle:/root/.gradle -v recipick-apk-npm:/root/.npm -v recipick-apk-opt:/opt/cache \
#     eclipse-temurin:17-jdk bash /out/b.sh
# Without the four -v volume options it still works (CI, another PC): everything is fetched as before. Never prune these volumes to "clean up";
# they are the cache. Run one build at a time (two builds writing the same Gradle/SDK volume at once can corrupt it, and this PC has the memory for one).
# What is reused: Node (/opt/cache/node-v<version>), the Android command-line tools and SDK packages (/sdk, one marker file per version list),
# the Gradle distribution, dependencies and transforms (/root/.gradle), the npm download cache (/root/.npm). What is NOT reused: the work copy /w
# (node_modules, the prebuilt android/ folder, build outputs) is made fresh every time, so no stale native output can leak into a build.
# Output: dist-native/cooking-release.apk (debug-signed; not for the Play Store). Needs network the first time (~15 min), less after.
set -e
export DEBIAN_FRONTEND=noninteractive ANDROID_HOME=/sdk
NODE_V=24.11.1
CMDLINE_V=13114758
SDK_PKGS="platform-tools platforms;android-37.0 platforms;android-36 build-tools;37.0.0 build-tools;36.0.0 ndk;27.1.12297006 cmake;3.22.1"
t0=$(date +%s)
apt-get update -qq && apt-get install -y -qq curl unzip xz-utils git python3 >/dev/null

# Node: one folder per version; a new NODE_V is fetched next to the old one
mkdir -p /opt/cache
NODE_DIR=/opt/cache/node-v$NODE_V-linux-x64
if [ ! -x "$NODE_DIR/bin/node" ]; then
  echo "[cache] Node $NODE_V 받는 중"
  rm -rf "$NODE_DIR" && curl -sSL "https://nodejs.org/dist/v$NODE_V/node-v$NODE_V-linux-x64.tar.xz" | tar -xJ -C /opt/cache
else echo "[cache] Node $NODE_V 재사용"; fi
export PATH=$NODE_DIR/bin:$PATH

# Android command-line tools: replaced only when CMDLINE_V changes (marker file inside the folder)
CMD_MARK=/sdk/cmdline-tools/latest/.recipick-cmdline-$CMDLINE_V
if [ ! -f "$CMD_MARK" ]; then
  echo "[cache] Android 명령줄 도구 $CMDLINE_V 받는 중"
  rm -rf /sdk/cmdline-tools/latest /tmp/cmdline-tools && mkdir -p /sdk/cmdline-tools && cd /tmp \
    && curl -sSLo c.zip "https://dl.google.com/android/repository/commandlinetools-linux-${CMDLINE_V}_latest.zip" && unzip -q -o c.zip \
    && mv cmdline-tools /sdk/cmdline-tools/latest && rm -f c.zip && touch "$CMD_MARK"
else echo "[cache] Android 명령줄 도구 재사용"; fi

# SDK packages: installed again only when the package list changes (or a package folder went missing)
PKG_MARK=/sdk/.recipick-pkgs-$(printf '%s' "$SDK_PKGS" | sha256sum | cut -c1-16)
if [ ! -f "$PKG_MARK" ] || [ ! -d /sdk/ndk/27.1.12297006 ] || [ ! -x /sdk/build-tools/37.0.0/aapt ]; then
  echo "[cache] Android SDK 패키지 받는 중"
  yes | /sdk/cmdline-tools/latest/bin/sdkmanager --licenses >/dev/null
  # shellcheck disable=SC2086 — the list is split on spaces on purpose
  /sdk/cmdline-tools/latest/bin/sdkmanager $SDK_PKGS >/dev/null && touch "$PKG_MARK"
else echo "[cache] Android SDK 패키지 재사용"; fi
t1=$(date +%s)

python3 /src/tools/prepare-native-source.py /src /w
# --prefer-offline: packages already in the npm cache (/root/.npm) are not downloaded again; the lock file still decides the versions
cd /w && npm ci --no-audit --no-fund --loglevel=error --prefer-offline
CI=1 npx expo prebuild --platform android --no-install
cd android && NODE_ENV=production ./gradlew assembleRelease --no-daemon -PreactNativeArchitectures=arm64-v8a -q
python3 /w/tools/verify-native-release.py --source /w --apk /w/android/app/build/outputs/apk/release/app-release.apk --aapt /sdk/build-tools/37.0.0/aapt
cp app/build/outputs/apk/release/app-release.apk /out/cooking-release.apk && ls -la /out
t2=$(date +%s)
echo "[time] 도구 준비 $((t1 - t0))초 · 앱 빌드 $((t2 - t1))초 · 합계 $((t2 - t0))초"
