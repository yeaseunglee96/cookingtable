"""S15P31E109-795의 고정 코드 읽기 자료를 생성한다."""
import hashlib
import json
import subprocess
from pathlib import Path

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-795"
PARTS = [
    ("install", "앱 시작 때 한 번 연결", "apps/cooking_app/src/lib/bgSplit.ts", "export function startKeepAlive()", "headless 작업 SplitKeepAlive를 등록하고 splitJobs를 구독한다. -792 끝 알림이 이 실행을 건너뛰도록 주인 함수를 넘긴다.", "앱 시작(_layout.tsx)", "splitJobs 구독, 동작 줄이기 값", "서비스의 JS 작업이 앱 실행과 같은 수명을 갖게 한다."),
    ("job", "단계 나누기 실행을 따라가기", "apps/cooking_app/src/lib/bgSplit.ts", "function onJob()", "자동 나누기가 실제 전송을 시작하면 서비스를 켜고, 전송 % 변화마다 알림을 다시 그린다. end=sent면 서버 조회로 넘어가고 다른 끝은 끝 알림을 남긴다.", "splitJobs의 stage·detail·end", "start/update/finish 호출", "-783 업로드와 -792 화면은 바꾸지 않고 바깥에서 따라간다."),
    ("notice", "알림 문구와 예상 완료 시각", "apps/cooking_app/src/lib/bgnotice.ts", "export function uploadNotice(", "전송 속도로 남은 전송 시간을, 영상 1분당 20초 가정으로 분석 시간을 더해 예상 시각을 만든다. 동작 줄이기면 움직이는 막대와 시계를 끈다.", "detail 문구, 시작 시각, 동작 줄이기", "제목·본문·막대·링크·닫힘 문구", "순수 함수라 시험으로 문구를 고정한다."),
    ("follow", "전송 뒤 서버 단계 조회", "apps/cooking_app/src/lib/bgSplit.ts", "async function follow(r: Run)", "10초마다 상태 화면과 같은 reconcilePointer로 서버 상태를 읽고 2~4단계 알림을 그린다. 끝나거나 1시간이 지나면 끝 알림을 남기고 멈춘다.", "recordId, 현재 계정 토큰", "서버 단계 알림, 끝 알림", "계정이 바뀌면 다른 계정의 작업을 보여 주지 않는다."),
    ("service", "Android 포그라운드 서비스", "apps/cooking_app/modules/split-keepalive/android/src/main/java/expo/modules/splitkeepalive/SplitKeepAliveService.kt", "class SplitKeepAliveService : HeadlessJsTaskService()", "dataSync 포그라운드 서비스로 알림을 띄우고 headless JS 작업을 시작한다. 앱을 밀어 닫거나 시간 한도에 걸리면 멈췄다고 알리고 끝낸다.", "JS가 넘긴 알림 내용", "상태 표시줄 진행 알림, wake lock", "RN은 백그라운드에서 JS 타이머를 멈추므로 headless 작업이 있어야 조회가 이어진다."),
    ("ios", "iOS의 짧은 백그라운드 시간", "apps/cooking_app/modules/split-keepalive/ios/SplitKeepAliveModule.swift", "public final class SplitKeepAliveModule: Module", "beginBackgroundTask로 iOS가 허용하는 짧은 시간만 요청한다. 진행 알림과 백그라운드 서버 조회는 없다.", "start/finish 호출", "백그라운드 시간 요청과 반납", "iOS에서 가능한 범위를 정확히 표시한다."),
    ("tests", "문구와 계산 시험", "apps/cooking_app/tests/bgnotice.test.ts", "test(\"during the upload the finish time", "전송 속도·분석 가정·서버 eta·동작 줄이기·끝 알림을 고정값으로 확인한다.", "고정 시각과 진행률", "기대 문구", "실기기 없이 확인할 수 있는 범위를 시험으로 남긴다."),
]

def main():
    sources, steps = {}, []
    for idx, (sid, title, path, marker, explanation, input_, output, reason) in enumerate(PARTS):
        raw = (ROOT / path).read_bytes()
        lines = raw.decode("utf-8").splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start, "end_line": min(start + 19, len(lines))}
        steps.append({"id": sid, "title": f"{idx + 1}. {title}", "source_ids": [sid], "explanation": explanation,
                      "input": input_, "output": output, "reason": reason,
                      "question": "이 단계에서 어떤 값이 다음 단계로 넘어가나요?", "answer": output,
                      "next": [PARTS[idx + 1][0]] if idx + 1 < len(PARTS) else []})
    edges = [{"from": PARTS[i][0], "to": PARTS[i + 1][0], "kind": "data_flow", "source_ids": [PARTS[i][0]],
              "explanation": f"{PARTS[i][1]}의 결과가 {PARTS[i + 1][1]}로 이어진다."} for i in range(len(PARTS) - 1)]
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {"schema_version": "1.0", "id": KEY, "title": "원본 영상 전송과 분석 대기를 백그라운드에서 이어 가는 경로",
              "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
              "snapshot": {"head": head, "dirty": False, "digest": digest, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
              "limitations": ["코드 경로와 단위 시험에 근거한 설명이다. Kotlin·Swift 컴파일, APK 빌드, 실기기 백그라운드 동작은 이 PC에 JDK·Android SDK·Xcode가 없어 확인하지 못했다.",
                              "소스 파일이 바뀌면 고정 커밋의 원본을 읽는다. 읽음 표시는 승인이나 완료를 뜻하지 않는다."]}
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest)

if __name__ == "__main__":
    main()
