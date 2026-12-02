# AI100 정답 초안(Claude 블라인드 라벨)

**상태: 129클립 중 66클립 완료(사람 검수 전 AI 초안).** 남은 63클립은 다음 실행에서 이어서 라벨링한다.

이 폴더의 `<clip>.claude.csv`는 Claude(claude-opus-5-5, Claude Code)가 영상 프레임만 보고 만든 구간 라벨이다. Gemini·Luna 라벨을 채점할 정답으로 쓰려고 만들었다. 사람이 검수하지 않았으므로 `labels_<작성자>.csv`나 합의본 `labels.csv`가 아니다.

## 완료 목록

[finished_clips.csv](finished_clips.csv)에 완료한 66클립이 한 줄씩 있다.

| 열 | 뜻 |
|---|---|
| `clip` | `ai100-<clip_sha256 앞 12자>` |
| `clip_sha256`, `source_url`, `original_time_offset_s` | AI100 manifest의 영상 식별자와 원본 위치 |
| `f5_split` | 376 f5 분할(test 11 / dev 52 / excluded 3) |
| `origin` | `manual_test`(1, 라벨 전에 Gemini·Luna 라벨을 봄), `blind_v1`(4), `blind_v1_pilot_verified`(16), `blind_v2_jobs`(45) |
| `jobs`, `seams_s` | 10분 단위 job과 job 이음매(초). 이음매 ±2초 경계는 라벨링 단위 때문에 생겼을 수 있다 |
| `unseen_s` | 프레임을 못 보고 `UNSEEN`으로 둔 초(전부 0) |

합계: 953.4분, 3,727구간, UNSEEN 0초.

## 만든 방법

- [AGENT_BRIEF.md](AGENT_BRIEF.md): 라벨링 에이전트 지시서. 다른 라벨(Gemini·Luna·f5·KTS) 열람 금지, 본 프레임만 라벨, 3초 이상 단위, 동명사 + 대상 문체.
- [blind_tool.py](blind_tool.py): `prep`(1초 1장 6x6 시트), `zoom`(원본 확대, job당 8번), `done`(빈틈·끝 검사, 처리 기록), `merge`(job 이어 붙이기).
- 한 job은 10분 이하다. 에이전트 한 명이 이미지를 30장 넘게 열면 앞 이미지가 지워져(media removed) 안 본 초를 라벨할 위험이 있어서다.
- `parts/<job>.csv`: job별 라벨. `runs/<job>.json`: 처리 시간·추정 이미지 토큰. `runs/<job>.notes.txt`: 에이전트가 적은 낮은 확신 구간.

## 버린 것·옮긴 것

- [rejected/](rejected/README.md): 프레임을 보지 않고 쓴 것으로 확인된 초안, 덮어써져 일부만 남은 job 1개(ai100-bfb2511bda67@0-600).
- [superseded/](superseded/README.md): 10분 단위로 다시 하기 전의 초안. 비교용으로만 둔다.

## 알려진 한계

- 시트 한 칸은 256px라 재료 이름이 틀릴 수 있다. 확신이 낮은 곳은 notes에 있다.
- 예: ai100-6eab907d3cf8 8:14–8:40 "Flipping grill rack"은 프레임 확인 결과 뒤집기가 아니라 석쇠를 도마에 내려 젓가락으로 고기를 누르고 고르는 동작이었다(2026-11-06 확인, 아직 고치지 않음).
- job 이음매에서는 같은 동작도 다른 말로 적혀 가짜 경계가 생길 수 있다(`seams_s` 참고).
