# S1 잠정 라벨 4편 경계 후보 비교: 기존 실행 보존

- Jira: [S15P31E109-111](https://ssafy.atlassian.net/browse/S15P31E109-111)
- 성격: 2026-10-19까지 로컬에서 수행한 실험의 **소급 보존**. 이 커밋에서 영상을 다시 처리하거나 새 정확도를 측정하지 않았다.
- 질문: 행동의 이름을 붙이기 전에, 조리 화면에서 행동·상태 변화가 시작하는 시각을 제한된 후보 수로 얼마나 포착하는가?
- 자막·음성은 입력에서 제외했다. 후보 추출에 참조 라벨을 사용하지 않았다.

## 입력과 참조의 성격

| 영상 | `video/manifest.csv` 원본 OID | 당시 참조 |
|---|---|---|
| 김치우동 06m59s | `sha256:a4662d08597e50899023956edbc257d29e84ec06aaed7b4ede75aa18a6ccec28` | `labels.codex.csv` |
| 김치우동 07m02s | `sha256:c8d8368ca56c115e1ad498e4a4f9b3889264db6473b50fd9ee4d133ecba08fc3` | `labels.codex.csv` |
| 김치우동 07m46s | `sha256:a1336aa30281d6c15d9d6397329ebb9401bd0388e82d9acc92ef408175f391e4` | `labels.codex.csv` |
| 청경채볶음 03m16s | `sha256:dbb9161874869f339b6be19fb283d6382fc57d55b2c28faa0c6e6a188ca9bd6c` | `labels_작성자미입력.csv` |

당시 참조는 현재 `Dataset/manifest.csv`의 검수 라벨과 동일하다고 보장되지 않는다. `labels.codex.csv`는 Codex 화면 검토 초안이고, 작성자 미입력 CSV도 사람·팀 합의 정답으로 볼 수 없다. 이 실행의 33개 경계는 **잠정 참조**다. 김치우동 3편의 유사 촬영 조건 때문에 독립 조리 사례 4종으로 일반화할 수 없다. 당시 참조 파일 해시는 실행 영수증에 저장되지 않아, 현재 파일로 완전 동일 재실행 여부를 검증할 수 없다.

## 평가와 관측

동일한 **분당 2·4·8개 후보** 예산을 사용했다. 정답과 후보를 일대일 대응하고 Recall@±0.5/1/3초, 후보 수, 매칭된 경계의 평균 시각 오차를 함께 본다. MAE는 미검출을 제외하므로 Recall과 함께 읽어야 한다. 자세한 수치·분모·방법별 한계는 [공통 예산 평가](runs/historical_20261019/labeled_s1_benchmark_report.md), [FlowGEBD 재검증](runs/historical_20261019/flowgebd_fairer_validation_report.md), [4fps/6fps 비교](runs/historical_20261019/frame_difference_4fps_vs_6fps_report.md), [시각 보정 결과](runs/historical_20261019/local_timestamp_refinement_report.md)에 있다.

| 조건 | 역사적 관측, 분당 4개·총 100후보 |
|---|---:|
| 4fps 프레임 차분 Recall@±1초 | 22/33 = 66.7% |
| 1fps CLIP+KTS Recall@±1초 | 19/33 = 57.6% |
| FlowGEBD 참고 FN 단독 Recall@±1초 | 14/33 = 42.4% |
| 6fps 프레임 차분 Recall@±1초 | 21/33 = 63.6% |
| 4fps 후보 국소 시각 보정 Recall@±1초 | 21/33, 보정 전 22/33 |

FlowGEBD는 논문 재현이 아닌 독립적인 10초 클립·41패치 **참고 변형**이다. 같은 160×160 입력을 맞춘 재검증도 보존했다. 4fps 차분은 이 잠정 참조와 ±1초 조건에서 가장 나았지만, 다른 요리·카메라·확정 라벨에서 우위가 검증된 것은 아니다. 6fps와 국소 보정은 이 조건에서 개선되지 않았다. VLM 호출 수·토큰·금액은 측정하지 않았다.

## 파일과 확인

- `scripts/`: 당시 사용한 원본 실행 코드. 일부 절대 경로와 당시 파일 배치에 의존하므로 그대로 실행하면 안 될 수 있다.
- `runs/historical_20261019/`: 원본 JSON과 각 보고서. 실패·한계 결과도 그대로 보존했다.
- `config.yaml`: 당시 조건과 입력 식별자를 읽기 쉽게 기록한 메타데이터.
- `run.py --check`: 보존된 JSON/코드가 존재하고 파싱되는지만 확인한다. 영상 분석을 재실행하지 않는다.

검증 명령: `python run.py --check`. 현재 팀의 더 큰 S1 벤치마크와 합산하거나 이 결과를 팀 확정 GT 정확도로 사용하지 않는다.
