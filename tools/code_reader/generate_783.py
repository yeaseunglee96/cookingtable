"""S15P31E109-783의 고정 코드 읽기 자료를 생성한다."""
import hashlib
import json
import subprocess
from pathlib import Path

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-783"
PARTS = [
    ("app", "앱의 영상 분석 시작", "apps/cooking_app/src/app/analyze.tsx", "await sendRecipeAnalysis(rec, draftUri, setDetail);", "선택한 원본 영상을 서버 기록과 연결하고 업로드를 시작한다.", "로그인한 사용자·영상 URI", "분석 상태 화면으로 이동", "사용자 입력부터 서버 작업까지 이어지는 시작점이다."),
    ("upload", "중단 가능한 원본 업로드", "apps/cooking_app/src/lib/upload.ts", "export async function sendRecipeAnalysis(", "원본을 업로드 세션으로 전송한 뒤 레시피 분석 작업을 만든다.", "기록 ID·원본 영상", "업로드 참조·작업 ID", "서버가 실제 원본을 분석할 수 있도록 한다."),
    ("job", "AWS 작업의 요청 전달", "services/request-service/src/main/java/com/robotable/service/RecipeJobSupervisor.java", "final class RecipeJobSupervisor", "요청 상태를 관리하고 app-service의 내부 분석 경로로 원본 참조를 전달한다.", "사용자 작업·업로드 참조", "처리 상태·결과 참조", "앱을 닫아도 작업 진행 상태가 서버에 남는다."),
    ("processor", "27B 분석과 결과 검증", "services/app-service/src/main/java/com/robotable/app/AnalysisOriginalProcessor.java", "Map<String, Object> process(@RequestHeader", "원본 길이·해시를 검사하고 1fps 프레임을 추출해 StepReader에 전달한다. 저장된 초별 라벨을 검증한 뒤 산출물을 게시한다.", "원본·작업 ID·기록 ID", "라벨 로그·분석 산출물", "누락된 1fps 라벨을 완료로 표시하지 않는다."),
    ("reader", "27B 프레임 판독", "services/app-service/src/main/java/com/robotable/app/StepReader.java", "Map<String, Object> readSteps(", "OpenAI 호환 27B 경로에서 프레임 묶음과 앞선 관찰을 보내 단계·레시피를 만든다.", "초별 프레임·이전 관찰", "초별 판독·요리 단계", "긴 영상에서도 앞선 맥락을 전달한다."),
    ("result", "앱에서 저장 결과 확인", "apps/cooking_app/src/app/analysis-status.tsx", "export default function AnalysisStatusScreen()", "서버 작업 상태를 확인하고 저장된 산출물로 결과 화면을 복원한다.", "작업 ID·기록 ID", "진행 상태·단계 결과", "결과를 단말의 일시 상태에만 의존하지 않는다."),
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
    lesson = {"schema_version": "1.0", "id": KEY, "title": "원본 영상이 27B 분석과 저장 결과로 이어지는 경로",
              "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
              "snapshot": {"head": head, "dirty": False, "digest": digest, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
              "limitations": ["코드 경로와 단위 검사에 근거한 설명이다. 실제 Runpod L40 처리와 AWS 1fps 저장은 아직 검증하지 않았다.",
                              "소스 파일이 바뀌면 고정 커밋의 원본을 읽는다. 읽음 표시는 승인이나 완료를 뜻하지 않는다."]}
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest)

if __name__ == "__main__":
    main()
