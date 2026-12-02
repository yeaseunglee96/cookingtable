"""S15P31E109-890(앱 안에서 목소리 녹음하고 잡음을 줄여 등록하기)의 고정 코드 읽기 자료를 생성한다.

사용: 코드 변경을 커밋한 뒤 tools/code_reader 에서 `python generate_890.py`. 각 조각은 그 커밋(HEAD)의 파일 전체 바이트 SHA-256 과 줄 범위로 고정된다
(줄 범위는 표지 문구를 찾아 정하므로 코드가 조금 움직여도 다시 만들면 맞는다). count 가 None 이면 표지 줄의 중괄호가 닫힐 때까지다.
"""
import hashlib
import json
import subprocess

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-890"
JAVA = "services/app-service/src/main/java/com/robotable/app/"
JTEST = "services/app-service/src/test/java/com/robotable/app/"
APP = "apps/cooking_app/"

# 조각: id -> (경로, 시작 줄을 찾을 문구, 줄 수 또는 None)
SOURCES = {
    "screen": (APP + "src/app/myvoice.tsx", "2. 앱에서 녹음하거나", 3),
    "register": (APP + "src/app/myvoice.tsx", "async function registerMyVoice(", 9),
    "upload": (APP + "src/app/myvoice.tsx", "async function upload() {", None),
    "blocked": (APP + "app.json", '"blockedPermissions": [', 3),
    "plugin": (APP + "app.json", '"expo-audio",', 7),
    "wire": (APP + "src/components/VoiceRecorder.tsx", "const created = new VoiceSession(devicePorts(recorder)", 4),
    "ports": (APP + "src/components/VoiceRecorder.tsx", "function devicePorts(recorder: AudioRecorder): Ports {", None),
    "start": (APP + "src/lib/voicesession.ts", "async start(disabled = false): Promise<void> {", None),
    "tick": (APP + "src/lib/voicesession.ts", "async tick(): Promise<void> {", None),
    "finish": (APP + "src/lib/voicesession.ts", "async finish(): Promise<void> {", None),
    "session-test": (APP + "tests/myvoice.test.ts", 'test("a good recording: permission, the 10 s limit', None),
    "rules": (APP + "src/lib/voicerec.ts", "export const CALIBRATION_MS", 8),
    "limits": (APP + "src/lib/voicerec.ts", "const LIMITS: Record<Meter", 6),
    "assess": (APP + "src/lib/voicerec.ts", "export function assessRecording(", None),
    "towav": (JAVA + "MyVoice.java", "byte[] toWav(byte[] in) throws Exception {", None),
    "denoise": (JAVA + "MyVoice.java", "private short[] denoise(short[] x", None),
    "filter": (JAVA + "VoiceClean.java", "static String denoiseFilter(short[] x) {", None),
    "trim": (JAVA + "VoiceClean.java", "static Result trimAndLevel(short[] x) {", None),
    "cap": (JAVA + "VoiceClean.java", "int keepLen = (int) (REF_KEEP_S * RATE)", 10),
    "snr": (JTEST + "MyVoiceCleanupTest.java", "@Test void whiteNoiseIsReducedAndTheVoiceStays()", None),
    "stall": (JTEST + "MyVoiceCleanupTest.java", "@Test void aNoisyWavNoLongerStallsTheConversion()", None),
}

# 단계: id, 제목, 조각들, 설명, 입력, 출력, 변경 이유, 이해 질문, 해설, 다음 단계
STEPS = [
    ("screen", "설정 › 내 목소리 화면이 녹음 상자를 2번 칸에 놓는다", ["screen"],
     "myvoice.tsx 는 서버가 준 상태(st: 읽을 문장 prompt_text, 동의 문장 consent_text)가 도착하면 카드 안에 1) 문장 2) 녹음 3) 동의를 차례로 놓습니다. "
     "2번 칸에 새 VoiceRecorder 를 놓았고(웹은 제외: Platform.OS !== \"web\"), 아래의 「녹음 파일 고르기」는 그대로 남아 있습니다. "
     "VoiceRecorder 가 등록해도 되는 녹음을 만들면 onReady 로 picked 에 넘기고, 그 뒤는 예전 파일 올리기와 같은 길입니다. "
     "파일을 고르거나 올리기가 끝나면 recKey 가 올라 VoiceRecorder 를 새로 열고, 새로 열릴 때 쓰던 녹음 파일이 지워집니다.",
     "서버 상태(prompt_text 등), 사람의 버튼 누름", "VoiceRecorder 화면, picked(올릴 녹음)",
     "새 기능이 예전 길(동의 → 올리기)을 건드리지 않고 같은 picked 를 채우도록 해서 동의 처리와 서버 호출이 한 곳에만 있게 합니다.",
     "앱에서 녹음하면 동의를 건너뛰나요?",
     "아닙니다. 올리기 버튼은 예전과 같이 동의 스위치(PAPER_TEST_MODE 가 아니면)가 켜져야 눌립니다. 녹음 상자는 서버로 아무것도 보내지 않습니다.", ["perm"]),
    ("perm", "마이크 권한은 어디서 선언하고 언제 묻나", ["blocked", "plugin", "start", "ports"],
     "app.json 의 blockedPermissions 에서 RECORD_AUDIO 를 풀었습니다(오디오 읽기 READ_MEDIA_AUDIO 는 계속 막습니다). expo-audio 플러그인이 Android 의 RECORD_AUDIO 와 iOS 의 마이크 안내 문구를 넣고, "
     "백그라운드 녹음·재생(enableBackgroundRecording·enableBackgroundPlayback)은 꺼서 서비스·iOS 백그라운드 모드가 더해지지 않게 했습니다. "
     "촬영의 CameraView 는 전부 mute 라서 마이크를 묻지 않습니다. 권한 창은 VoiceSession.start() 의 앞부분에서만 뜹니다(화면의 devicePorts 가 expo-audio 의 허용 함수를 이어 줍니다): 이미 허용이면 그대로, 아니면 requestRecordingPermissionsAsync 를 부르고, "
     "거절하면 denied 화면(다시 시도 / 다시 묻지 않음이면 설정 열기)과 「녹음 파일 고르기」 안내가 보입니다.",
     "app.json, 사람의 허용·거절", "RECORD_AUDIO(+iOS 문구) 선언, 허용되면 녹음 시작, 거절이면 안내 화면",
     "마이크는 이 한 화면에서만 쓰는 것을 파일(tests/myvoice.test.ts)로 지킵니다: expo-audio 를 가져오는 곳은 VoiceRecorder 하나이고 CameraView 는 모두 mute 입니다.",
     "촬영 화면에서도 마이크 창이 뜰 수 있나요?",
     "뜨지 않아야 합니다. 카메라 플러그인은 recordAudioAndroid 가 false 이고 모든 CameraView 가 mute 라서 마이크를 요청하는 코드 경로가 없습니다. 실기기 확인은 APK 를 새로 빌드한 뒤 합니다.", ["record"]),
    ("record", "녹음하는 동안 0.1초마다 소리 크기를 읽는다", ["wire", "start", "tick"],
     "순서는 React 와 expo-audio 를 직접 부르지 않는 상태 기계 VoiceSession 이 맡고, 화면(VoiceRecorder)은 기기 기능을 Ports 로 이어 주고 상태를 그리기만 합니다. "
     "VoiceSession.start() 는 권한을 얻은 뒤 오디오 모드(iOS 녹음 허용)를 켜고 recorder.prepareToRecordAsync → recorder.record({ forDuration: 10 }) 로 시작합니다: 앱이 멈추지 못해도 기기가 10초에서 멈춥니다. "
     "그다음 every(0.1초) 로 tick 을 부릅니다(화면에서는 setInterval). tick 은 recorder.getStatus() 에서 경과 시간과 metering(dBFS)을 읽어 samples 에 쌓고, 막대와 시계를 갱신하고, "
     "처음 1초(CALIBRATION_MS)가 지나면 그때까지의 값으로 주변 소음 단계(ambientLevel)를 한 번 정해 시끄러우면 경고 띠를 띄웁니다. "
     "기기가 먼저 멈췄거나 10초에 닿으면 finish 로 넘어가고, 4초가 지나도 시간이 0이면 시작 실패로 보고 버립니다.",
     "마이크, recorder.getStatus() 의 durationMillis·metering", "samples(시각·dB), 화면의 막대·시계·경고",
     "처음 1초를 조용히 있게 해 소음 크기를 재면 말이 시작되기 전의 순수한 소음 값을 얻습니다(그 구간은 서버가 뗍니다).",
     "metering 값이 안 나오면(웹 등) 어떻게 되나요?",
     "samples 가 비어 assessRecording 이 unknown 을 돌려주고, 막지도 경고하지도 않습니다. 소리 정리는 서버가 합니다.", ["finish"]),
    ("finish", "읽기 끝: 파일을 확인하고 소리 크기를 판단한다", ["finish", "session-test"],
     "VoiceSession.finish 는 타이머를 멈추고 recorder.stop() 을 기다린 뒤 recorder.uri 로 파일 위치를 얻고, 오디오 모드를 되돌립니다(iOS 는 녹음 모드에서 소리가 수화기로 나가므로). "
     "읽은 시간이 3.5초(canStop)보다 짧으면 파일을 지우고 안내하며, 아니면 크기를 재서 assessRecording(samples) 으로 판단합니다. 결과가 깨끗하거나 판단 불가이면 바로 onReady(audio) 로 올릴 수 있게 하고, "
     "시끄러운 곳이면 「그래도 사용하기」를 눌러야 onReady 가 불리며, 너무 작거나 깨졌으면 onReady 를 부르지 않고 「다시 녹음하기」만 보입니다.",
     "samples, 녹음 파일 uri", "review 화면(다시 듣기·판단 결과), onReady(audio) 또는 아무것도 아님",
     "쓸 수 없는 녹음이 picked 로 넘어가지 못하게 하고, 쓰지 않는 파일은 바로 지워 휴대폰 캐시에 목소리가 남지 않게 합니다.",
     "녹음 도중 전화가 오면 어떻게 되나요?",
     "AppState 가 active 가 아니게 되면 화면이 appLeft 를 불러 녹음을 멈추고 파일을 지운 뒤 「앱을 벗어나서 녹음이 멈췄어요」를 보여 줍니다. 화면을 나갈 때(dispose)도 같이 정리하고 그 뒤로는 아무 알림도 보내지 않습니다. 이 순서와 정리는 가짜 기기로 시험합니다(session-test).", ["assess"]),
    ("assess", "소리 크기를 어떤 기준으로 판단하나", ["rules", "limits", "assess"],
     "시간 규칙은 서버 3~15초와 GPT-SoVITS 3~10초 안쪽입니다: 조용히 1초 + 읽기 최대 9초 = 10초. 소리 크기는 두 종류의 기준(LIMITS)을 씁니다: Android 는 0.1초마다의 가장 큰 값(peak), iOS 는 평균 세기(average)를 주기 때문입니다. "
     "assessRecording 은 조용히 구간의 가운데 값(전체의 가장 조용한 20% 선을 넘지 않게)을 잡음으로, 그 뒤 값의 90% 번째를 말소리로 보고 차이(snrDb)를 냅니다. "
     "깨진 값이 3개 이상이고 5% 이상이면 loud(막음), 말소리가 너무 작으면 quiet(막음), 잡음이 크거나 차이가 20dB 미만이면 noisy(경고만), 아니면 ok 입니다. 값이 8개 미만이면 unknown 입니다.",
     "samples, meter(peak|average)", "Assessment(verdict, blocked, warn, 제목, 조언, 숫자들)",
     "경고와 막기를 나눈 이유: 시끄러운 방의 녹음도 서버가 줄여 쓸 수 있지만, 너무 작거나 깨진 녹음은 정리로 고쳐지지 않습니다.",
     "기준값이 틀리면 사람이 등록을 못 하나요?",
     "막는 것은 작음·깨짐뿐이고 기준을 보수적으로 잡았으며 파일 올리기는 그대로 남아 있습니다. 기준값은 처음 값이라 실기기 결과로 조정합니다(이 자료의 한계 참고).", ["upload"]),
    ("upload", "등록: 올리는 길과 동의는 예전과 같다", ["upload", "register"],
     "upload() 는 동의가 켜졌는지(종이 안내문 정책이 아니면) 확인한 뒤 registerMyVoice 로 multipart PUT /publish/voice/mine 을 보냅니다. 녹음 파일은 name my-voice.m4a, type audio/mp4 로 audio 칸에 들어가고 "
     "동의 칸(consent)은 파일 올리기와 똑같이 붙습니다. 성공하면 picked 를 비우고 recKey 를 올려 녹음 상자를 새로 엽니다(쓴 녹음 파일 삭제).",
     "picked(녹음 파일 또는 고른 파일), 동의", "서버 응답(registered, seconds), 새로 열린 녹음 상자",
     "서버에 녹음이 가는 시점은 「이걸로 등록」을 누른 때 하나뿐입니다. 그 전에는 휴대폰 캐시에만 있습니다.",
     "녹음 파일 크기 제한은 어디서 보나요?",
     "앱의 checkAudio 는 20MB 이하만 받고 서버도 20MB 를 넘으면 413 입니다. 10초 AAC 녹음은 약 160KB 입니다.", ["towav"]),
    ("towav", "서버: 올린 소리를 풀고 잡음을 줄인다", ["towav", "denoise"],
     "MyVoice.toWav 는 임시 폴더에 올린 소리를 쓰고 ffmpeg 를 최대 두 번 부릅니다. 첫 번째는 32 kHz 모노로 풀고 80Hz 아래를 걷어냅니다(앞 30초까지만). 시간 제한이 걸린 Exec 로 부르므로 멈춘 ffmpeg 는 422 입니다. "
     "두 번째는 afftdn 잡음 줄이기이고 denoise 가 맡습니다: 필요 없거나 실패·시간 초과이면 줄이지 않고 이어 갑니다. 그 뒤 VoiceClean.trimAndLevel 로 앞뒤 무음을 떼고 크기를 맞춰 44바이트 머리의 WAV 를 돌려줍니다. "
     "소리가 없으면 422 'no sound', 사람이 만든 녹음이 15초를 넘으면 422 입니다. 올린 원본은 임시 폴더에서 지워지고 따로 보관하지 않습니다.",
     "업로드 바이트", "32 kHz 모노 16비트 WAV(저장할 참고 음성)",
     "ffmpeg 가 맡는 일을 줄였습니다. 예전 체인(silenceremove,areverse,…,loudnorm)은 운영 ffmpeg 6.1.1 에서 앞에 자를 무음이 없는 소음 큰 WAV·MP3 를 끝내지 못했습니다(60초 제한에 걸려 422).",
     "잡음 줄이기가 실패하면 등록이 막히나요?",
     "아닙니다. denoise 는 실패하면 경고 로그만 남기고 원래 소리로 계속합니다(MyVoiceCleanupTest.aFailedNoiseReductionKeepsTheRecording).", ["clean"]),
    ("clean", "VoiceClean: 얼마나 줄일지, 어디를 자를지, 얼마나 키울지", ["filter", "trim", "cap"],
     "denoiseFilter 는 가장 조용한 10% 칸(0.05초)의 세기(잡음)를 재서 -62dB 보다 크면 그 세기보다 4dB 높게 nf 를 주고 12dB 줄이라고(afftdn=nr=12:nf=…) 합니다. 합성 신호 탐색에서 afftdn 의 자동 추적(tn=1)은 nr 을 바꿔도 거의 줄이지 못했고 nf 를 실제보다 훨씬 낮게 주면 줄이지 않았습니다. "
     "trimAndLevel 은 0.02초 칸의 세기에서 말하는 칸의 기준선을 정하고(가장 조용한 칸보다 4dB 또는 간격의 30% 위, 큰 소리보다 25dB 아래 이상), 기준선 이상이 3칸 이어지는 처음과 끝을 찾아 앞 0.15초·뒤 0.25초를 남기고 자릅니다. "
     "그다음 말하는 칸의 평균을 -20dBFS 로 맞추되 가장 큰 값이 -1.5dBFS 를 넘지 않게 하고 올리는 폭은 24dB 까지입니다. 앞뒤 무음을 뗀 길이가 9.8초를 넘으면 9.5초 앞 1초 안의 가장 조용한 자리(말 사이의 쉼)에서 끊고(그 이하는 그대로 둠) 끝 0.02초를 줄입니다.",
     "풀어 둔 소리값(short[]), 상수", "잡음이 줄고 자르고 크기를 맞춘 소리값",
     "9.5초로 끊는 이유: 작업기의 GPT-SoVITS 가 참고 음성을 3~10초만 받아(TTS.py _set_prompt_semantic, 밖이면 OSError) 10~15초 녹음은 등록돼도 한 번도 쓰이지 못하고 숏폼이 기본 목소리로 나갔습니다. 실제 작업기 실행에서도 11초 녹음의 문장이 모두 실패했습니다.",
     "잘라 낸 곳이 말소리라면요?",
     "기준선을 낮게 잡고 3칸 연속이어야 시작으로 봅니다. 그래도 잡음에 묻힌 약한 첫 음절은 잘릴 수 있습니다(잡음 줄이기를 건너뛴 합성 신호 시험에서 목소리 7.69초 중 7.08초가 남았습니다). 줄인 뒤에는 목소리 전체가 남았습니다.", ["test"]),
    ("test", "합성 잡음 신호로 SNR 이 오르는지 잰다", ["snr", "stall"],
     "시험은 사람 목소리 대신 목소리 비슷한 합성 신호(성문 펄스열 + 모음 공명 + 음절 박자)에 잡음을 섞습니다. 깨끗한 신호를 정확히 아니까 처리한 소리가 그 신호에 얼마나 가까운지(SNR)를 잴 수 있습니다. "
     "기준은 같은 80Hz 걷어내기를 거친 깨끗한 신호이고, 자른 소리의 위치는 크기 곡선의 상관으로 찾습니다. 흰 잡음 10dB 에서 SNR 이 약 11dB 오르고 처리는 약 0.15초입니다. "
     "예전 체인이 끝나지 않던 소음 큰 WAV 를 같은 서버 코드로 변환하는 시험도 있습니다. 실제 사람 목소리나 실기기 결과가 아닙니다.",
     "합성 신호 + 잡음(WAV·AAC)", "SNR 변화(dB), 길이, 크기, 처리 시간",
     "수치로 줄었다는 주장을 하려면 정답(깨끗한 신호)이 있어야 합니다. 합성 신호는 그 정답을 줍니다.",
     "다른 잡음에서도 같은가요?",
     "아닙니다. 흰 잡음은 크게 줄고(+11dB) 웅웅·전원 소리·쉬익 소리를 섞은 잡음은 +1.4dB, 전원 소리 60Hz 는 목소리 대비 7dB 줄었습니다. afftdn 이 넓은 대역 잡음을 가정하기 때문입니다.", []),
]

EDGES = [
    ("screen", "perm", "calls", ["screen", "wire", "start"], "VoiceRecorder 의 「앱에서 녹음하기」 버튼이 VoiceSession.start() 를 부르고 start() 가 먼저 마이크 권한을 묻는다"),
    ("perm", "record", "calls", ["start", "tick"], "권한이 허용되면 start() 가 녹음을 시작하고 setInterval 로 tick 을 부른다"),
    ("record", "finish", "calls", ["tick", "finish"], "10초에 닿거나 기기가 먼저 멈추면 tick 이 finish 를 부른다"),
    ("finish", "assess", "calls", ["finish", "assess"], "finish 가 assessRecording(samples, meter) 로 판단한다"),
    ("assess", "upload", "data_flow", ["finish", "upload"], "쓸 수 있는 녹음만 onReady → picked 로 넘어가 upload 가 그 파일을 보낸다"),
    ("upload", "towav", "http", ["register", "towav"], "앱이 PUT /api/app/v1/publish/voice/mine (multipart audio + consent) 을 보내고 서버 register 가 toWav 를 부른다"),
    ("towav", "clean", "calls", ["towav", "filter", "trim"], "toWav 가 VoiceClean.denoiseFilter·trimAndLevel 을 부른다"),
    ("clean", "test", "reading_order", ["trim", "snr"], "처리한 결과를 시험이 합성 신호로 재 본다"),
]


def span(lines, start, count):
    """start(1부터)에서 시작하는 조각의 줄 수. count 가 None 이면 표지 줄의 중괄호가 닫힐 때까지"""
    if count is not None:
        return count
    depth, seen = 0, False
    for i in range(start - 1, len(lines)):
        for ch in lines[i]:
            if ch == "{":
                depth += 1
                seen = True
            elif ch == "}":
                depth -= 1
        if seen and depth <= 0:
            return i - start + 2
    raise SystemExit(f"중괄호가 닫히지 않았다: {lines[start - 1]}")


def main():
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True).strip())
    sources = {}
    for sid, (path, marker, count) in SOURCES.items():
        raw = subprocess.check_output(["git", "show", f"{head}:{path}"], cwd=ROOT)
        lines = raw.decode("utf-8").splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start,
                        "end_line": min(start + span(lines, start, count) - 1, len(lines)), "commit": head}
    steps = []
    for idx, (sid, title, source_ids, explanation, input_, output, reason, question, answer, nxt) in enumerate(STEPS):
        steps.append({"id": sid, "title": f"{idx + 1}. {title}", "source_ids": source_ids, "explanation": explanation, "input": input_, "output": output,
                      "reason": reason, "question": question, "answer": answer, "next": nxt})
    edges = [{"from": a, "to": b, "kind": kind, "source_ids": ids, "explanation": text} for a, b, kind, ids, text in EDGES]
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {
        "schema_version": "1.0", "id": KEY, "title": "앱 안에서 목소리를 녹음하고, 서버가 잡음을 줄여 참고 음성으로 저장하는 경로",
        "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
        "issues": [{"key": KEY, "url": f"https://ssafy.atlassian.net/browse/{KEY}", "relation": "implements"},
                   {"key": "S15P31E109-549", "url": "https://ssafy.atlassian.net/browse/S15P31E109-549", "relation": "relates"},
                   {"key": "S15P31E109-269", "url": "https://ssafy.atlassian.net/browse/S15P31E109-269", "relation": "relates"}],
        "snapshot": {"head": head, "dirty": dirty, "digest": digest, "mode": "commit-blob-hashes"},
        "sources": sources, "steps": steps, "edges": edges,
        "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
        "limitations": [
            "앱 화면(녹음·다시 듣기·권한 창)은 휴대폰에서 실행해 보지 않았습니다. 타입 검사, 순수 계산 시험과 가짜 기기를 쓴 녹음 상태 기계 시험(tests/myvoice.test.ts), 웹·Android JS 번들 빌드까지 확인했습니다. 마이크·재생·metering 값은 APK 를 새로 빌드한 뒤 실기기에서 봐야 합니다.",
            "소리 크기 기준값(LIMITS, 20dB 등)은 문서와 합성 값으로 정한 처음 값입니다. 실제 기기의 metering 값으로 조정합니다.",
            "서버는 Docker(ffmpeg 6.1.1, 운영과 같은 버전)에서 시험했고 운영 서버에는 반영하지 않았습니다. 합성 신호 시험은 사람 목소리가 아닙니다.",
            "GPT-SoVITS 3~10초 제한은 이 컴퓨터의 작업기 설치본(TTS.py)을 읽어 확인했고 실제 작업기 실행에서도 확인됐습니다(11초 녹음의 문장이 모두 실패). 이미 10초를 넘게 등록된 목소리는 그대로라 계속 실패하며, 그런 목소리가 몇 개인지는 조회하지 않았습니다.",
            "소스 파일이 바뀌면 고정 커밋의 원본을 읽습니다. 읽음 표시는 승인이나 완료를 뜻하지 않습니다.",
        ],
    }
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest, head, "dirty" if dirty else "clean")


if __name__ == "__main__":
    main()
