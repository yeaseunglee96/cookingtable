"""내 목소리 작업기 (S15P31E109-549).

GPU 가 있는 컴퓨터에서 GPT-SoVITS(v5, MIT) 로 숏폼 해설 문장을 사용자의 목소리로 만든다. 서버(app-service)에서 작업을 가져가
(POST /publish/voice/worker/next) 문장마다 WAV 를 만들어 돌려준다(POST /publish/voice/worker/{id}/done).
학습은 하지 않는다: 사용자가 올린 녹음(동의 문장을 읽은 3~15초)을 서버가 잡음을 줄이고 9.5초 이하로 정리해 둔 것을 참고 음성으로 쓰는 방식이다.
GPT-SoVITS 가 참고 음성을 3~10초만 받아서(TTS.py _set_prompt_semantic) 서버가 저장할 때 길이를 맞춘다.

실행 (GPT-SoVITS 통합 패키지의 파이썬으로):
    set VOICE_WORKER_TOKEN=...            (서버 /etc/robotable-app/app-service.env 의 값과 같게, 로그에 찍지 않는다)
    <GPT-SoVITS>/runtime/python.exe worker.py --sovits <GPT-SoVITS 폴더>
작업기를 끄면 서버는 90초 뒤부터 기본 목소리로 숏폼을 만든다.
"""
import argparse, base64, io, json, os, sys, tempfile, time, urllib.request, urllib.error

ap = argparse.ArgumentParser()
ap.add_argument("--sovits", required=True, help="GPT-SoVITS 폴더 (runtime·GPT_SoVITS 가 있는 곳)")
ap.add_argument("--server", default="https://k15e109.p.ssafy.io/api/app/v1/publish/voice")
ap.add_argument("--steps", type=int, default=16, help="소리 만들기 단계 (4 는 쇳소리, 16~32 권장)")
ap.add_argument("--once", action="store_true", help="작업 하나만 하고 끝 (시험용)")
ap.add_argument("--asr-python", default="", help="faster-whisper 가 설치된 파이썬. 있으면 참고 녹음을 받아써 실제로 한 말을 참고 문장으로 쓴다")
a = ap.parse_args()

TOKEN = os.environ.get("VOICE_WORKER_TOKEN", "").strip()
if not TOKEN:
    tf = os.path.expanduser(r"~/.secrets/voice_worker_token.txt")
    if os.path.exists(tf):
        TOKEN = open(tf, encoding="utf8").read().strip()
if not TOKEN:
    sys.exit("VOICE_WORKER_TOKEN 이 없어요")

os.chdir(a.sovits)
sys.path.insert(0, a.sovits); sys.path.insert(0, os.path.join(a.sovits, "GPT_SoVITS"))
import numpy as np, soundfile as sf  # noqa: E402
from TTS_infer_pack.TTS import TTS, TTS_Config  # noqa: E402

P = "GPT_SoVITS/pretrained_models/"
tts = TTS(TTS_Config({"custom": dict(device="cuda", is_half=True, version="v5turbo",
                                     t2s_weights_path=P + "s1v3.ckpt", vits_weights_path=P + "gsv-v5-pretrained/s2Gv5turbo.pth",
                                     bert_base_path=P + "chinese-roberta-wwm-ext-large", cnhuhbert_base_path=P + "chinese-hubert-base")}))


def call(path, body=None):
    req = urllib.request.Request(a.server + path, method="POST", data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-Voice-Worker-Token": TOKEN, "Content-Type": "application/json", "User-Agent": "cooking-voice-worker"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return r.status, (json.loads(raw) if raw else None)


# 참고 문장은 녹음에서 실제로 한 말이어야 한다. 2026-11-10 시험: 화면 문장(서버의 prompt_text)과 다르게 읽은 사투리 녹음에
# 화면 문장을 붙이면 같은 문장이 24.8초로 늘어지고 뭉개졌고, 실제로 한 말을 붙이면 12.4초에 제대로 나왔다.
# 받아쓰기 모델은 작업기를 켤 때 한 번만 올려 둔다(올리는 데만 수 분: 작업마다 새로 올리면 서버가 기다리다 기본 목소리로 넘어간다)
ASR_SCRIPT = r"""
import sys, subprocess, numpy as np
from faster_whisper import WhisperModel
m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
print("ready", flush=True)
for line in sys.stdin:
    path = line.strip()
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
        segs, _ = m.transcribe(np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0, language="ko", beam_size=5)
        text = " ".join("".join(s.text for s in segs).split())
    except Exception:
        text = ""
    sys.stdout.buffer.write((text + chr(10)).encode("utf8")); sys.stdout.flush()
"""
_heard = {}
_asr = None
if a.asr_python:
    import subprocess
    _asr = subprocess.Popen([a.asr_python, "-c", ASR_SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    print("받아쓰기 모델 올리는 중…", flush=True)
    print("받아쓰기", _asr.stdout.readline().decode().strip() or "실패", flush=True)


def heard(ref_path, fallback):
    """참고 녹음에서 실제로 한 말 (같은 녹음은 한 번만 받아쓴다). 받아쓰기를 못 하면 화면 문장."""
    if _asr is None or _asr.poll() is not None:
        return fallback
    import hashlib
    key = hashlib.sha1(open(ref_path, "rb").read()).hexdigest()
    if key not in _heard:
        try:
            _asr.stdin.write((ref_path + chr(10)).encode("utf8")); _asr.stdin.flush()
            text = _asr.stdout.readline().decode("utf8", "replace").strip()
            _heard[key] = text if len(text) >= 4 else fallback
        except Exception:
            _heard[key] = fallback
        print("참고 문장:", "받아씀" if _heard[key] != fallback else "화면 문장", flush=True)
    return _heard[key]


def speak(text, ref_path, prompt):
    # 2026-11-10 이예승 시험: 온도 0.6, top_k 5, 반복 벌점, 16단계에서 말 빠짐·덧붙는 소리 없이 가장 안정적이었다
    req = dict(text=text, text_lang="ko", ref_audio_path=ref_path, prompt_text=prompt, prompt_lang="ko",
               top_k=5, top_p=0.9, temperature=0.6, repetition_penalty=1.35, text_split_method="cut1", batch_size=1,
               speed_factor=1.0, fragment_interval=0.25, seed=42, sample_steps=a.steps, super_sampling=False, parallel_infer=True)
    chunks, sr = [], 32000
    for sr, audio in tts.run(req):
        chunks.append(audio)
    buf = io.BytesIO()
    sf.write(buf, np.concatenate(chunks), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


print("작업기 시작", flush=True)
while True:
    try:
        code, job = call("/worker/next")
    except (urllib.error.URLError, TimeoutError) as e:
        print("서버 연결 안 됨, 10초 뒤 다시:", type(e).__name__, flush=True)
        time.sleep(10)
        continue
    if code == 204 or not job:
        time.sleep(2)
        continue
    t0 = time.time()
    takes, err = [], ""
    with tempfile.TemporaryDirectory() as d:
        ref = os.path.join(d, "ref.wav")
        open(ref, "wb").write(base64.b64decode(job["ref_wav"]))
        prompt = heard(ref, job["prompt_text"])
        for slot, text in enumerate(job["texts"]):
            if not text.strip():
                continue
            try:
                takes.append({"slot": slot, "wav": base64.b64encode(speak(text, ref, prompt)).decode()})
            except Exception as e:  # 한 문장이 실패해도 나머지는 보낸다
                err = type(e).__name__
    try:
        code, out = call(f"/worker/{job['id']}/done", {"takes": takes, "error": "" if takes else (err or "no takes")})
        print(f"작업 {job['id']}: {len(takes)}문장, {time.time() - t0:.1f}초, 서버 {out}", flush=True)
    except Exception as e:
        print("결과 보내기 실패:", type(e).__name__, flush=True)
    if a.once:
        break
