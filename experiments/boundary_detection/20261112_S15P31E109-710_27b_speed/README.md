# 공개 모델 27B 길의 처리 시간을 줄이고 재료 정확도를 올리는 길 재기 (S15P31E109-710, 마디 4-10)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json`
- 읽는 순서: `pod/run_710.py`(묶음 나누기 `split` → 묶음마다 판독 `read_chunked` → 짧은 형식 읽기 `parse_lines` → 앱 흐름 `app_flow.after_read`, (다) 고르기 `choose_c`) → `pod/app_flow.py`(4-7에서 바이트 그대로 복사한 앱 흐름) → `pod/app_prompts/prompt_v4f_e3_short.txt`((나)의 짧은 판독 지시문) → `pod/start.sh`(포드: vLLM 27B 띄우기, 스스로 삭제) → `launch_pod.py`(재고 재시도) → `score_710.py`(4-7 `score.py`를 불러 채점)
- 볼륨 `f1fzlowvs2`의 `s15p31e109-710-27b/`: `code/`(이 폴더 `pod/`를 LF로 올린 것), `out/`(길마다 영상별 답), `logs/`
- 큰 파일 주고받기: `python s3io.py ls|put|get|putcode …`(키는 사용자 환경 변수, 출력하지 않음)
- 다시 채점: `python score_710.py <WORK>`(WORK에 `data/`(data.tar를 푼 것), `out/`, `pods.json`)
