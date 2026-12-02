"""Capture the task-owned Android emulator; no production account or model calls."""
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8")
adb = Path(os.environ["TEMP"]) / "robotable-apk-20261111/sdk/platform-tools/adb.exe"
device = "emulator-5580"
label = sys.argv[1]
if not label.replace("-", "").replace("_", "").isalnum():
    raise ValueError("Use a simple capture label")
out = Path(__file__).parent
def run(*args):
    return subprocess.check_output([str(adb), "-s", device, *args], timeout=45)
if len(sys.argv) == 4:
    run("shell", "input", "tap", str(int(sys.argv[2])), str(int(sys.argv[3])))
if "--screen" in sys.argv:
    (out / f"{label}.png").write_bytes(run("exec-out", "screencap", "-p"))
    print("Screenshot only; UI hierarchy not queried")
    sys.exit(0)
remote = f"/sdcard/robotable-qa-{label}.xml"
dump = run("shell", "uiautomator", "dump", remote)
if b"UI hierchary dumped" not in dump and b"UI hierarchy dumped" not in dump:
    (out / f"{label}.png").write_bytes(run("exec-out", "screencap", "-p"))
    raise RuntimeError("Fresh UI dump failed; screenshot retained, no stale XML reused")
xml = run("shell", "cat", remote)
(out / f"{label}.xml").write_bytes(xml)
(out / f"{label}.png").write_bytes(run("exec-out", "screencap", "-p"))
for node in ET.fromstring(xml).iter("node"):
    a = node.attrib
    text = a.get("text") or a.get("content-desc")
    if text:
        print(f"{a.get('bounds')} clickable={a.get('clickable')} {text}")
