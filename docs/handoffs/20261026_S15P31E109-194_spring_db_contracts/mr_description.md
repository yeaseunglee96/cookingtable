## 문제

연구 결과를 사용자 서비스로 연결할 때 소유 권한, 작업 재시도·완료 상태, 결과 공개와 단계 교체의 경계가 필요합니다. S2의 적응 선별은 이전 판독 결과에 의존하므로 정적 CSV 연결만으로 교체 호환을 보장할 수 없습니다.

관련 Jira: [S15P31E109-194](https://ssafy.atlassian.net/browse/S15P31E109-194). 실제 구현 전 준비 자료를 공유하는 중간 MR입니다.

## 동작과 변경

- 영상 등록→분석 요청→진행·오류 확인→결과 내보내기의 API·소유 관계·버전 호환 계약을 제안했습니다. 실제 API·DDL·adapter는 구현하지 않았습니다.
- S1 예측 전용 투영, 전체 OID·클립 시간 매핑, S2의 reader callback label/None, 요청 정수 초와 실제 decoded PTS·pixel hash의 구분을 명시했습니다.
- oracle/live/replay를 분리하고 reader 모델·prompt·context 변경 시 b1 선별 경로도 무효화하도록 제안했습니다. 실행 중 버전은 고정하고 복원은 검증된 새 run으로 처리합니다.
- 연구 원본7개의 SHA와 파일 존재 시점을 보존했습니다. S2 greedy와 AI100 최대 대응 수 평가는 동등 지표로 합치지 않습니다.
- 따라 읽기 참조 JSON3개를 scoped LF 규칙으로 고정해 Git 체크아웃 뒤에도 SHA가 일치하도록 수정했습니다. 다른 팀원의 S2 코드·CSV는 수정하지 않았습니다.

## 검증

- `launch_minimum.md` strict 검사: 오류0·경고0. 공용 P renderer와 embedded Pretendard를 사용했습니다.
- Edge 데스크톱1440·모바일390: 문서 전체 가로 넘침·JavaScript 오류0. 첫 화면과 도식을 시각 확인했으며 모든 줄과 실제 인쇄물 검사는 아닙니다.
- 따라 읽기 원본3개: SHA·줄 범위·API200·로컬 화면 확인. 최초 Node24 fetch parser 중단은 기록하고 Python urllib로 별도 재확인했습니다.
- `5cecf967c4f622d11a94f4798e9a2122e059f2a2`의 `git cat-file --filters` 결과3개가 lesson SHA와 일치하고 CRLF0입니다. 기존19사례 바이트는 유지했습니다.
- 본인 경로만 private index로 커밋해 공유 master checkout/index를 유지했습니다. 이미지 LFS5개는 원격 fetch 후 SHA256을 확인했습니다.

## 남은 일과 의존성

- 인증 방식·출시 형태·영상 저장 책임·모델 품질 수락 기준은 미결정입니다. 이 결정 이후 실제 구현 작업이 필요합니다.
- 기존19사례, 출시 L01~L07, S2 교체 X01~X08은 준비 사례입니다. 실제 API·DB·adapter 수락시험과 모델 호출은0회이며 X01~X08의 증거는 모두 null입니다.
- AI100과 현재 S2 입력의 직접 호환은 검증하지 않았습니다. 원본 동시 변경 시 새 snapshot과 호환 검증이 필요합니다.
- 원격 MR 본문을 직접 읽지 못했습니다. 줄바꿈을 포함한 갱신 요청의 서버 수락과 실제 화면 렌더링·기존 자동 종료 구문의 제거 여부는 구분해 보고합니다.
- 이 MR은 병합하지 않았으며 Jira 완료 조건을 충족했다고 판단하지 않습니다.

## 리뷰 요청과 읽기 자료

소유·작업 제어·단계 입출력·캐시 무효화·복원 경계가 서비스 책임에 맞는지 검토해 주세요. 구현·성능·출시 수락의 증거로 해석하지 말아 주세요.

- [출시 API·데이터 계약](docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/launch_minimum.md)
- [S2 구조화 교체 계약](docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/stage_adapter_contract.json)
- [실제 원본 관측](docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/s2_observed_contract.json)
- [줄바꿈 검증 기록](docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/line_ending_verification.json)
- [코드 따라 읽기](http://127.0.0.1:8766/read/S15P31E109-194): 저장소에서 `python tools/code_reader/server.py --port 8766` 실행 후 여는 로컬 화면입니다. 읽음 표시가 이해·승인·Jira 완료를 의미하지 않습니다.

## 본문 전달 방식

이 원본의 개행을 literal `\n`으로 바꿔 기존 MR의 description push option에 전달합니다. [GitLab 공식 문서](https://docs.gitlab.com/topics/git/commit/#newlines-in-push-option-values)는 이 값을 서버가 개행으로 변환한다고 설명합니다. 설치된 서버의 실제 표시를 읽어 확인한 결과는 아닙니다.
