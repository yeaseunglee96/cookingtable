"""Clarify benchmark supervision envelopes without changing old masks/results."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent
note='''

### 감독 문맥 지원과 실제 영상 입력의 구분

common/native는 이 벤치마크가 요구한 보수적인 감독 문맥 유효 범위입니다. common밖native26820표본의 long-context실패 사유에는 coverage/closedunknown26012개가 포함되며 clip문맥부족808·invalid차분100과 겹칠 수 있습니다. 주로 라벨 seam 등 감독 문맥 규칙과 관련된 것이며 실제 영상/embedding 부재나 TCN의 수치 추론 불가능을 뜻하지 않습니다. 동일native의 frozenMobile비교가 불가하다는 설명도 같은엄격guard의 유효출력이라는 조건입니다. padding/guard완화는 다른정책이고 production전체영상 능력을 독립입증한 것이 아닙니다.

이미 저장된 frozen_compare_v2의 historical_point_sensitivity Mobile은 전체125 P59.35/R72.36/F65.22%,검증19 P53.05/R70.40/F60.50%입니다. point mask는 full-contextguard를 보장하지 않는 다른유효성조건이므로 primary strict/native와 섞어 우열을단정하지않습니다. 새선택/실험이 아닌 기존민감도입니다. native지원확대F55.67%를 모든조건에서 최고F라고 부르지않고,참조/지원조건별P/R교환과 함께 해석합니다. 원래 mask·raw예측·분할·학습가중치·라벨은 바꾸지 않았습니다.
'''
for p in H.glob('*report.md'):
 text=p.read_text('utf-8')
 if '### 감독 문맥 지원과 실제 영상 입력의 구분' not in text:p.write_text(text+note,encoding='utf-8')
path=H/'runs/frozen_compare_v2/results.json';old=json.loads(path.read_text('utf-8'));receipt={'at':datetime.now(timezone.utc).isoformat(),'record_type':'BENCHMARK_SUPPORT_INTERPRETATION_CLARIFICATION','raw_results_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'old_point_sensitivity':{scope:old['historical_point_sensitivity'][scope]['mobile']['micro']['3'] for scope in ['validation','all_development']},'numeric_inference_vs_supervision_validity_distinct':True,'support_gain_not_production_whole_video_proof':True,'new_quality_policy_evaluations':0,'outer_count_unchanged':121,'inner_count_unchanged':30,'raw_masks_predictions_or_labels_changed':False,'human_flags_changed':False,'training_weights_changed':False,'operational_adoption':False}
(H/'support_scope_interpretation_addendum.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print('SUPPORT_SCOPE_NOTES_APPLIED_RAW_UNCHANGED')
