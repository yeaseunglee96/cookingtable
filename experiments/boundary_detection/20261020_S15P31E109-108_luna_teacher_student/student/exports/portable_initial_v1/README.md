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
python launch.py status --run teacher_aux_v1
python launch.py train --dataset teacher_aux_v1 --run teacher_aux_v1 --resume --max-steps 320
python launch.py eval --run teacher_aux_v1 --splits train,val
```

test는2026-10-20 17:40KST이전에평가차단된다. 최종평가는 --splits test. 학습은당일17:39부터새step을시작하지않고다음날재개할수있다.

각 run의 최신/최선 가중치와 optimizer/scheduler/RNG/cursor를 포함한다. 그 외 수천개 checkpoint와 원본 특징파일은 제외했다. 데이터/설정/코드 hash가 달라지면 재개가 중단된다. Git게시 여부는 별도이며 이 export만으로 원격공유 완료를 뜻하지 않는다.
