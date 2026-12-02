# S15P31E109-371 작업 기록

## 시간순

- 08:15 사용자 결정: 회사 제공 정답 시트는 앞으로 시험에서 뺀다. 369·370 README에 정정을 넣었다(369 `a548f4b1dc`, 370 `8b3f178698`).
- 08:20 Jira S15P31E109-371 생성. 링크는 Story S15P31E109-3, 369(Relates). 브랜치 `exp/S15P31E109-371-ek100-stable-view`는 369 브랜치 위에 쌓았고, 작업 공간은 `ek100_371`(sparse)이다.
- 08:22 `select_windows.py`(주석만 사용): 180초 후보 57구간, 참가자 26명. 전체 영상을 받으면 283GB라 구간만 받기로 했다.
- 08:30 원격 MP4는 moov가 끝에 있다. 희소 파일에 moov만 받으면 ffprobe가 구간 바이트 위치를 알려 준다(3분 구간 약 700MB).
- 08:38 카메라 움직임 보정(`camera_motion.py`): AI100 고정 카메라 still_frac 1.00, EK 1인칭 0.14~0.20.
- 08:40~08:55 내려받기 버그 세 개를 고쳤다:
  1. ffprobe 열 순서(size, pos)를 거꾸로 읽었다.
  2. Windows `truncate`가 희소 파일을 실제로 0으로 채웠다.
  3. 앞 64KB만 받아 ffmpeg가 열 때 가짜 디코드 오류를 냈다 → 앞 16MB를 받고, 결과 클립 전체 디코드 검사를 추가했다.
- 08:55 사전 등록 커밋 `8211d1898d`(`preregistration.md`).
- 08:57 **사용자 요청으로 중지.** 고친 실행기로 완성된 클립은 아직 없다.

- 21:18~23:12 내려받기 재개: 57/57 성공, 실패 0. tmp 희소 파일 없음.
- 21:2x 사용자 규칙(다 쓴 영상은 지우고 겹치는 영상 정리): `*.bad.mp4` 4개 삭제. 369 EK100 원본 36편(49GB)은 sha256을 `ek100_369_videos_sha256.txt`에 남기고 삭제했다(프레임·임베딩은 남김). 그 전에 `run_luna.py`가 프레임이 이미 있으면 원본을 기다리지 않도록 고쳤다.
- 23:15 카메라 움직임 57구간 측정: still_frac 0.075~0.646(중앙 0.32). 0.40 이상 22구간이라 완화는 0개. 참가자 15명을 개발 11구간·확인 11구간으로 나눴다(`make_selection.py`).
- 23:2x 개발 세트 11구간: 18장·120장 v4f·72장 판독과 S1을 채점했다. 방법별 설정을 `dev_choice.json`에 고정하고 확인 세트 전에 커밋했다(`c7870fc67a`).
- 00:0x 확인 세트 11구간을 한 번만 적용했다(`test_verdict.py` → `runs/test_verdict.json`). gt_action F1±2: 18장 0.466, 120장 v4f 0.449(차 -0.017, 95% [-0.068, +0.026] → 하한 기준 미달), 72장 0.417(미달), S1 0.502(Luna보다 +0.04~0.09, 구간이 0을 포함). H1은 지지되지 않았다.
- 판독이 모두 끝나 남은 클립 22개를 지웠다(sha256은 `fetch_manifest.jsonl`). 프레임과 임베딩은 `local-data/ek100_work`에 남아 있다.

## 이어서 할 일 (다음 세션 시작점)

1. **내려받기를 다시 시작한다.** 이미 끝난 클립은 건너뛴다. 5개를 동시에 받으면 클립 하나에 약 7분, 전체 약 80분이 걸린다.
   ```
   cd ek100_371/experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view
   ../../../../local-data/venv-ek100-gpu/Scripts/python -u fetch_windows.py candidates.json 5 > ../../../../local-data/ek100_stable/fetch3.log 2>&1
   ```
   - `fetch_manifest.jsonl`에는 고치기 전 첫 실행의 4행(`ok:false`)이 남아 있다. 다시 받으면 새 행이 뒤에 붙고, `make_selection.py`는 클립마다 마지막 행만 쓴다.
   - `local-data/ek100_stable/clips/*.bad.mp4` 4개는 2026-11-01 21:2x에 지웠다.
   - `tmp/`의 받다 만 희소 파일은 다시 받을 때 덮어쓴다.
2. `camera_motion.py`로 클립마다 움직임을 잰다. 결과는 `camera_motion.json`에 남는다.
3. `make_selection.py`로 채택하고 개발·확인을 나눈다. 규칙은 사전 등록 2·3절이다. 이 단계 결과를 커밋한다.
4. 개발 세트 판독은 369 실행기를 쓰고, 결과는 이 폴더의 `runs/`에 둔다. 사전 등록 4절 조건이다.
   ```
   python ../20261101_S15P31E109-369_ek100_luna_seg/run_luna.py --run st_b18w640 --selection <절대경로>/selection_stable_dev.json --batch 18 --width 640 --prompt prompt_v4e.txt --runs-dir runs
   (st_b120w448_v4f: --batch 120 --width 448 --prompt prompt_v4f.txt / st_b72w448: --batch 72 --width 448)
   ```
   - 그다음 `run_s1.py --selection selection_stable_dev.json`로 S1을 돌린다.
   - 채점은 `stable_eval.py`로 하고, 개발 세트에서 수준·min_s를 고른 뒤 확인 세트에 한 번만 적용한다.
5. **영상 정리(사용자 규칙):** 확인 세트 실행까지 끝나면 `local-data/ek100_stable/clips/`과 `tmp/`를 지운다. 매니페스트와 sha256만 남긴다. 받기가 끝나면 `tmp/`의 희소 파일은 바로 지운다.
6. README(보고서 양식)를 쓰고, `experiments/index.csv`에 등록하고, Jira에 댓글을 남긴다. Draft MR은 사용자가 지시할 때 만든다.

## 주의

- EK100은 CC BY-NC다. 클립·프레임·임베딩은 `local-data/`에만 두고 커밋하지 않는다.
- 회사 정답(`Dataset/Robotable_given_answers`)은 쓰지 않는다.

## 2026-11-01 Linux 클라우드 이식

`fetch_windows.py`의 Windows 사용자 경로를 제거했다. 기본 입력은 저장소 상위
`local-data/ek100_share_v1/data`, 영상 출력은 `local-data/ek100_stable`이다.
`--data-dir`, `--out-dir`, `--manifest`로 바꿀 수 있으며 기존 동시 클립 수 위치 인자는 유지한다.
Windows의 `fsutil` 경로는 보존하고 Linux는 희소 `truncate`로 처리한다.

현재 클라우드에는 `epic_55_splits.csv`, `video_sizes.csv`가 없다. 이전 PC의 메타데이터를
지정한 폴더로 가져온 뒤 아래 순서로 실행한다. 아래 예시는 저장소 루트 기준이다.

```sh
python experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view/fetch_windows.py experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view/candidates.json --check-only
python experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view/fetch_windows.py experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view/candidates.json 1 --connections 8 --limit 1
```

첫 클립의 전체 디코드와 디스크 사용량을 확인한 뒤 `--limit 1`을 빼서 전체를 받는다.
동시 클립 기본값은 1, 클립별 HTTP 연결 기본값은 8이다. 다운로드 속도는 이 환경에서 미측정이다.
범위 요청을 무시하는 서버는 거부하며, 실패가 하나라도 있으면 종료 코드는 1이다.
기존 클립은 마지막 성공 기록과 해시가 모두 일치할 때만 건너뛴다. 불일치 파일은 덮어쓰지 않는다.

검증: 표준 라이브러리 unittest 5개 통과. Linux 1GiB 희소 파일, 모의 Windows 분기,
실제 로컬 HTTP 범위 요청/전체 응답 거절, 합성 영상의 구간 추출·전체 디코드·재개·손상 파일 보존,
별도 CSV와 출력 경로를 지정한 사전 점검의 무다운로드·무출력을 검사했다.
실제 EK100 다운로드, 카메라 움직임 측정, 모델 판독과 GPU 실행은 하지 않았다.
후속 `camera_motion.py`, `make_selection.py`, 369 실행기의 Windows 경로는 이 수정 범위에 포함하지 않았다.
사전 등록의 후보·분할·판정 규칙도 변경하지 않았다.

### 용어 설명

- 희소 파일: 실제로 받은 위치만 디스크를 쓰도록 만들어 원본 전체 용량 확보를 피하는 임시 파일이다.
- 범위 요청: 전체 영상 대신 지정한 바이트 구간만 받는 HTTP 요청이다.
- manifest: 다운로드 성공 여부·시간축·파일 해시를 남기는 실행 기록이다.
