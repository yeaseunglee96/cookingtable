"""Current8step path, including fixed-policy fragility without reselection."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'cpu_tree_complement.py'
specs=[
('freeze','1. 별도상호보완질문과120회노출고정',P,'def design():',10,'앞선CPU교체실패를보존하고기존3score×5threshold만결합합니다. 여덟가족120설정평가는고유정책수나독립평가가아닙니다.'),
('combine','2. 선형native예측전부보호하고먼tree후보추가',P,'def combine(',9,'동일native지원에서common밖tree후보중모든기존native예측에서3초초과한것만더합니다. 새fit/predict/encoder/decode·기존예측삭제는없습니다.'),
('evaluate','3. 검증19의15설정만유한확인',P,"for config in protocol['configs']:",4,'동일참조분모에서원예측보존TP비감소와P/R유지+F증가를확인합니다. 원예측보존이정밀도보존을자동보장하지는않습니다.'),
('select','4. 사전조건1개통과를freeze후집계',P,"dump(out/'validation_candidates.json'",3,'leaf15/.8조건통과1개를freeze하고train/all125를분리집계합니다. 검증P여유0.0156%p·전체P소폭감소를생략하지않습니다.'),
('verify','5. 마스크/원예측보존/Hungarian독립검산',B+'verify_cpu_tree_complement.py',"for config in protocol['configs']:",14,'mask375·검증855/선택375행·common밖/거리/원예측보존을검사합니다. 전체추가117이참조와의순증가73TP/44FP와같은개념은아닙니다.'),
('account','6. 개별매칭과순TP차이회계',B+'diagnose_cpu_complement.py','for row in read(',7,'추가75매칭/42미매칭과기존2매칭변경을분리해순TP73/FP44를검산합니다. 새참조회복과기존참조손실도따로셉니다.'),
('sensitivity','7. 같은정책원본제외민감도',B+'diagnose_cpu_complement.py','for original,p in parent',6,'같은고정정책에서원본하나씩제외시19중7조건실패입니다. 재학습·재선택·독립CV가아니며가상FP1추가도산술시나리오로만보고합니다.'),
('cpu','8. 앞선CPU학습실증과이번재사용구분',B+'cpu_tree_native_union.py','with threadpool_limits(limits=4):',10,'앞선CPUtree학습은모델당12.3~12.8초실측이나품질조건0/15였습니다. 이번은그score만재사용해새학습성능이나AWS배포증거로과장하지않습니다.')]
sources=[(i,t,p,m,n,e,'고정raw·지원·참조·사전조건','해시/매칭/선택freeze·취약성기록','조건통과와해석의강도를분리합니다.','검증조건통과1개면안정적운영개선인가요?','아니요. P여유가작고원본제외민감도가있으며전체125P도소폭감소해운영교체하지않습니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'읽기순서이며직접호출관계와구분'} for a,b in zip(specs,specs[1:])];edges.append({'from':'evaluate','to':'combine','kind':'calls','source_ids':['evaluate'],'explanation':'검증루프에서combine(val,parent,scores,threshold)를직접호출합니다.'})
build('S15P31E109-200','CPU 점수 결합의 작은 선택 여유와 원본 민감도를 어떻게 읽는가?',sources,edges)
