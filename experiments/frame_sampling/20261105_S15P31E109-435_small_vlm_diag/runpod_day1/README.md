# 1일차 준비 기록

2026-11-05: 입력 준비와 시간표 검증까지 완료했다. **Runpod 인증이 없어 GPU 판독은 아직 실행하지 않았다.** Pod 생성·업로드·유료 자원 생성은 0회다. 계정 전체 청구액을 조회한 것은 아니다.

기준은 상위 폴더의 `handoff_codex_runpod_day1.md`와 `preregistration.md`다. 프롬프트·모델 리비전·BF16·448px·3초 간격·8장 창·thinking 끄기·출력 상한1024·실패 시1재시도는 유지한다. A100·27B·학습은 이번 범위에 없다.

## 판독 전 수정한 입력 처리

기존 `vlm_read.py`는 JPEG 파일 개수를 영상 초수로 썼다. 3초 프레임만 올리면 1,407초 클립에 파일이469개만 남아 약469초까지만 판독하는 문제가 생긴다. 이제 파일명의 실제 초를 사용하고, `FRAMES_MANIFEST`가 있으면 원본 초수를 보존한다. 필요한 프레임이 빠지면 모델을 적재하기 전에 중단한다. 판독 결과를 보고 조건을 고친 것이 아니다.

`frames_manifest.json`은 기존 1초 프레임에서 등록된 개발10만 골라 만든 입력 목록이다. 원본 초수, 3초 프레임별 SHA-256·크기와 묶음 SHA-256을 보존한다. 합계는 **3,026장·157,197,909바이트**, 모델당 **382개 창**이다. 인계 문서의 약3,023장은 실제 파일 조사에서3,026장으로 확인됐다.

실제 업로드용 묶음은 저장소 밖 `C:/Users/SSAFY/Desktop/robotable_hj_workspace/tmp/runpod-435/frames_dev10_3s.tar.gz`에 있다. 영상·인증 파일은 포함하지 않았고 Git에도 올리지 않는다.

## 재개 방법

공식 배포 체크섬을 검증한 `runpodctl 3.0.1-551d6a4`를 이 PC의 `C:/Users/SSAFY/.local/bin/runpodctl.exe`에 설치했다. `runpodctl user`가 `no_credentials`를 반환했다. 현재 대화에 Runpod MCP 도구도 연결되어 있지 않다. 인증 설정 후 계정·재고·실제 단가·공식 이미지·SSH를 조회하고, L40S 한 대만 생성한다. 상한은 GPU8시간·8.72달러 및 저장·준비5달러다. 실제 단가가 상한에 맞지 않으면 임의로 확대하지 않는다.

원격에서는 아래 환경변수를 지정한 뒤 인계 명령을 그대로 실행한다. 경로는 실제 업로드 위치에 맞춘다.

```sh
export FRAMES_DIR=/workspace/day1/frames
export FRAMES_MANIFEST=/workspace/day1/frames_manifest.json
python vlm_read.py --model 2B --run l40s_2b
python vlm_read.py --model 0.8B --run l40s_08b
```

모델 판독·EG2/KTS 시간·과금 원장·결과 회수·프레임 삭제·Pod 종료는 모두 미실행이다. 설치·대기 시간을 포함해 상한 전에 중단하고, 생성한 자원만 정리한다. `l40s_cost.json`은 실제 원장을 읽은 후 작성하며 미조회 비용을0으로 채우지 않는다.

## 검증

```sh
python runpod_day1/test_frame_schedule.py
```

전체1초 입력과 희소3초 입력이 개발10 모두에서 같은 시간표·원본 초수·총3,026장·382개 창을 만드는지 확인한다. 프레임 누락·빈 입력은 거절한다. 실제 묶음의3,026개 항목이 개발10 JPEG이며 파일명 초가3의 배수인지 별도로 확인했다. GPU·모델 성능 검증은 아니다.
