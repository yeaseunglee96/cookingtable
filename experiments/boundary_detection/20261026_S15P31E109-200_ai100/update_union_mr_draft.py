"""Keep coordinator's five-heading format; edit only this task's draft."""
from pathlib import Path
import re
H=Path(__file__).resolve().parent;R=H.parents[2]
s=(R/'docs/handoffs/20261026_S15P31E109-198_coordination_v2/pr_descriptions/MR96.md').read_text('utf-8')
pairs=[('**새 분류기는 정밀도와 재현율을 함께 지키지 못해 기존 MobileNet을 유지합니다.**','**단독 분류기는 조건에 실패했습니다. 기존 예측과의 결합은 검증19에서 조건을 통과했지만 전체125 정밀도가 감소해 운영 채택은 하지 않습니다.**'),
('| 새18D 분류기 · 검증19 | 동시 P/R 조건 충족0/15 | 기존 모델 유지, 실패 가설 보존 |','| 새18D 분류기 · 검증19 | 동시 P/R 조건 충족0/15 | 기존 모델 유지, 실패 가설 보존 |\n| 학습score 결합 · 검증19 | P57.72→58.05%, R24.44→26.68%, F34.34→36.56% | 6/15 사전조건 충족·반복 노출 개발 선택 |\n| 같은 결합 · 전체125 | P63.58→63.06%, F34.72→35.97%, 순TP+64/FP+53 | 정밀도 감소를 동반한 교환, 운영 미채택 |'),
('- 기존 비교의 Windows 상태 저장 실패','- 결합 회차는 검증855행·선택125의375행 매칭, 원예측 보존·추가거리·마스크·검증만 선택을 독립 확인했습니다.\n- 기존 비교의 Windows 상태 저장 실패'),
('validation19는 반복 노출 개발 선택용이며 공식 최종6의 목록·비중복은 미확인입니다.','validation19는 반복 노출 개발 선택용입니다. 현재 두 후속 가족만30정책을 확인했으며 프로젝트 전체 탐색수는 아닙니다. 과거4는 새 학습·결합의 최적화/평가에서 제외했습니다. 공식 최종6의 목록·비중복은 미확인입니다.'),
('3. 조건 실패 후 임계값·예산을 늘리지 않고 fallback한 기록이 남는지','3. 단독 실패의 fallback과 별도 결합회차의 조건·tradeoff가 분리되는지'),
('- 작은 분류기: 같은 폴더의 `short_linear_report.html`','- 작은 분류기: 같은 폴더의 `short_linear_report.html`\n- 학습score 결합: 같은 폴더의 `linear_union_report.html`'),
('- 실행 전 코드: `f690a22b0fd24c0eac466bc5fce0928fdf5bc5c8`','- 실행 전 코드: 단독 `f690a22b0fd24c0eac466bc5fce0928fdf5bc5c8` · 결합 `b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039`'),
('`runs/short_linear_v1`','`runs/short_linear_v1`, `runs/linear_union_v1`'),('`runs/short_linear_verification_v1`','`runs/short_linear_verification_v1`, `runs/linear_union_verification_v1`')]
for a,b in pairs:assert a in s,a;s=s.replace(a,b)
assert len(re.findall(r'^## ',s,re.M))==5 and not re.search(r'(?im)^\s*(?:closes?|closed|fix(?:es|ed)?|resolv(?:e|es|ed))\s+S15P31E109-\d+',s)
(H/'mr_description.md').write_text(s,'utf-8');print('FIVE_HEADING_MR_DRAFT_READY')
