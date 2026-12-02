"""S15P31E109-839(영상 길이 비례 포인트)의 고정 코드 읽기 자료를 생성한다."""
import hashlib
import json
import subprocess

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-839"
MIG = "services/app-service/src/main/resources/db/migration/V52__time_points.sql"
PARTS = [
    ("campaign", "캠페인에 금액 방식 칸을 더한다", MIG, "ALTER TABLE reward.campaign",
     "reward_unit(won_per_video / points_per_hour)과 points_per_hour, points_spent를 더한다. 기존 캠페인은 기본값 won_per_video라 그대로다. 시간 비례 캠페인은 base_points·step_bonus가 0이어야 하고 budget은 포인트 상한이다.",
     "기존 reward.campaign 행", "금액 방식이 고정된 캠페인", "원화가 움직이지 않는 캠페인을 DB 제약으로 보장한다."),
    ("ledger", "원화와 다른 포인트 장부", MIG, "CREATE TABLE reward.point_account",
     "point_account(pending·confirmed)와 행 추가만 되는 point_ledger를 새로 만든다. 출금·이전 종류는 없다.",
     "없음(새 표)", "사람별 포인트 잔액과 이동 기록", "원화 장부 reward.account·reward.ledger와 섞이지 않게 한다."),
    ("approve", "승인 때 영상 길이로 포인트 계산", MIG, "CREATE OR REPLACE FUNCTION reward.approve",
     "시간 비례 캠페인이면 reward.time_points(duration_s, points_per_hour) = round(초 × 비율 / 3600, 6)을 point_ledger에 적립하고 submission.time_points에 남긴다. 원화 캠페인은 V11 본문 그대로 간다.",
     "심사 중 제출(duration_s는 서버가 request-service에서 옮겨 적은 길이)", "time_points, 캠페인 points_spent", "21분 영상은 350p가 된다."),
    ("release", "보류가 끝나면 확정, 동의 철회면 회수", MIG, "CREATE OR REPLACE FUNCTION reward.release_due",
     "V37 본문에 갈래 하나를 더한다. 시간 비례 제출은 pending → confirmed로 옮기고, 학습 동의가 철회됐으면 revoke가 포인트와 캠페인 사용량을 돌려놓는다.",
     "승인 뒤 hold_days가 지난 제출", "확정 포인트 또는 회수", "원화와 같은 보류·회수 규칙을 따른다."),
    ("api", "앱이 받는 포인트 요약", "services/app-service/src/main/java/com/robotable/app/RewardApi.java", "Map<String, Object> timePoints(UUID user)",
     "GET /rewards/me 에 time_points{pending, confirmed, video_seconds, exchange_rate:null}을 더하고, 제출 행마다 duration_s·time_points·reward_unit을 붙인다.",
     "로그인한 사용자", "JSON time_points", "환산 비율은 아직 없으므로 null로 명시한다."),
    ("admin", "운영자가 시간 비례 캠페인을 만든다", "services/app-service/src/main/java/com/robotable/app/RewardAdmin.java", "boolean perHour()",
     "POST /admin/rewards/campaigns 에 reward_unit=points_per_hour를 주면 base_points 없이 만들고 비율은 기본 1000이다. 승인 응답은 points(원)와 time_points(p)를 따로 준다.",
     "운영자 요청 본문", "캠페인 행, 승인 결과", "편당 원 캠페인을 만드는 기존 요청은 그대로 동작한다."),
    ("app", "앱이 p로만 보여 주는 셈", "apps/cooking_app/src/lib/timepoints.ts", "export function pointsFor(",
     "서버와 같은 셈으로 미리보기를 만들고, 화면에는 반올림한 p만 쓴다. TIME_POINTS_DESIGN 한 줄로 디자인 안 A·B·C를 바꾼다.",
     "/rewards/me 응답", "요약·내역 줄·안내 문구", "원(₩) 표시와 받기 버튼은 시간 비례 포인트에 붙지 않는다."),
    ("screen", "내 포인트 화면", "apps/cooking_app/src/app/points.tsx", "const timeOn = showsTimePoints(me)",
     "시간 비례 포인트가 있으면 요약·환산 미정 안내·영상별 내역을 그린다. 원화가 남은 사람만 기존 원화 카드와 받기를 계속 본다.",
     "요약 값", "화면", "진행 중 모집(원) 사용자의 화면은 바뀌지 않는다."),
    ("tests", "서버 시험", "services/app-service/src/test/java/com/robotable/app/TimePointsIntegrationTest.java", "void approvingCountsTheVideoBySecondsIntoAPointBalanceNotWon()",
     "임시 PostgreSQL에서 실제 HTTP로 21분=350p, 125.5초=34.861111p, 동의 철회 회수, 포인트 상한, 원화 장부 무변화, 대사 정상을 확인한다.",
     "가짜 request-service가 알려 준 영상 길이", "통과/실패", "기존 원화 시험(RewardIntegrationTest 등)도 그대로 돌린다."),
]


def main():
    sources, steps = {}, []
    for idx, (sid, title, path, marker, explanation, input_, output, reason) in enumerate(PARTS):
        raw = (ROOT / path).read_bytes()
        lines = raw.decode("utf-8").splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start, "end_line": min(start + 24, len(lines))}
        steps.append({"id": sid, "title": f"{idx + 1}. {title}", "source_ids": [sid], "explanation": explanation,
                      "input": input_, "output": output, "reason": reason,
                      "question": "이 단계에서 어떤 값이 다음 단계로 넘어가나요?", "answer": output,
                      "next": [PARTS[idx + 1][0]] if idx + 1 < len(PARTS) else []})
    edges = [{"from": PARTS[i][0], "to": PARTS[i + 1][0], "kind": "data_flow", "source_ids": [PARTS[i][0]],
              "explanation": f"{PARTS[i][1]}의 결과가 {PARTS[i + 1][1]}로 이어진다."} for i in range(len(PARTS) - 1)]
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {"schema_version": "1.0", "id": KEY, "title": "영상 길이에 비례하는 포인트(1시간 1,000p)를 원화와 다른 장부에 쌓는 경로",
              "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
              "snapshot": {"head": head, "dirty": False, "digest": digest, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
              "limitations": ["임시 DB 시험과 앱 단위 시험에 근거한 설명이다. 운영 DB에 V52를 적용하지 않았고, APK·실기기 화면은 확인하지 않았다.",
                              "디자인 안은 사용자가 11/16에 골랐다(요약 C, 내역 A, 안내 B, 신청 C)."]}
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest)


if __name__ == "__main__":
    main()
