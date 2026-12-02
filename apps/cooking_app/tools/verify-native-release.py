"""Reject a source snapshot or APK that silently drops the local progress service."""
import argparse
import json
from pathlib import Path
import subprocess
import zipfile

SERVICE = "expo.modules.splitkeepalive.SplitKeepAliveService"
MODULE = "expo.modules.splitkeepalive.SplitKeepAliveModule"
PERMISSIONS = ("android.permission.FOREGROUND_SERVICE", "android.permission.FOREGROUND_SERVICE_DATA_SYNC", "android.permission.POST_NOTIFICATIONS")

def check_source(source):
    source = Path(source).resolve()
    native = source / "modules/split-keepalive/android"
    required = [native / "build.gradle", native / "src/main/AndroidManifest.xml",
                native / "src/main/java/expo/modules/splitkeepalive/SplitKeepAliveModule.kt",
                native / "src/main/java/expo/modules/splitkeepalive/SplitKeepAliveService.kt",
                native / "src/main/res/layout/split_notice_small.xml", native / "src/main/res/layout/split_notice_big.xml"]
    missing = [str(path.relative_to(source)) for path in required if not path.is_file()]
    if missing:
        raise ValueError("Local Android module was omitted: " + ", ".join(missing))
    config = json.loads((source / "modules/split-keepalive/expo-module.config.json").read_text("utf8"))
    if MODULE not in config.get("android", {}).get("modules", []):
        raise ValueError("SplitKeepAliveModule is not declared for Android")
    return {"source_module_files": len(required)}

def check_apk(apk, aapt, expected_package="com.robotable.cooking", source=None):
    apk = Path(apk).resolve()
    def run(*args):
        return subprocess.check_output([str(aapt), *args], encoding="utf8", errors="replace")
    manifest = run("dump", "xmltree", str(apk), "AndroidManifest.xml")
    if f'"{SERVICE}"' not in manifest:
        raise ValueError("APK manifest is missing SplitKeepAliveService")
    for permission in PERMISSIONS:
        if f'"{permission}"' not in manifest:
            raise ValueError("APK manifest is missing " + permission)
    badging = run("dump", "badging", str(apk))
    if f"package: name='{expected_package}'" not in badging:
        raise ValueError("APK package does not match the release destination")
    with zipfile.ZipFile(apk) as archive:
        if any(b"NOTICE_NATIVE_SMOKE_821" in archive.read(name) for name in archive.namelist() if name.endswith("index.android.bundle")):
            raise ValueError("Internal notification smoke entry must never be published")
        found = any(("L" + SERVICE.replace(".", "/") + ";").encode() in archive.read(name)
                    for name in archive.namelist() if name.startswith("classes") and name.endswith(".dex"))
        native_wait = any(b"waitForUpdate\x00" in archive.read(name)
                          for name in archive.namelist() if name.startswith("classes") and name.endswith(".dex"))
    if not found:
        raise ValueError("APK declares the progress service but its DEX code is missing")
    if not native_wait:
        raise ValueError("APK is missing the Android waitForUpdate API for background polling")
    result = {"package": expected_package, "manifest_service": SERVICE, "dex_service": True, "native_wait": True, "permissions": len(PERMISSIONS)}
    if source:
        source = Path(source).resolve()
        expo = subprocess.check_output(["node", "--print", "require.resolve('expo/package.json')"], cwd=source, text=True).strip()
        generated = Path(expo).parent / "android/build/generated/expo/src/main/java/expo/modules/ExpoModulesPackageList.kt"
        if not generated.is_file() or MODULE not in generated.read_text("utf8"):
            raise ValueError("Generated Expo module registry is missing SplitKeepAliveModule")
        mapping = source / "android/app/build/outputs/mapping/release/mapping.txt"
        if not mapping.is_file() or MODULE + " -> " not in mapping.read_text("utf8"):
            raise ValueError("R8 output is missing the native module; inspect registration before release")
        result["expo_registration"] = True
        result["r8_module"] = True
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--aapt", type=Path)
    parser.add_argument("--expected-package", default="com.robotable.cooking")
    args = parser.parse_args()
    if not args.source and not args.apk:
        parser.error("--source or --apk is required")
    if args.apk and not args.aapt:
        parser.error("--aapt is required with --apk")
    try:
        result = check_source(args.source) if args.source else {}
        if args.apk:
            result.update(check_apk(args.apk, args.aapt, args.expected_package, args.source))
    except (ValueError, OSError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        parser.exit(1, "RELEASE BLOCKED: " + str(error) + "\n")
    print(json.dumps(result))

if __name__ == "__main__":
    main()
