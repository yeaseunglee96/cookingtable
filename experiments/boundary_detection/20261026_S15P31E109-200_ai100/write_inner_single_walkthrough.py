"""Current8step path for one frozen audit without a replacement threshold grid."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'train_inner_single_audit.py'
specs=[
('freeze','1. 내부선택후보하나만동결',P,'def design():',12,'OOF선택파일SHA와선형λ.01/.5를고정합니다. 이미노출한검증19에단일audit1개만추가해outer121/inner30을구분하고실패뒤재선택하지않습니다.'),
('val','2. audit범위의검증19입력조립',P,'def load_validation(out):',10,'검증19/581참조와동일native지원/closedguard를조립합니다. 앞선내부선택회차의새outer0과이번단일audit1은서로다른run입니다.'),
('refit','3. 전체train만CPU정규화/refit',B+'train_inner_oof.py','def fit_linear(',10,'전체train native38374행의mean/std/posweight만사용해600CPUsteps refit합니다. validation19는fit/정규화에들어가지않습니다.'),
('run','4. 고정λ.01로한번refit하고점수보존',P,'torch.set_num_threads(4);assert',5,'train원본/val원본교집합0을검사하고고정후보로한번refit합니다. 125score와단일.5예측을저장하고다른threshold를평가하지않습니다.'),
('decision','5. 높은F1이어도P조건실패기록',P,"dump(out/'predictions.json'",2,'valP55.52/R57.14/F56.32%지만기준P58.38미달로실패합니다. F1과재현율만보고채택하지않으며no_reselection을보존합니다.'),
('verify','6. train정규화/125재생/375매칭검산',B+'verify_train_inner_single.py','mean=xx.astype',13,'train-onlymean/std와고정모델을검사하고CPUscore재생125오차0·Hungarian375·단일threshold/no-reselection을대조합니다.'),
('numeric','7. 과거GPU점수와라벨없는수치비교',B+'verify_train_inner_single.py','# Label-free numerical',7,'과거GPU와현재CPU의최대score차.0001946이있지만native.5peak집합125/125같았습니다. torch버전도달라device단독효과로부르지않고추가품질선택을계산하지않습니다.'),
('scope','8. 감독문맥지원과실제영상존재구분',B+'apply_support_scope_notes.py','note=',10,'지원확대의대부분은보수적labelguard문맥규칙이며영상/embedding부재가아닙니다. 기존pointmask는더높은F/낮은P의다른조건이므로모든조건최고성능을주장하지않습니다.')]
sources=[(i,t,p,m,n,e,'고정내부후보·train자료·사전비교조건','원시refit/audit·해시·재현성과범위설명','모델선택/단일audit/지원조건/CPU재생의역할을분리합니다.','단일audit에서F1이높으면임계값을다시골라도되나요?','아니요. 이번P조건실패는그대로보존하고재선택하지않습니다. 기준/버전/일관성·고정출력을별도분석합니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'읽기순서;실제호출관계와구분'} for a,b in zip(specs,specs[1:])];edges.append({'from':'run','to':'refit','kind':'calls','source_ids':['run'],'explanation':'inner.fit_linear(train,val,.01,folder,start)를직접호출합니다.'})
build('S15P31E109-200','내부고정후보의 단일audit 실패와 감독문맥 지원을 어떻게 구분하는가?',sources,edges)
