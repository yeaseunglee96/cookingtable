"""마디 6-1: 클립마다 고르게 뽑은 사진 12장을 묶음 사진 1장(4열 x 3행)으로 만든다. 모델 호출 없음.

- 볼륨 영상: Runpod 볼륨 S3는 서명 주소를 받지 않으므로, 이 PC 안(127.0.0.1)에 범위 요청(Range)을 boto3 get_object로 넘기는
  작은 중계 서버를 띄우고 ffmpeg가 그 주소에서 필요한 부분만 읽는다(영상 전체를 받지 않음).
  시각 = 길이 x (i + 0.5) / 12, i = 0..11. 칸 하나 384x288 안에 비율을 지켜 넣고 남는 곳은 검게, 왼쪽 위에 시각(초)을 적는다.
- EPIC-KITCHENS 1인칭: 볼륨 s15p31e109-726-27b-distill-fp/train_data.tar의 640x360 사진(3초 간격) 가운데 같은 규칙에 가장 가까운 12장.
키는 Windows 사용자 환경 변수에서만 읽고 출력하지 않는다.
python make_sheets.py <clips.json> <출력 폴더> [<EPIC train_data.tar>] [--workers 6]
"""
import io, json, pathlib, subprocess, sys, tarfile, threading, urllib.parse, winreg, concurrent.futures as cf
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import boto3, imageio_ffmpeg
from botocore.config import Config
from PIL import Image, ImageDraw

N, TW, TH, COLS = 12, 384, 288, 4
FF = imageio_ffmpeg.get_ffmpeg_exe()


def env(n):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        return winreg.QueryValueEx(k, n)[0]


s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1",
                  aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"),
                  config=Config(retries={"max_attempts": 5}, signature_version="s3v4"))


CAP_MB = int(__import__("os").environ.get("SHEET_RANGE_CAP_MB", "8"))


class Proxy(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _size(self, key):
        return s3.head_object(Bucket="f1fzlowvs2", Key=key)["ContentLength"]

    def do_HEAD(self):
        key = urllib.parse.unquote(self.path.lstrip("/")); n = self._size(key)
        self.send_response(200); self.send_header("Content-Length", str(n)); self.send_header("Accept-Ranges", "bytes"); self.end_headers()

    def do_GET(self):
        key = urllib.parse.unquote(self.path.lstrip("/")); n = self._size(key)
        rg = self.headers.get("Range")
        a, b = 0, n - 1
        if rg:
            m = rg.replace("bytes=", "").split("-"); a = int(m[0] or 0); b = int(m[1]) if m[1] else n - 1
            if CAP_MB:  # 한 번에 최대 CAP_MB만 넘긴다(0이면 요청한 범위 전부). 8MB로 자르면 큰 영상 몇 개에서 ffmpeg가 "Stream ends prematurely"로 실패해 다시 돌릴 때 0을 쓴다
                b = min(b, a + (CAP_MB << 20) - 1, n - 1)
        body = s3.get_object(Bucket="f1fzlowvs2", Key=key, Range=f"bytes={a}-{b}")["Body"]
        self.send_response(206 if rg else 200)
        self.send_header("Content-Length", str(b - a + 1)); self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {a}-{b}/{n}"); self.end_headers()
        try:
            for ch in iter(lambda: body.read(1 << 16), b""):
                self.wfile.write(ch)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


SRV = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{SRV.server_address[1]}/"


def times(sec):
    return [round(sec * (i + 0.5) / N, 2) for i in range(N)]


def tile(img, t):
    img = img.convert("RGB"); img.thumbnail((TW, TH))
    c = Image.new("RGB", (TW, TH)); c.paste(img, ((TW - img.width) // 2, (TH - img.height) // 2))
    d = ImageDraw.Draw(c); d.rectangle([0, 0, 58, 18], fill=(0, 0, 0)); d.text((4, 3), f"{t:.0f}s", fill=(255, 255, 0))
    return c


def sheet(tiles):
    s = Image.new("RGB", (TW * COLS, TH * ((len(tiles) + COLS - 1) // COLS)))
    for i, t in enumerate(tiles):
        s.paste(t, ((i % COLS) * TW, (i // COLS) * TH))
    return s


def grab(url, t):
    r = subprocess.run([FF, "-v", "error", "-ss", str(t), "-i", url, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "3", "-"],
                       capture_output=True, timeout=180)
    if not r.stdout:
        raise RuntimeError(r.stderr.decode(errors="replace")[:200])
    return Image.open(io.BytesIO(r.stdout))


def do_video(c, out):
    p = out / f"{c['clip']}.jpg"
    if p.exists():
        return c["clip"], "있음"
    tmp = out / f"{c['clip']}.part.jpg"
    url = BASE + urllib.parse.quote(c["volume_video"])
    ts = times(c["seconds"])
    tiles = []
    for t in ts:
        try:
            tiles.append(tile(grab(url, t), t))
        except Exception:
            tiles.append(tile(grab(url, max(0, t - 2)), t))
    sheet(tiles).save(tmp, quality=85); tmp.replace(p)  # 다 만든 뒤에만 이름을 붙여 분류가 덜 된 사진을 읽지 않게 함
    return c["clip"], "만듦"


def do_epic(cs, tarp, out):
    tf = tarfile.open(tarp)
    names = [m.name for m in tf.getmembers() if m.isfile() and m.name.lower().endswith((".jpg", ".jpeg", ".png"))]
    done = []
    for c in cs:
        p = out / f"{c['clip']}.jpg"
        if p.exists():
            continue
        mine = [n for n in names if f"/{c['clip']}/" in n or f"/{c['clip']}_" in n]
        # 이름 끝의 숫자를 초로 본다(예: .../t000123.jpg 또는 ..._123.jpg)
        def sec(n):
            import re
            m = re.findall(r"(\d+)", pathlib.Path(n).stem)
            return int(m[-1]) if m else 0
        bysec = {}
        for n in mine:
            bysec.setdefault(sec(n), n)
        if not bysec:
            done.append((c["clip"], "사진 없음")); continue
        ks = sorted(bysec)
        tiles = []
        for t in times(c["seconds"]):
            k = min(ks, key=lambda x: abs(x - t))
            tiles.append(tile(Image.open(tf.extractfile(bysec[k])), k))
        sheet(tiles).save(p, quality=85); done.append((c["clip"], "만듦"))
    return done


def main():
    clips = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))["clips"]
    out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    tarp = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else None
    w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 6
    vids = [c for c in clips if c["status"] == "분류 대상" and c.get("volume_video")]
    epic = [c for c in clips if c["status"] == "분류 대상" and not c.get("volume_video")]
    if "--reverse" in sys.argv:  # 두 번째 실행을 반대 순서로 붙여 빨리 끝내기 위함(이미 있는 사진은 건너뜀)
        vids = vids[::-1]
    log = open(out / "_log.txt", "a", encoding="utf-8")
    if tarp and epic:
        for r in do_epic(epic, tarp, out):
            print(*r, file=log, flush=True)
    with cf.ThreadPoolExecutor(w) as ex:
        fs = {ex.submit(do_video, c, out): c for c in vids}
        for i, f in enumerate(cf.as_completed(fs)):
            try:
                print(*f.result(), file=log, flush=True)
            except Exception as e:
                print(fs[f]["clip"], "실패", str(e)[:200], file=log, flush=True)
            if i % 20 == 0:
                print(i, len(vids), flush=True)


if __name__ == "__main__":
    main()
