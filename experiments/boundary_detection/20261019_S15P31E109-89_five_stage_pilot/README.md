# 5단계 하이브리드 파이프라인 통합 파일럿

Jira: [S15P31E109-89](https://ssafy.atlassian.net/browse/S15P31E109-89) · 대표 Story: [S15P31E109-31](https://ssafy.atlassian.net/browse/S15P31E109-31)

## 질문과 판정

오디오와 자막 판독 없이, 프레임 압축 → 손·객체·행동 신호 → 추적·ROI → 선택적 로컬 VLM → 결과 정리를 한 영상에서 연결했을 때 실제 재료 투입 시점·종류를 얻을 수 있는가? 판정은 **현재 구성 채택 보류**다. 한 편의 잠정 구간 라벨 기준 후보 경계 4/7개를 ±1초에 찾았고, 최종 재료 투입 이벤트는 0개였다. 이는 원안의 90% 이상 정확도·95% 비용 절감을 입증하지 않는다.

## 실행 범위와 증거

- 대상 영상: `video/0. 박재현/청경채볶음_1080p_03m16s_dbb916187486/청경채볶음_1080p_03m16s_dbb916187486.mp4`, 영상 SHA-256 `dbb9161874869f339b6be19fb283d6382fc57d55b2c28faa0c6e6a188ca9bd6c` (기존 `video/manifest.csv`). 영상 파일은 이 폴더에 복제하지 않았다.
- 참조: 기존 `labels_작성자미입력.csv`의 구간 시작 7개와 투입 관련 구간 시작 5개. 파일 SHA-256 `561abada5d617f08cbd8a6a7563bfdb8cfce2dc95df2966a37bb200da0c0deac`. 작성자·사람 검수 여부를 확인하지 못했고, 실제 투입 첫 프레임 정답이 아니다. 평가에 사용한 숫자만 `reference_provisional.json`으로 고정했다.
- 원래 통합 실행: `runs/20261019_local_pilot/historical_run.py` (SHA-256 `5155ea78200ca3a2e820f2e4ce08e04d8e0c679e4a939c410d46fa0ee9fa2f62`). 당시 코드는 작업 공간 절대 경로와 별도 실험 도우미에 의존한다. 실행 당시 Git 커밋은 없었다. 결과 원본의 SHA-256은 `bace7795dc4412817f503444a8c6850a65a69f674c7fcae49a89349426bcbcc9`이다. 이 폴더에 나중에 생기는 커밋을 실행 당시 코드 버전으로 소급하지 않는다.
- [원시 결과](runs/20261019_local_pilot/result.json), [실험 보고서](runs/20261019_local_pilot/report.md), [아직 검수되지 않은 첫 투입 프레임 검토 양식](runs/20261019_local_pilot/review_queue_unreviewed.csv). 원시 결과 속 절대 경로는 당시 로컬 실행 영수증이며, 저장소를 받은 다른 PC에서 유효한 경로가 아니다.

## 실제 측정

4fps 784프레임에서 392개를 후단에 유지하고 후보 20개를 냈다. S1 경계 후보 매칭은 잠정 참조 7개 중 4개(±1초), 후보 정밀도 4/20이다. 재료 투입 *구간 시작*은 5개 중 4개를 후보가 ±1초에 포착했으나 최종 결과는 0/5다. 로컬 SmolVLM2-500M 정지 이미지 6회 응답이 모두 불확실했다. 모델 입력 토큰 ID 5,598개, API 청구액 0달러, 로컬 전력·GPU 비용 미측정이다. 원래 실행 시간은 약 39초이며 모델 설치·다운로드 시간은 제외했다. 동일 품질의 전프레임 VLM 기준선이 없어 95% 절감률은 계산하지 않았다.

MediaPipe Hands는 100DOH HOI 대체물이 아니며 접촉·Holding/Empty를 출력하지 않는다. S3D는 X3D/SlowFast가 아니다. 일반 YOLOv8n COCO + ByteTrack은 팬·투입 재료를 안정적으로 찾지 못해 동적 ROI 0/20이었다. 85% 신뢰도 게이트는 교정된 확률이 없어 실행하지 않았고, 긍정 이벤트가 없어 실제 시계열 평활화 효과도 검증하지 못했다. 자막 영역은 조리 중심 ROI에서 제외했고, 오디오를 사용하지 않았다.

같은 영상의 기존 4fps 국소 차분 기준선은 후보 13개로 4/7개를 ±1초에 찾았다. 이 파일럿은 광류·장면 전환을 추가해 후보를 20개로 늘렸지만 재현율 상승을 관측하지 못했다. 단순 차분·광류 가중합 0/7 실패 후 국소 차분 우선으로 조정했으므로 4/7은 사후 개발 결과이며 독립 평가 성능이 아니다.

## 다시 실행

`run.py`는 당시 알고리즘과 보조 함수들을 한 파일로 옮겨 입력 경로를 인자로 받는다. Python 환경에 `opencv-python`, `numpy`, `torch`, `torchvision`, `Pillow`, `scenedetect`, `ultralytics`, `mediapipe`, `transformers`를 설치하고 FFmpeg, YOLOv8n 가중치, S3D Kinetics400 가중치, 로컬 SmolVLM2-500M 캐시를 준비한다. VLM 단계는 CUDA를 사용한다. 모델 가중치·캐시는 Git에 넣지 않는다.

이번 PC의 재실행 환경은 Python 3.10.18, NumPy 2.2.6, OpenCV 4.11.0, PyTorch 2.7.1+cu128, torchvision 0.22.1+cu128, Pillow 11.2.1, PySceneDetect 0.7.2, Ultralytics 8.3.155, MediaPipe 0.10.21, Transformers 4.52.4였다. 원래 전체 실행 당시의 패키지 버전 기록은 없으므로 같은 버전이었다고 단정하지 않는다.

```powershell
python run.py --video "<원본 mp4 절대 경로>" --ffmpeg "<ffmpeg 실행 파일>" --yolo-weights "<yolov8n.pt>" --output "<새 실행 폴더>/result.json"
```

`--no-vlm`은 VLM 비용 없이 1~3단계와 후보 평가를 검증한다. 새 실행은 `runs/<새 실행 ID>/`로 분리하고 코드 커밋·영상 OID·참조 파일 해시·실제 모델과 비용을 새로 기록한다. 포팅 후 `--no-vlm` 재실행에서 784→392프레임, 7컷, 같은 후보 시각 20개와 ±1초 4/7 매칭이 원본과 일치했다. 전체 VLM 포함 포팅본은 아직 다시 실행하지 않았다.

후속으로 실제 첫 투입 프레임과 재료 종류를 사람 검수로 확정하고, 주방 객체·HOI에 맞는 가중치와 시간 문맥 VLM을 동일 예산에서 비교해야 한다. 이는 이번 Task의 완료 범위 밖이며 팀 채택 결정도 아직 없다.
