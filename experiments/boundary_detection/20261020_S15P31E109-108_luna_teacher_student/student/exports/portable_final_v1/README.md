# 준비된 데이터로 이어 학습하기

이 폴더 전체를 복사하고 Python·torch·NumPy를 설치한 환경에서 실행한다. 실제 검증한 버전은 environment.json에 있다. 원본91/105 폴더·원본 영상·인코더·다운로드는 필요하지 않다.

분할·체크 상태·AI 보조 출처는 metadata/teacher_sources snapshot에 보존했다. 추론은 저장된 MobileNet 특징 위의 head이며 새 영상 encoder나720p전체파이프라인을 제공하지 않는다.

## 재개 명령

```powershell
python launch.py status --run human_baseline_v1
python launch.py train --dataset human_v1 --run human_baseline_v1 --resume --max-steps 320
python launch.py eval --run human_baseline_v1 --splits train,val
```

```powershell
python launch.py status --run teacher_aux_v2
python launch.py train --dataset teacher_aux_v2 --run teacher_aux_v2 --resume --max-steps 320
python launch.py eval --run teacher_aux_v2 --splits train,val
```

```powershell
python launch.py status --run stream_aux_v6
python launch.py train --dataset teacher_aux_v9 --run stream_aux_v6 --resume --max-steps 480
python launch.py eval --run stream_aux_v6 --splits train,val
```

test는2026-10-20 17:40KST이전에평가차단된다. 최종평가는 --splits test. 학습은당일17:39부터새step을시작하지않고다음날재개할수있다.

## 오늘 저녁 집에서 이어 학습

실험실 종료 cutoff 이후 같은 날 이어가려면 별도 home fork와 실제 종료시각을 명시한다. 원본 run은 바꾸지 않고 weights/optimizer/scheduler/RNG/cursor를 계승한다. 다른 실행 루프 코드와 cutoff 정책 hash는 새 checkpoint/lineage/호출 영수증에 따로 남긴다. 시계를 바꾸지 않는다.

```powershell
python resume_home.py --student-root student --context-root . --from-run stream_aux_v6 --run home_continuation_v1 --max-steps 480 --until "2026-10-21T02:00:00+09:00"
```

새 검증 Teacher 응답을 state.json/jobs/teacher/responses에 반영한 뒤에는 원본91 없이 human_v1 캐시로 데이터 버전을 추가할 수 있다. 엄격 검증·해시 일치가 된 train 응답만 읽는다.

```powershell
python student/prepare_from_cache.py --dataset teacher_home_v1 --archive-only
python student/fork_dataset.py --source-run stream_aux_v6 --dataset teacher_home_v1 --run home_new_batch_v1
python resume_home.py --student-root student --context-root . --run home_new_batch_v1 --resume --max-steps 440 --until "2026-10-21T02:00:00+09:00"
```

각 run의 최신/최선 가중치와 optimizer/scheduler/RNG/cursor를 포함한다. 그 외 수천개 checkpoint와 원본 특징파일은 제외했다. 데이터/설정/코드 hash가 달라지면 재개가 중단된다. Git게시 여부는 별도이며 이 export만으로 원격공유 완료를 뜻하지 않는다.
