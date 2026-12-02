"""S15P31E109-860의 고정 코드 읽기 자료를 생성한다.

개인정보처리방침·약관(/legal/privacy, /legal/terms)의 문장이 어느 코드·설정에서 나왔는지 따라 읽는 자료다.
각 조각은 파일 전체 바이트의 SHA-256과 줄 범위로 고정하고, 범위 안에 확인용 표지 문자열이 실제로 있는지 만들 때 검사한다.
"""
import hashlib
import json
import subprocess

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-860"
JIRA = f"https://ssafy.atlassian.net/browse/{KEY}"
APP = "services/app-service/src/main/java/com/robotable/app/"
REQ = "services/request-service/src/main/java/com/robotable/service/"

# (id, 경로, 시작 줄, 끝 줄, 범위 안에 있어야 하는 표지)
SOURCES = [
    ("app-split", "apps/cooking_app/src/app/analyze.tsx", 224, 234, "sendWholeOriginal"),
    ("app-send", "apps/cooking_app/src/lib/sendOriginal.ts", 19, 40, "consentCall"),
    ("app-upload", "apps/cooking_app/src/lib/upload.ts", 322, 376, "uploadResumable"),
    ("app-mode", "apps/cooking_app/src/lib/recruitmentMode.ts", 1, 4, "RECRUITMENT_EVALUATION_MODE = true"),
    ("app-perm", "apps/cooking_app/app.json", 28, 34, "FOREGROUND_SERVICE_DATA_SYNC"),
    ("proc-reader", APP + "AnalysisOriginalProcessor.java", 79, 85, 'client, seconds, "", times, frames, every'),
    ("proc-run", APP + "AnalysisOriginalProcessor.java", 155, 173, "createTempDirectory"),
    ("proc-ffmpeg", APP + "AnalysisOriginalProcessor.java", 385, 392, "fps=1/"),
    ("proc-cleanup", APP + "AnalysisOriginalProcessor.java", 223, 226, "Files.walk(temp)"),
    ("reader-sheets", APP + "StepReader.java", 535, 566, "TILE_W"),
    ("reader-ko", APP + "StepReader.java", 395, 398, '"unknown"'),
    ("model-https", APP + "OpenAiCompatModel.java", 46, 54, "HTTPS"),
    ("model-ask", APP + "OpenAiCompatModel.java", 65, 74, "data:image/jpeg;base64"),
    ("runpod-doc", "infra/runpod/27b-serving/README.md", 3, 3, "영구 저장하지 않는다"),
    ("runpod-log", "infra/runpod/27b-serving/proxy.py", 80, 82, "must never enter the log"),
    ("ret-due", APP + "VideoRetention.java", 98, 121, "FROM app_service.record_video v"),
    ("ret-purge", REQ + "UploadSessions.java", 236, 251, "public Map<String,Object> purge"),
    ("ret-doc", "services/request-service/MEDIA_API.md", 60, 60, "no purge exists"),
    ("del-rows", APP + "AppApi.java", 374, 381, "DELETE FROM app_service.step_read WHERE user_id"),
    ("del-kept", APP + "AppApi.java", 387, 395, "owner_id = 'deleted:'"),
    ("fk-binding", "services/app-service/src/main/resources/db/migration/V49__analysis_result_binding.sql", 3, 12, "REFERENCES app_service.step_read(id)"),
    ("contact-erase", APP + "ParticipationPrivacy.java", 38, 52, "crypto.eraseKey()"),
    ("contact-key", APP + "ParticipationPrivacy.java", 59, 59, "outside PostgreSQL"),
    ("contact-seal", APP + "ParticipationPrivacy.java", 79, 86, "AES/GCM/NoPadding"),
    ("research-event", "services/app-service/src/main/resources/db/migration/V43__participation_reservation.sql", 44, 55, "contacts and auth IDs are excluded"),
    ("archive-copy", APP + "ParticipationMediaArchive.java", 84, 103, "download hash differs"),
    ("campaign", "apps/participant-guide-preview/deploy/campaign-20261113.json", 1, 14, "contact_erase_at"),
    ("local-login", "services/auth-service/src/main/java/com/robotable/auth/LocalAccounts.java", 26, 50, "BCryptPasswordEncoder(12)"),
    ("local-switch", "services/auth-service/src/main/java/com/robotable/auth/LocalAccounts.java", 74, 92, "auth.local-test-enabled"),
    ("backup-doc", "infra/network/README.md", 174, 181, "비밀키는 진미리 PC"),
]

# (id, 제목, 코드 조각, 설명, 입력, 출력, 이유, 질문, 답)
STEPS = [
    ("app", "앱: 로그인하고 '단계 나누기'를 누르면 영상 원본이 서버로 간다", ["app-split", "app-send", "app-upload"],
     "'단계 나누기'(자동)만 영상 원본을 올린다. analyze.tsx의 run()은 직접 나누기(manual)나 샘플이 아닐 때만 sendWholeOriginal을 부르고, 로그인 토큰이 없으면 올리지 않고 '로그인 필요'로 끝난다. sendWholeOriginal은 요리 이름·날짜·길이를 서버 기록(PUT /records/{id})에 저장한 뒤 sendRecipeAnalysis로 원본을 조각 업로드한다. 방침 1·2·3번의 '원본이 서버로 올라간다'와 '직접 나누기는 올리지 않는다'가 여기서 나온다.",
     "로그인한 사용자, 고른 영상, 요리 이름", "서버의 요리 기록, 올라간 원본(업로드 세션), 분석 작업",
     "방침이 '언제 서버로 가는가'를 코드와 같게 말하려면 업로드가 일어나는 분기부터 읽어야 한다.",
     "'직접 나누기'를 고르면 영상 원본이 서버로 가나요?",
     "가지 않는다. analyze.tsx 227행의 `!manual && !sampleCard` 분기 안에서만 sendWholeOriginal을 부른다."),
    ("server", "서버: 원본을 내려받아 1초마다 사진을 뽑고 임시 파일을 지운다", ["proc-run", "proc-ffmpeg", "proc-cleanup"],
     "AnalysisOriginalProcessor.process가 올라온 원본을 임시 폴더로 내려받고 길이(최대 3600초)를 확인한 뒤, extract가 ffmpeg `fps=1/N`(운영 설정 READ_OPENAI_EVERY=1이라 N=1)으로 JPEG 사진을 만든다. 처리가 끝나면 finally에서 임시 폴더(영상 사본·사진)를 모두 지운다. 사진은 DB나 업로드 폴더에 저장하지 않는다. 방침 3번의 2항과 6번 나의 '임시 파일은 바로 지운다'의 근거다.",
     "올라온 원본의 업로드 번호, 기록", "초당 1장의 JPEG 사진(처리 중 임시 폴더에만 있음)",
     "'사진은 서버에 저장하지 않는다'는 문장이 어느 코드 때문에 참인지 확인한다.",
     "처리하다 오류가 나도 임시 사진이 남지 않나요?",
     "try/finally의 finally 안에서 임시 폴더를 지우므로 성공·오류 모두 지운다. 프로세스가 강제로 꺼지면 지우지 못할 수 있다."),
    ("runpod", "RunPod로 가는 것: 합친 이미지와 지시문뿐", ["proc-reader", "reader-sheets", "reader-ko", "model-https", "model-ask", "runpod-doc", "runpod-log"],
     "AnalysisOriginalProcessor의 Reader는 StepReader.readSteps를 부르면서 dish(요리 이름)에 빈 문자열을 넘긴다. StepReader.sheets는 사진을 가로 448픽셀로 줄여 12장(4×3)씩 한 이미지로 합친다. 한국어 이름을 붙이는 단계는 dish가 비면 'unknown'을 쓴다. OpenAiCompatModel.ask는 이미지를 data:image/jpeg;base64로, 지시문을 text로 담은 요청을 READ_BASE_URL(HTTPS만 허용)로 보낸다. 요청에는 사용자 이름·계정 번호·소리가 없다. 저장소의 Pod 기동 자료는 Pod에 원본을 영구 저장하지 않고, 프록시가 요청 본문을 로그에 남기지 않게 한다. 방침 3번·7번 나·국외 이전의 근거다.",
     "1초마다 뽑은 사진, 읽는 방법을 적은 지시문", "RunPod의 Qwen3.5-27B 모델이 돌려주는 초별 판독과 단계",
     "RunPod로 어떤 정보가 나가는지 코드의 요청 본문으로 확인한다.",
     "요리 이름도 RunPod로 가나요?",
     "원본 영상 분석 경로에서는 가지 않는다. AnalysisOriginalProcessor 81행이 dish를 빈 문자열로 넘기고, StepReader 397행이 빈 값을 'unknown'으로 바꾼다."),
    ("keep", "원본 영상은 언제 지워지나: 자동으로 지우는 길이 없다", ["ret-due", "ret-purge", "ret-doc"],
     "영상을 지우는 코드는 app-service의 VideoRetention 하나다. 이 클래스가 보는 목록은 record_video 표(학습 전송과 모집 평가 영상)뿐이고(98~121행), 지울 때 request-service의 purge(UploadSessions)를 부른다. AI 단계 나누기용 원본은 record_video에 등록되지 않으므로 이 목록에 들지 않고, request-service는 스스로 지우지 않는다(MEDIA_API.md 60행 'no purge exists'). 그래서 방침 6번 나는 '자동 삭제 없음, 시험 운영 종료까지, 요청하면 삭제'라고 적었다.",
     "record_video에 등록된 영상과 지울 사유", "request-service에서 지워진 업로드(AI 단계 나누기용 원본은 해당 없음)",
     "'언제 지우나'를 코드가 실제로 하는 일과 맞춘다. 지우지 않는 길은 지운다고 적을 수 없다.",
     "분석이 성공하면 올린 원본이 지워지나요?",
     "아니다. AnalysisOriginalProcessor는 임시 사본만 지우고, 업로드된 원본의 purge를 부르는 곳이 코드에 없다."),
    ("delete", "계정 삭제가 지우는 것과 막힐 수 있는 곳", ["del-rows", "fk-binding", "del-kept"],
     "purgeUserRows가 step_read 등 계정의 AI 판독 기록을 지운다(374~381행). 그런데 analysis_result_binding(V49)의 read_id·record_id 외래 키에는 ON DELETE가 없어, 이 표에 행이 있는 계정은 step_read·record 삭제가 외래 키 오류로 막힐 수 있다. 리워드를 받은 계정은 기록을 남기고 이름·계정 정보만 지운다(387~395행). 방침 6번 가의 '알려 둘 점'과 8번의 '지급 근거는 이름 없이 남는다'가 여기서 나왔다.",
     "삭제할 계정의 사용자 번호", "지워진 기록, 또는 외래 키 오류로 되돌려진 삭제",
     "방침이 '계정 삭제로 바로 지운다'고 말해도 되는지 코드로 확인한다.",
     "AI 단계 나누기를 쓴 계정의 삭제는 꼭 실패하나요?",
     "코드와 운영 DB의 외래 키 정의(ON DELETE 없음)로는 그렇게 읽히지만 운영에서 삭제를 실행해 확인하지는 않았다. 그래서 방침은 '끝까지 되지 않을 수 있다'로 적었다."),
    ("join", "온라인 모집: 연락처는 12월 1일에 지우고 연구 자료는 남긴다", ["campaign", "contact-erase", "contact-key", "contact-seal", "research-event", "archive-copy"],
     "동의 문구(campaign-20261113.json)는 연락처 폐기 시각(2026-12-01T00:00+09:00)과 기간을 정하지 않은 보존을 말한다. ParticipationPrivacy.eraseDueContacts가 1분마다 시각을 보고 지나면 participation_contact 전체와 암호 키 파일을 지운다. 연락처는 AES-GCM으로 암호화하고 키는 DB 밖 파일에 둔다. 연구 자료는 participation_research_event(임의 참여 번호만 키, 연락처·로그인 번호 제외)와 연구 폴더의 원본 복사본(ParticipationMediaArchive.copy, 해시 확인)에 남아 계정 삭제로 지워지지 않는다. 방침 8번의 근거다.",
     "모집에 신청한 사람의 이름·전화번호·이메일, 제출한 영상", "암호화된 연락처(12월 1일에 삭제), 연구 보관 자료(임의 참여 번호로만 구분)",
     "동의 문구와 방침이 같은 일을 말하는지, 지우는 것과 남기는 것이 코드와 맞는지 본다.",
     "계정을 삭제하면 모집에 제출한 영상이 지워지나요?",
     "연구 폴더의 복사본과 연구 이벤트는 지워지지 않는다. 지우고 싶으면 계정을 삭제하기 전에 메일로 요청해야 한다(방침 8번)."),
    ("login", "로그인·앱 모드: 시험용 이메일 로그인, 학습 전송 중단, 업로드 알림 권한", ["local-login", "local-switch", "app-mode", "app-perm"],
     "LocalAccountStore.signup은 이메일과 BCrypt(12) 해시만 저장한다. 가입은 auth.local-signup-allow 명단으로 제한하고 기능을 켜는 스위치는 auth.local-test-enabled다(운영은 2026-11-16 조회에서 enabled=true). recruitmentMode.ts의 RECRUITMENT_EVALUATION_MODE=true는 새 학습 동의와 '로보터블에 보내기'를 끈다(철회 경로는 남김). app.json에는 영상을 올리는 동안 알림창을 띄우는 포그라운드 서비스(dataSync) 권한이 있다. 방침 2번의 이메일 로그인 줄, 4번, 7번 가의 근거다.",
     "평가자의 이메일·비밀번호, 앱 빌드 설정", "해시로 저장된 계정, 학습 전송이 꺼진 앱",
     "방침이 '이메일을 받지 않는다'고 말하던 자리를 실제 수집과 맞춘다.",
     "'로보터블에 보내기'로 지금 새 영상을 보낼 수 있나요?",
     "RECRUITMENT_EVALUATION_MODE가 true라 newTrainingAllowed가 false를 돌려주므로 새로 켤 수 없다(recruitmentMode.ts 3행)."),
    ("backup", "백업 보호: 암호화한 사본, 풀 수 있는 키는 서버 밖", ["backup-doc"],
     "서버 스크립트(k15e109-db-backup)는 DB만 pg_dump로 받아 14일 지난 것을 지우고 age 공개키로 암호화한 사본을 따로 만든다. 비밀키는 서버에 없고 인프라 담당자 PC에만 있다(README 174~181행). 영상 파일은 DB 밖에 있어 이 백업에 들지 않는다. 방침 6번 다의 근거다. 스크립트는 확장자가 없어 읽기 화면에 고정하지 못해 같은 내용을 적은 README를 고정했다.",
     "DB 덤프", "암호화한 사본(서버, 운영 담당자 PC), 14일 뒤 삭제",
     "'백업을 PC에 둔다'는 문장이 '읽을 수 없다'는 약속과 같이 참인지 확인한다.",
     "백업을 풀 수 있는 키는 어디에 있나요?",
     "서버에는 암호화용 공개키만 있고 비밀키는 인프라 담당자 PC에만 있다(README 181행)."),
]

EDGES = [
    ("app", "server", "data_flow", ["app-upload", "proc-run"], "앱이 올린 원본을 서버가 내려받아 사진을 뽑는다."),
    ("server", "runpod", "data_flow", ["proc-reader", "reader-sheets"], "뽑은 사진을 합친 이미지가 RunPod 모델 요청에 담긴다."),
    ("runpod", "keep", "reading_order", ["ret-due"], "읽기가 끝난 뒤 올린 원본이 어떻게 되는지 이어 읽는다."),
    ("keep", "delete", "reading_order", ["del-rows"], "계정을 삭제하면 무엇이 지워지는지 이어 읽는다."),
    ("delete", "join", "reading_order", ["research-event"], "모집 참여자의 자료는 계정 삭제와 다르게 남는다."),
    ("join", "login", "reading_order", ["campaign"], "모집 참여 말고 로그인·앱 모드에서 바뀐 수집을 읽는다."),
    ("login", "backup", "reading_order", ["backup-doc"], "마지막으로 백업에 남는 정보와 보호 조치를 읽는다."),
]

LIMITATIONS = [
    "코드를 읽고 쓴 설명이다. 영상 삭제, 계정 삭제, RunPod 쪽 보관은 실행해 관찰하지 않았다. 계정 삭제가 막힌다는 읽기는 외래 키 정의에서 나온 추정이다.",
    "운영 서버 값은 2026-11-16 한국시간 낮에 읽기 전용으로 조회했고 이 자료의 코드 조각에 고정되지 않는다: READ_BACKEND=openai, READ_MODEL=Qwen/Qwen3.5-27B-FP8, READ_BASE_URL 호스트가 *.proxy.runpod.net, 업로드 세션 중 확정·미삭제 28건과 record_video 미삭제 0건, 시험용 이메일 로그인 enabled=true. 시간이 지나면 달라진다.",
    "RunPod 판독 서버가 있는 나라는 확인하지 못했다. 저장소의 실험 포드는 SECURE 클라우드 EU-RO-1로 만들었지만 운영 포드의 데이터센터 기록은 찾지 못했다.",
    "소스 파일이 바뀌면 고정 커밋의 원본을 읽는다. 읽음 표시는 승인이나 완료를 뜻하지 않는다.",
]


def main():
    sources = {}
    for sid, path, start, end, marker in SOURCES:
        raw = (ROOT / path).read_bytes()
        lines = raw.decode("utf-8").splitlines()
        assert 1 <= start <= end <= len(lines), (sid, path, start, end, len(lines))
        window = "\n".join(lines[start - 1:end])
        assert marker in window, (sid, path, start, end, marker)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start, "end_line": end}
    steps = []
    for idx, (sid, title, source_ids, explanation, input_, output, reason, question, answer) in enumerate(STEPS):
        steps.append({"id": sid, "title": f"{idx + 1}. {title}", "source_ids": source_ids, "explanation": explanation,
                      "input": input_, "output": output, "reason": reason, "question": question, "answer": answer,
                      "next": [STEPS[idx + 1][0]] if idx + 1 < len(STEPS) else []})
    edges = [{"from": a, "to": b, "kind": kind, "source_ids": ids, "explanation": text} for a, b, kind, ids, text in EDGES]
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    paths = sorted({s["path"] for s in sources.values()})
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--", *paths], cwd=ROOT, text=True).strip())
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {"schema_version": "1.0", "id": KEY, "title": "개인정보처리방침의 문장이 어느 코드·설정에서 나왔는지 따라 읽기",
              "jira_url": JIRA,
              "issues": [{"key": KEY, "url": JIRA, "relation": "이 작업"},
                         {"key": "S15P31E109-783", "url": "https://ssafy.atlassian.net/browse/S15P31E109-783", "relation": "원본 업로드 분석 도입"}],
              "snapshot": {"head": head, "dirty": dirty, "digest": digest, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
              "limitations": LIMITATIONS}
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest, "dirty" if dirty else "clean")


if __name__ == "__main__":
    main()
