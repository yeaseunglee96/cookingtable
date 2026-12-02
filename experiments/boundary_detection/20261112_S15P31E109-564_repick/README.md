# 마디 1-자: 후보 다섯 개 가운데 다른 근거로 다시 고르기 (S15P31E109-683)

**한 줄 결론:** 2B가 고른 재료 이름의 후보(마디 `1-아`의 확률 상위 5개)를 놓고 Opus가 사진을 보고 다시 고르면(가지 나) 35클립 교차 확인이 0.816 → 0.900(+0.085)으로 올라 미리 정한 통과 조건 둘을 지켰다. 2B가 후보마다 예·아니오로 답하는 안(가지 가)과 순위로 이웃 구간과 이어 붙이는 안(가지 다)은 못 지켰다. 조정용 자료에서 잰 값이고 판정은 조율 세션이 한다. 수치와 해석은 [`results.md`](results.md), 실행 전 기준은 [`PREREG.md`](PREREG.md).

## 1. 무엇을 했나

1. 후보 = 마디 `1-아`가 구간마다 잰 2B 후보 확률의 상위 5개(가지 가·나는 `other`를 뺌).
2. **가지 (가) 2B 예·아니오:** 포드에서 2B에게 후보마다 "손이 다루는 것이 이것인가"를 묻고, "예" 확률이 가장 큰 후보를 고른다(`pod/read_yesno.py`).
3. **가지 (나) Opus 고르기:** PC에서 Opus에게 사진과 후보(알파벳 순서)를 주고 하나를 고르게 한다.
4. **가지 (다) 순위로 이어 붙이기(덧붙인 가지):** 순위 점수(1등 5점 … 5등 1점)를 이웃 구간과 더해 고른다. 가중치 α는 11편에서 고르고 35클립에 한 번 적용한다.
5. 채점은 교차 확인 판 1(Opus가 사진과 이름을 보고 "맞다"고 한 구간 비율). (나)는 Luna로도 확인했다.

## 2. 파일

| 파일 | 내용 |
|---|---|
| `PREREG.md` | 실행 전 고정(커밋 `5da81456f8`, 가지 (다) 덧붙임 `7f05998d19`) |
| `pod/read_yesno.py`, `pod/start.sh`, `pod/prompts_repick.json` | 가지 (가) 포드 판독과 두 가지의 지시문 |
| `repick.py` | 후보 만들기·받기·확인·Opus 고르기·교차 확인·Luna·채점 |
| `alpha.json` | 가지 (다)의 α 고정(커밋 `2c625b3226`) |
| `check.json` | 가지 (가) 판독 확인(후보 전부 읽음, 앞부분 토큰 불일치 0) |
| `score.json` | 세 가지의 값·차이·95% 구간·고친 수·망친 수·Luna·비용 |
| `results.md` | 결과와 해석 |

잠가 두었던 35클립의 사진, 구간별 이름 글자, 구간별 후보 파일은 저장소에 넣지 않았다(집계만).

## 3. 다시 내기

실험 폴더에서 `WORK=<작업 폴더>`를 정하고 차례로 `python repick.py cands` → (포드) → `fetch` → `check` → `pickcall` → `rs11call` → `rspick` → `rs35call` → `vercall` → `lunacall` → `score`. 새 답은 `WORK/judge/`에 쌓이고 같은 (구간, 이름)은 다시 부르지 않는다.

## 4. 작업 폴더(WORK) 구성 (저장소 밖)

마디 `1-아` 작업 폴더(`../20261112_S15P31E109-564_topk_smooth/README.md` 4절)와 같은 구성에, 1-아의 새 Opus 답을 `prior/verify_topk.jsonl`로 더하고, `out/main/`에 1-아 판독(볼륨 `s15p31e109-564-topk/out/main/`), `out/yesno/`에 이 마디 판독(볼륨 `s15p31e109-564-repick/out/main/`)을 둔다. 이 마디의 새 답(`pick_opus.jsonl`, `verify_opus.jsonl`, `verify_luna.jsonl`, `calls.log`)은 볼륨 `s15p31e109-564-repick/judge/`에 올렸다. 구간별 후보 파일은 볼륨 `s15p31e109-564-repick/code/cands_*.json`.

## 5. 환경

포드 `i5im9gtk5xrxhg`(EU-RO-1 RTX 4090, 시간당 0.89달러, 2026-11-12 12:42:50~12:59:36, 스스로 삭제), vLLM 0.33.0, 모델은 1-아와 같은 합친 2B(볼륨 `s15p31e109-serving/models/ingr_trainA_ep2_merged/`). 채점 PC는 회사 PC, 공용 파이썬 환경 `C:/Users/SSAFY/.venvs/robotable-ml`. Opus 호출 1,568회(구독), Luna 호출 651회(`codex` CLI `gpt-6-luna`).
