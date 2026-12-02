"""발표 자료 미러링 자동 연결기 (Windows 전용).

발표 크롬을 '공유 창 자동 선택' 옵션과 원격 디버깅 포트로 띄우고, 2초마다 발표 페이지의
미러링 칸(16장 OBS 칸 = Discord 카메라, 33장 휴대폰 틀 = scrcpy 창)이 비었는지 확인해 다시 연결한다.
새로고침(F5)해도 몇 초 안에 두 칸이 다시 채워진다.

원리: 크롬은 --auto-select-window-capture-source-by-title=PICK 옵션이 있으면 공유 창 목록 없이
제목이 PICK인 창을 바로 고른다. 연결할 창의 제목을 잠깐 PICK으로 바꾸고, 원격 디버깅으로
페이지 안에서 getDisplayMedia를 부른 뒤, 제목을 원래대로 돌린다.

사용: python mirror_keeper.py --deck "C:\\...\\index_merged_v2.html" [--port 9333] [--no-launch]
"""
import argparse, asyncio, ctypes, ctypes.wintypes as wt, glob, json, os, subprocess, sys, time, urllib.request

import websockets

PICK = "__CT_MIRROR_PICK__"
u32 = ctypes.windll.user32
u32.SetWindowTextW.argtypes = [wt.HWND, wt.LPCWSTR]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---------- 창 찾기 ----------
def windows():
    out = []
    psapi = ctypes.windll.kernel32

    def cb(h, _):
        if not u32.IsWindowVisible(h):
            return True
        n = u32.GetWindowTextLengthW(h)
        if not n:
            return True
        b = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(h, b, n + 1)
        pid = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        exe = ""
        hp = psapi.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if hp:
            sz = wt.DWORD(1024)
            eb = ctypes.create_unicode_buffer(1024)
            if psapi.QueryFullProcessImageNameW(hp, 0, eb, ctypes.byref(sz)):
                exe = os.path.basename(eb.value).lower()
            psapi.CloseHandle(hp)
        r = wt.RECT()
        u32.GetWindowRect(h, ctypes.byref(r))
        out.append({"hwnd": h, "title": b.value, "exe": exe, "area": (r.right - r.left) * (r.bottom - r.top),
                    "iconic": bool(u32.IsIconic(h))})
        return True

    u32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
    return out


def find_target(slot):
    ws = windows()
    if slot == "obs":  # Discord 통화 창(가장 큰 Discord 창)
        c = [w for w in ws if w["exe"] == "discord.exe"]
    else:  # scrcpy 휴대폰 창
        c = [w for w in ws if w["title"] == "CTMIRROR" or w["exe"] == "scrcpy.exe"]
    c.sort(key=lambda w: w["area"], reverse=True)
    return c[0] if c else None


# ---------- 프로그램 띄우기 ----------
def find_scrcpy():
    p = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Genymobile.scrcpy*\scrcpy-win64-*\scrcpy.exe"))
    if p:
        return sorted(p)[-1]
    from shutil import which
    return which("scrcpy")


def adb_device():
    sc = find_scrcpy()
    adb = os.path.join(os.path.dirname(sc), "adb.exe") if sc else "adb"
    try:
        out = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=10).stdout
        return any(l.strip().endswith("\tdevice") for l in out.splitlines()[1:])
    except Exception:
        return False


def ensure_scrcpy():
    if find_target("phone"):
        return
    sc = find_scrcpy()
    if not sc:
        log("scrcpy가 없음: winget install Genymobile.scrcpy")
        return
    if not adb_device():
        log("휴대폰이 USB(디버깅 허용)로 연결되지 않음 - 연결되면 자동으로 띄움")
        return
    subprocess.Popen([sc, "--window-title=CTMIRROR", "--window-borderless", "--no-audio", "--stay-awake"],
                     creationflags=0x08000000)
    log("scrcpy(CTMIRROR) 실행")


def discord_flag_check():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-c",
                              "(Get-CimInstance Win32_Process -Filter \"Name='Discord.exe'\").CommandLine -join '|'"],
                             capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return
    if not out.strip():
        log("Discord가 꺼져 있음 - start_discord_presentation.bat 으로 켜기 권장")
    elif "CalculateNativeWinOcclusion" not in out:
        log("주의: Discord가 '가려져도 그리기' 옵션 없이 실행됨 -> 발표 창 전체화면 시 카메라가 회색이 됨."
            " 통화 전에 start_discord_presentation.bat 실행")


def find_chrome():
    for p in (r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
              r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
              r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"):
        p = os.path.expandvars(p)
        if os.path.exists(p):
            return p
    raise SystemExit("크롬을 찾지 못함")


def launch_chrome(deck, port):
    prof = os.path.join(os.environ["TEMP"], "cookingtable_deck_keeper")
    url = "file:///" + os.path.abspath(deck).replace("\\", "/")
    subprocess.Popen([find_chrome(), "--user-data-dir=" + prof, "--remote-debugging-port=%d" % port,
                      "--remote-allow-origins=*", "--no-first-run", "--no-default-browser-check",
                      "--auto-select-window-capture-source-by-title=" + PICK, url])
    log("발표 크롬 실행:", url)


# ---------- 크롬 원격 디버깅 ----------
STATE_JS = """(() => { const m = window.__mirror; if (!m) return null;
  const ok = s => !!(s && s.getVideoTracks().some(t => t.readyState === 'live'));
  return { obs: ok(m.streams.obs), phone: ok(m.streams.phone) }; })()"""

CONNECT_JS = """(async (slot) => { const m = window.__mirror;
  const st = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 30, cursor: 'never' }, audio: false, selfBrowserSurface: 'exclude' });
  if (m.streams[slot]) m.streams[slot].getTracks().forEach(t => t.stop());
  m.streams[slot] = st;
  st.getVideoTracks()[0].addEventListener('ended', () => { if (m.streams[slot] === st) { m.streams[slot] = null; m.paintMirrors(); } });
  m.paintMirrors();
  return st.getVideoTracks()[0].label; })"""


class Page:
    def __init__(self, port, deck_name):
        self.port, self.deck_name, self.ws, self.n = port, deck_name, None, 0

    async def open(self):
        tabs = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json" % self.port, timeout=3))
        page = next((t for t in tabs if t["type"] == "page" and self.deck_name in t["url"]), None)
        if not page:
            raise RuntimeError("발표 탭 없음")
        self.ws = await websockets.connect(page["webSocketDebuggerUrl"], max_size=None)

    async def eval(self, expr):
        self.n += 1
        await self.ws.send(json.dumps({"id": self.n, "method": "Runtime.evaluate", "params": {
            "expression": expr, "awaitPromise": True, "userGesture": True, "returnByValue": True}}))
        while True:
            m = json.loads(await asyncio.wait_for(self.ws.recv(), 15))
            if m.get("id") == self.n:
                r = m.get("result", {})
                if "exceptionDetails" in r:
                    raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", "JS 오류"))
                return r.get("result", {}).get("value")


async def connect_slot(page, slot):
    t = find_target(slot)
    if not t:
        return False
    if t["iconic"]:
        u32.ShowWindow(t["hwnd"], 4)  # 최소화된 창은 화면이 멈추므로 비활성 복원
    old = t["title"]
    u32.SetWindowTextW(t["hwnd"], PICK)
    try:
        await asyncio.sleep(0.3)
        label = await page.eval("(%s)(%s)" % (CONNECT_JS, json.dumps(slot)))
        log("연결:", slot, "<-", old, label)
        return True
    finally:
        u32.SetWindowTextW(t["hwnd"], old)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", required=True)
    ap.add_argument("--port", type=int, default=9333)
    ap.add_argument("--no-launch", action="store_true", help="크롬을 새로 띄우지 않고 이미 열린 포트에 붙기")
    a = ap.parse_args()
    deck_name = os.path.basename(a.deck)
    discord_flag_check()
    ensure_scrcpy()
    if not a.no_launch:
        launch_chrome(a.deck, a.port)
    page, last_scrcpy = Page(a.port, deck_name), time.time()
    while True:
        try:
            if page.ws is None:
                await page.open()
                log("발표 탭에 붙음")
            st = await page.eval(STATE_JS)
            if st:
                for slot in ("obs", "phone"):
                    if not st[slot]:
                        await connect_slot(page, slot)
            if time.time() - last_scrcpy > 15:
                ensure_scrcpy()
                last_scrcpy = time.time()
        except Exception as e:
            if page.ws is not None:
                log("다시 붙는 중:", type(e).__name__, str(e)[:120])
                try:
                    await page.ws.close()
                except Exception:
                    pass
            page.ws = None
        await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())
