"""S15P31E109-847의 고정 코드 읽기 자료를 생성한다."""
import hashlib
import json
import subprocess
from pathlib import Path

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-847"
PARTS = [
    ("host", "앱 서버 자원 재기", "tools/server_monitor/collect_server.py", "def cpu_percent(prev, cur):", "/proc/stat를 30초 간격으로 두 번 읽어 CPU 사용률과 빼앗긴 CPU(steal) 비율을 내고, 메모리·디스크는 /proc/meminfo와 statvfs로 잰다.", "/proc/stat, /proc/meminfo, statvfs('/')", "cpu_pct, steal_pct, mem_pct, disk_pct", "새 포트나 외부 에이전트 없이 표준 라이브러리만으로 잰다."),
    ("history", "24시간 기록", "tools/server_monitor/collect_server.py", "class History:", "30초 측정을 5분 칸으로 평균 내 288칸까지 보관하고, 칸이 닫힐 때 파일에 써서 재시작해도 이어진다.", "30초마다 잰 값", "5분 평균 점 목록(history)", "그래프와 점 격자가 같은 기록을 쓴다."),
    ("probe", "판독 Pod 응답 확인", "tools/server_monitor/collect_server.py", "def probe_reader(base_url, timeout=8):", "판독 주소에 키 없이 GET을 보내 401·200이면 켜짐, 404·502·연결 실패면 응답 없음으로 본다. 본문은 읽지 않는다.", "READER_BASE_URL", "up, code, ms, reason", "Runpod 키가 없어도 판독이 멈췄는지는 알 수 있다."),
    ("runpod", "Runpod Pod와 사용액", "tools/server_monitor/collect_server.py", "def billing_sums(records, now):", "시간 단위 청구 기록을 한국 시간 0시·월요일 0시 기준으로 더한다. Pod 목록은 collect_overview.py와 같은 기준으로 비용이 나가는 Pod만 고르고 판독 Pod를 표시한다.", "Runpod REST /v2/pods, /v2/billing", "usd_today, usd_week, pods[]", "키 값은 이 프로세스 밖으로 나가지 않고 오류는 HTTP 코드 뜻만 남긴다."),
    ("sql", "판독 처리 집계", "tools/server_monitor/collect_server.py", "SERVICE_SQL = r", "새 분석 경로 요청(recipe-steps-v1)의 상태별 수와 실패 이유, 진행 중 목록, 최근 끝난 8건을 읽는다. 이전 경로는 analysis_result_binding에 없는 step_read만 센다.", "robotable_service.request, app_service.step_read", "by_state, failed_by_code, legacy, speed", "새 경로 실패는 step_read가 생기지 않아 기존 통계가 세지 못했다."),
    ("combine", "세 숫자로 합치기", "tools/server_monitor/collect_server.py", "def combine_processing(svc, app):", "두 경로를 더해 진행 중·성공·실패를 만들고 원래 값도 함께 남긴다.", "새 경로·이전 경로 집계", "running, succeeded, failed", "화면은 합계를 크게, 출처별 값은 작게 보인다."),
    ("view", "화면 정리와 수집 실패", "tools/admin_dashboard/server_view.js", "function prepare(raw, loadError, now) {", "server.json을 구역별 성공·실패로 나누고, 3분 넘게 새로 쓰이지 않았으면 모든 구역을 수집 실패로 바꾼다.", "live/server.json, 지금 시각", "구역별 {state, error, 값}", "오래된 값이나 예시 값을 지금 값처럼 보이지 않게 한다."),
    ("mount", "15초마다 다시 그리기", "tools/admin_dashboard/server_view.js", "function mount(host, mode) {", "읽기·그리기·연결을 15초마다 반복하고 화면을 떠나면 타이머와 그래프 감시를 정리한다.", "app.js가 넘긴 칸과 보기 종류", "「한눈에」 위젯 또는 「자세히」 벤토", "처음 한 번만 등장 움직임을 보인다."),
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
    lesson = {"schema_version": "1.0", "id": KEY, "title": "서버 화면이 실제 서버·판독 Pod·판독 처리 값을 모아 보여 주는 경로",
              "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
              "snapshot": {"head": head, "dirty": False, "digest": digest, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
              "limitations": ["코드 경로, 단위 시험, 운영 서버 설치 뒤 실제 server.json으로 확인한 설명이다. 24시간 그래프는 설치 시점부터 채워진다.",
                              "소스 파일이 바뀌면 고정 커밋의 원본을 읽는다. 읽음 표시는 승인이나 완료를 뜻하지 않는다."]}
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest)

if __name__ == "__main__":
    main()
