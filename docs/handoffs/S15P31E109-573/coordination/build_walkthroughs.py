"""Pin the current reviewable checkpoint, including immutable Git blob hashes."""
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/code_reader"))
from server import validate_lesson

def build(key, title, refs, limits):
    if len(sys.argv) > 1 and sys.argv[1] != key:
        return
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    sources, steps = {}, []
    for ident, path, marker, explanation, output in refs:
        raw = subprocess.check_output(["git", "show", f"{head}:{path}"], cwd=ROOT)
        lines = raw.decode("utf-8").splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[ident] = dict(path=path, commit=head, sha256=hashlib.sha256(raw).hexdigest(), start_line=start, end_line=min(start+65, len(lines)))
        steps.append(dict(id=ident, title=explanation.split(".")[0], source_ids=[ident], explanation=explanation,
                          input="사용자가 선택한 영상·판독·검수 상태", output=output,
                          reason="명시적 응답과 아직 확인하지 않은 상태를 구분하고 변경 근거를 남깁니다.",
                          question="이 자료가 운영 배포와 전체 QA 완료를 뜻하나요?", answer="아니요. 고정된 구현 체크포인트이며 아래 미검증 항목을 확인해야 합니다.", next=[]))
    for i in range(len(steps)-1): steps[i]["next"]=[steps[i+1]["id"]]
    edges=[dict(from_=steps[i]["id"],to=steps[i+1]["id"],kind="reading_order",source_ids=[steps[i]["id"],steps[i+1]["id"]],explanation="동작의 저장 구조와 검증을 이어 읽습니다.") for i in range(len(steps)-1)]
    for e in edges: e["from"]=e.pop("from_")
    digest=hashlib.sha256(json.dumps(dict(sources=sources,steps=steps,edges=edges),sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    lesson=dict(schema_version="1.0",id=key,title=title,jira_url=f"https://ssafy.atlassian.net/browse/{key}",
                issues=[dict(key=key,relation="implements")],snapshot=dict(head=head,dirty=False,digest=digest,mode="commit-blob-hashes"),
                sources=sources,steps=steps,edges=edges,limitations=limits,
                action=dict(type="code_reading.open",method="GET",href=f"/read/{key}",walkthrough_id=key,snapshot_digest=digest))
    validate_lesson(lesson)
    out=ROOT/f"tools/code_reader/lessons/{key}.json"
    temporary=out.with_suffix(".tmp")
    temporary.write_text(json.dumps(lesson,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temporary.replace(out)
    print(key, head, digest)

build("S15P31E109-573","카드 없이 남기는 검수와 원본 구간·복구 검증",[
    ("consent","services/app-service/src/main/java/com/robotable/app/UsageConsentApi.java","class UsageConsentApi", "후기와 영상·음성의 활용 동의를 따로 받습니다. 기본 미응답과 명시 동의·철회를 구분하며 문안 버전과 요청 이력을 보존합니다.","목적별 현재 상태와 불변 동의 이력"),
    ("cohort","services/app-service/src/main/java/com/robotable/app/ReviewCohortApi.java","class ReviewCohortApi", "판독 모델과 설정이 같은 집단을 나눠 최초 검수 응답을 집계합니다. 문제 프레임 비율은 실제 구간과 프레임 근거가 있는 부분 표본에 한정합니다.","기간·분모·미응답·설정 미상과 부분 표본의 구분"),
    ("email","services/auth-service/src/main/java/com/robotable/auth/EmailAccounts.java","class EmailAccountsApi", "이메일 가입·확인·로그인·비밀번호 복구를 처리합니다. 실제 발송 설정이 없으면 기능을 사용 가능하다고 표시하지 않습니다.","일회용 확인 토큰·공유 IP 제한·발송함 복구"),
    ("start","services/app-service/src/main/java/com/robotable/app/ReviewApi.java","ResponseEntity<Map<String,Object>> startReading", "소유자가 판독별 최초 검수를 시작합니다. 카드·리워드는 필요하지 않고 후속 검수는 이전 완료와 연결합니다.","최초 생성 201·동일 재시도 200·다른 최초 중복 409"),
    ("events","services/app-service/src/main/java/com/robotable/app/ReviewApi.java","private ResponseEntity<Map<String,Object>> append", "명시 수락·수정·불만족·재라벨 이력을 분리합니다. 원본 단계와 직접 비교하고 요청 식별자로 응답 유실 뒤 재시도를 처리합니다.","불변 이벤트와 revision·판독 버전 관계"),
    ("metrics","services/app-service/src/main/java/com/robotable/app/ReviewMetricsApi.java","Map<String,Object> summary", "응답 집계의 기간과 최초 세션 분모를 고정합니다. 특정 판독을 지정하지 않은 혼합 집계에서는 만족 품질 수치를 null로 둡니다.","고유 사용자·미응답·후속 세션과 버전 메타데이터"),
    ("frames","services/app-service/src/main/java/com/robotable/app/ReviewFrameEvidenceApi.java","Map<String,Object> inspect", "동의된 export의 바이트와 PTS를 검증합니다. 원본 파일과 실제 모델 입력의 동일성은 별도이며 문제 구간은 세션 전체의 프레임 합집합으로 계산합니다.","검증된 파일 프레임 수·범위와 unverified 모델 연결"),
    ("integrity","services/app-service/src/main/resources/db/migration/V32__review_event_integrity.sql","-- Reject", "이벤트 선행 종류·소유자·완료와 revision 연결을 DB에서도 보호합니다. 기존 행과 충돌하면 마이그레이션을 중단하고 원문을 보존합니다.","V31 개별 시험 통과·최종 전체 회귀 미완료"),
    ("recovery","services/app-service/src/test/java/com/robotable/app/ReviewRecoveryIntegrationTest.java","class ReviewRecoveryIntegrationTest", "격리 PostgreSQL과 실제 HTTP로 동시 요청·응답 유실·서비스 재시작을 시험합니다. 합성 데이터이며 운영 장애 시험은 아닙니다.","단일 세션·단일 수락 이벤트의 복구"),
    ("evidence","docs/handoffs/S15P31E109-573/backend/recovery.md","#", "실행한 복구 시험과 미검증 경계를 기록합니다. 새 DB 테스트와 운영 배포를 구분합니다.","시험 조건·관측 결과·남은 작업")
], ["운영 DB는 V20이며 새 API와 마이그레이션은 미배포입니다.","원본 파일 디코딩은 모델 입력 바이트 동일성을 증명하지 않습니다.","단가 환산은 청구서 대조한 실제 완전원가가 아닙니다.","전체 앱·실기기·개인 영상 운영 E2E의 최종 상태는 최신 QA 기록을 확인해야 합니다."])
build("S15P31E109-574","명시 수락·문제 구간·재시도 앱 흐름",[
    ("draft-replace","apps/cooking_app/src/lib/state.tsx","const confirmReplaceDraft", "작성 중인 단계를 다른 영상으로 바꾸기 전에 명시적으로 확인합니다. 취소·동시 요청·확인 대기 중 초안 변경은 교체 승인으로 처리하지 않습니다.","기존 초안 보존 또는 현재 초안에 대한 명시 교체"),
    ("camera-permission","apps/cooking_app/src/app/capture.tsx","AppState.addEventListener", "카메라 권한을 반복 거부해 OS 요청창을 열 수 없으면 설정으로 안내합니다. 설정에서 돌아왔을 때 실제 권한을 다시 조회해 촬영 화면을 복구합니다.","거부·설정 복귀·조회 실패를 구분한 화면"),
    ("preparation","apps/cooking_app/src/app/analyze.tsx","export default function", "자동 판독과 직접 나누기의 준비 안내를 구분합니다. 실측하지 않은 남은 초와 수동 경로의 정확도 향상 주장을 표시하지 않습니다.","실제 준비 상태에 맞는 안내"),
    ("name-undo","apps/cooking_app/src/app/result.tsx","이름만 되돌리기", "열려 있는 수정 패널에서 이름만 열기 전으로 되돌립니다. 구간 구조가 달라지면 되돌리기를 제한하며 복구해도 확인 상태를 자동 수락으로 바꾸지 않습니다.","이름 복구와 미확인 상태 유지"),
    ("consent","apps/cooking_app/src/components/UsageConsent.tsx","export function UsageConsent", "만족 응답과 별개로 후기 및 영상 활용 여부를 선택하고 철회합니다. 실패나 응답 유실을 동의 완료로 표시하지 않습니다.","별도 선택과 확인 가능한 서버 접수 상태"),
    ("email","apps/cooking_app/src/app/email-action.tsx","export default function EmailAction", "메일 링크의 확인·암호 변경을 처리합니다. 토큰 누락과 암호 불일치를 안내하고 성공 응답 후에만 완료를 표시합니다.","확인 또는 복구 결과와 로그인 안내"),
    ("result","apps/cooking_app/src/app/result.tsx","export default function Result", "결과에서 검수하고 카드 저장 없이 마칠 수 있습니다. 무수정 수락과 수정 후 완료, 미확인 건너뛰기를 구분합니다.","명시적인 완료와 수정 내용"),
    ("feedback","apps/cooking_app/src/components/ReviewFeedback.tsx","export function ReviewFeedback", "재생 중인 장면에서 문제 구간과 자유 의견을 남깁니다. 재라벨 요청 접수와 실제 실행을 구분합니다.","겹칠 수 있는 초 구간·의견·요청"),
    ("record-delete","apps/cooking_app/src/lib/deleted.ts","export function afterDelete", "기록 삭제를 다른 기기에도 알리도록 보낼 목록에 보존하고 서버의 삭제 표시를 복원에 반영합니다. 기기 전체 지우기와 계정 기록 하나 삭제를 구분합니다.","재전송 대기와 삭제된 기록의 재등장 방지"),
    ("record-sync","apps/cooking_app/src/lib/syncqueue.ts","export function settleRun", "전송 시작 때와 끝날 때의 내용을 비교합니다. 전송 중 바뀐 이름과 동의는 다시 보내며 이미 삭제된 기록은 대기열에 되살리지 않습니다.","전송 중 사용자 수정 보존"),
    ("queue","apps/cooking_app/src/lib/reviewqueue.ts","type PendingReview", "검수 요청 식별자와 대기 내용을 기기에 보관합니다. 실제 계정 소유권을 확인하고 실패한 요청을 같은 ID로 재시도합니다.","서버 접수 또는 기기 보관 상태"),
    ("decision","apps/cooking_app/src/lib/reviewdecision.ts","export", "내용 동일성과 단계 확인 상태를 따로 판정합니다. 수정 후에는 확인을 다시 요구합니다.","무수정과 수정 완료를 분리하는 판정"),
    ("evidence","docs/handoffs/S15P31E109-574/progress.md","#", "앱 시험의 입력과 실제 HTTP 접수를 기록합니다. 합성 판독과 실제 사용자 영상, CSS 모사와 실기기를 구분합니다.","타입·회귀 검사 및 화면 시험 기록")
], ["이 소스는 커밋 스냅샷이며 작업 중 후속 변경이 있을 수 있습니다.","실기기·최신 APK 설치·개인영상 운영 판독은 별도 검증입니다.","Luna 관측은 실제 5060 사용자의 만족도를 증명하지 않습니다."])
