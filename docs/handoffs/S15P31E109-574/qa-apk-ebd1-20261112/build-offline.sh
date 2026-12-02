#!/bin/sh
set -eu
export PATH=/opt/node-v24.11.1-linux-x64/bin:$PATH
export ANDROID_HOME=/sdk
export EXPO_OFFLINE=1
export CI=1
[ ! -e /out/candidate-ebd1.apk ] || { echo '기존 APK가 있어 중단합니다'; exit 1; }
[ ! -e /w-ebd1 ] || { echo '기존 빌드 작업 디렉터리가 있어 중단합니다'; exit 1; }
mkdir /w-ebd1
cp -a /src/.candidate-ebd1-v2/. /w-ebd1/
cd /w-ebd1
npm ci --offline --no-audit --no-fund --loglevel=error
npx --no-install expo prebuild --platform android --no-install
cd android
NODE_ENV=production ./gradlew assembleRelease --offline --no-daemon -PreactNativeArchitectures=arm64-v8a -q
cp app/build/outputs/apk/release/app-release.apk /out/candidate-ebd1.apk
sha256sum /out/candidate-ebd1.apk
