# 로컬 운영 관측실

Python 3.10+ 표준 라이브러리만 필요합니다. 저장소 루트에서:

```sh
python tools/coordination_dashboard/server.py --port 8778
```

화면: http://127.0.0.1:8778/

3초마다 상태 원본을 읽고 화면을 갱신합니다. Git은 10초 캐시로 로컬 checkout과 마지막 fetch의 origin/master를 비교하며 fetch/pull·stash·checkout·push를 하지 않습니다. 이 PC에서 서버가 실행 중이어야 열립니다. 외부 호스팅은 없습니다.

- 연구 상태: `experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/live_status.json` 및 `runs/`의 완료/실패/진행 원본.
- 연구 입력 전환: `sources.json`의 등록된 연구 폴더와 active 값을 읽습니다. 현재 AI100(-200)이 active이며, 이전 검수16/원본8(-193) 이력도 별도 세트로 보존합니다. 실행 ID가 같아도 source ID로 분리하며 각 지표에 세트 이름을 표시합니다. 서버 코드 수정 없이 sources 설정 변경이 반영됩니다.
- Spring 준비: `docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/live_status.json`, `contract_cases.json`, `observation_events.jsonl`.
- 구조/결정: 이 폴더의 `plan.json`을 수정하면 자동 반영됩니다. 서비스 노드의 구현 여부는 직접 검증한 근거로만 바꿉니다.
- 조율 상태: 이 폴더 `live_status.json`. 역할 상태는 마지막 근거 시각을 함께 표시하며 10분 이상 지나면 최신성 확인을 표시합니다. 진행 파일이 오래되면 실제 프로세스 생존을 보장하지 않습니다.
- Jira와 세션: `jira_snapshot.json`, `session_snapshot.json`은 Codex 연결 도구의 마지막 조회 스냅샷입니다. 파일 polling이 원격 Jira를 직접 갱신하는 것은 아닙니다.

상태 파일은 임시 파일 작성 후 atomic replace로 갱신합니다. 진행률의 단위/범위를 반드시 함께 기록합니다. 완료/실패 영수증은 오래된 진행 상태보다 우선합니다. 캐시 재생 성공을 원본 디코딩·전체 처리속도·운영 모델 채택으로 확대하지 않습니다.

`/api/state`는 읽기 전용 관측, `/api/run?id=...`는 등록된 실행 폴더의 명시적 JSON 파일만 제공합니다. 임의 경로 읽기·디렉터리 목록·명령 실행·수정 API는 없습니다. 서버는 127.0.0.1에만 바인딩하고 Host/Origin을 확인합니다. `.env`·토큰·인증정보를 상태/구조 원본에 기록하지 않습니다.

글꼴은 번들 Pretendard Variable입니다. 라이선스는 `OFL.txt`입니다.

검증: `python -m unittest discover -s tools/coordination_dashboard -p 'test_*.py'`. 브라우저 검증은 `verify.cjs`(이 PC에 이미 설치된 Playwright/Edge 사용)입니다.

Jira: S15P31E109-199, 대표 Story -29, 관련 조율 -198. 로컬 미커밋·원격 미공유 상태이며 서버/DB 구현을 뜻하지 않습니다.
