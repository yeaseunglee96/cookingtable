"""Eight current entry points for explicit support expansion and provenance."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'native_extension_union.py'
specs=[
('freeze','1. 지원확대질문을같은지원모델개선과구분',P,'def design():',13,'기존18D common예측을모두보존하고native안의common밖센터만추가합니다. 15설정·검증P/R유지+F증가를고정하고다섯가족75설정반복노출을명시합니다.'),
('support','2. 짧은문맥도closedguard와유효성을요구',P,'def load(out):',14,'native i-4..i+3과common i-11..i+8을따로구성합니다. 모든차분유효/전체지원known/closedunknown비중첩을유지하고native중common밖만확장층으로둡니다.'),
('opportunity','3. 관측기회상한과모델점수를분리',P,'coverage={}',8,'각지원의표본수와완화3초기회상한을같은참조분모로집계합니다. common50.84/native96.03%상한은모델성능이아니고서로겹치는참조가있어상한을더하지않습니다.'),
('combine','4. 기존예측전부보존하고새지원후보만추가',P,'def combine(',9,'native전체peak/NMS3뒤common센터를제외하고모든부모예측에서3초초과한후보만추가합니다. 삭제/재가중없음이며새후보의FP도분리집계합니다.'),
('select','5. 검증선택freeze뒤전체개발집계',P,"dump(out/'validation_candidates.json'",4,'검증19에서λ.001/threshold.65가사전조건을통과했습니다. 선택freeze뒤에만train/all125를집계하며같은5008/581참조분모를유지합니다. 운영교체는아닙니다.'),
('verify','6. 마스크와매칭을독립재구성',B+'verify_native_extension_union.py',"for config in protocol['configs']:",15,'독립peak·Hungarian으로검증855행을대조하며선택125의375행도검사합니다. 앞부분mask375해시와지원상한750clip-mask검산은같은참조/guard임을확인합니다.'),
('account','7. 실제관찰과일대일할당경쟁을분리',B+'finalize_native_visual_review.py','def main():',18,'실제관찰12사례108출력장중고유102프레임을검산합니다. 참조와같은40초/280초후보도37초/277초후보가참조를차지해미매칭이며의미오탐으로단정하지않습니다. rawexport의agent:false와실제관찰기록을분리합니다.'),
('audit','8. 동등지원baseline과입력계보의한계감사',B+'audit_native_comparability.py','frozen=read(',9,'실제TCN dilations1/2/4와파생문맥때문에frozenMobile의유효지원은common입니다. 단순mask완화는같은native유효baseline이아닙니다. 원본OID비중복과주방독립성·AI의사라벨계보도구분합니다. 감사후사용자명시승인으로일시fit보류해제는별도addendum에기록했습니다.')]
sources=[(i,t,p,m,n,e,'고정입력·명시된지원과선택조건','검산가능한raw결과·해시·선택freeze','지원변경/참조/학습계보를분리해설명합니다.','큰F1상승이분류기만의독립일반화개선인가요?','아니요. 지원확대효과와반복개발검증을포함합니다. AI출처/검수상태는유지하고운영교체는별도입니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'실행진입점부터해석/감사까지읽는순서이며직접호출관계주장아님'} for a,b in zip(specs,specs[1:])]
edges.append({'from':'select','to':'combine','kind':'calls','source_ids':['select'],'explanation':'선택freeze후조건부로combine(items,scores,threshold)를직접호출합니다.'})
build('S15P31E109-200','지원확대의 개발 경계 회복과 모델 개선을 어떻게 구분하는가?',sources,edges)
