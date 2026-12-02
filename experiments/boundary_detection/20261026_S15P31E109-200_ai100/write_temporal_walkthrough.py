"""Current8step guide, persistence study plus preserved failed feature hypothesis."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'temporal_gate_union.py'
specs=[
('freeze','1. 지속성가설을평가전에고정',P,'def design():',12,'부모18D추가후보를고정하고3radius×5gate만시험합니다. 비교기준은부모P/R유지+F엄격상승이며네가족누적60정책은독립평가가아닙니다.'),
('gate','2. 후보를새로만들지않고부분집합만남김',P,'def gate(',12,'각기존후보의1Hz이웃score최솟값으로거릅니다. Mobile예측삭제·새peak/NMS·추가위치생성없음입니다. 짧은맞는후보도잃을수있습니다.'),
('inputs','3. 같은125범위와부모SHA대조',P,"assert c.sha(H/'runs/linear_union_v1/predictions.json')",4,'기존125입력과부모예측/결과/scoreSHA를대조하고검증19만별도선택합니다. 과거4특성/target/score조립은제외합니다.'),
('evaluate','4. 검증15규칙을유한평가',P,"for config in protocol['configs']:",5,'같은common지원과전체참조FN분모에서각규칙의일대일매칭과P/R/F조건을확인합니다. native지원확대효과를섞지않습니다.'),
('selection','5. 실패하면새선택과전체평가없음',P,"dump(out/'validation_candidates.json'",4,'선택freeze가먼저입니다. 이번실제조건0/15로selected:null이고새all125선택예측은빈목록입니다. 최고F1만사후선택하지않습니다.'),
('verify','6. 독립시계·마스크·부분집합검산',B+'verify_temporal_gate_union.py',"for config in protocol['configs']:",15,'스칼라이웃최솟값으로다시거르고원Mobile보존/부모부분집합/매칭855행을대조합니다. 앞부분에서common125·이웃시계351도검사합니다.'),
('previous-features','7. 앞선1170D가설도별도로보존',B+'full_mobile_union.py','def load(out):',16,'앞선1170D는부모18D+Mobile576+abs차576으로같은loss88클립71원본38374행을사용했습니다. 그가설0/15실패를이번규칙의결과로섞지않습니다.'),
('baseline','8. 기존결합규칙과운영정책을구분',B+'linear_union.py','def combine(',7,'원래18D결합은고정Mobile전부+3초초과peak추가입니다. 개발검증이올라도전체125정밀도는감소했습니다. 새두가설이실패해도운영교체는없습니다.')]
sources=[(i,t,p,m,n,e,'고정raw입력·명시된사전조건','원시결과·해시·선택또는실패','입력/지원/선택의의미를보존합니다.','검산PASS가사람정답이나운영개선인가요?','아니요. 미검수AI참조의구현일치검사이며품질조건실패와사람검수는별도입니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'현재가설부터보존된배경까지읽는순서;직접호출주장아님'} for a,b in zip(specs,specs[1:])]
edges.append({'from':'evaluate','to':'gate','kind':'calls','source_ids':['evaluate'],'explanation':'검증루프가gate(val,parent,scores,radius,threshold)를직접호출합니다.'})
build('S15P31E109-200','시간지속성 가설의 조건실패를 어떤 증거로 보존하는가?',sources,edges)
