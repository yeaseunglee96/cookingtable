"""Current8step guide from finite suppression to preserved support/visual evidence."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'dedupe_native_union.py'
specs=[
('freeze','1. 부분집합가설과identity고정',P,'def design():',12,'기존native추가1818개만거르는15설정과부모P/R유지+F엄격상승조건을고정합니다. radius3/.65는부모동일control이며새개선이아닙니다.'),
('subset','2. 보호예측을남기고추가후보만억제',P,'def subset(',12,'common예측전부보호,기존추가후보만scorethreshold와NMS로부분집합선택합니다. 높은score·이른시각tie를따르며새위치/peak/fit는없습니다.'),
('load','3. 부모와고정scoreSHA대조',P,"assert c.sha(H/'runs/native_extension_union_v1/predictions.json')",3,'검산완료부모raw결과와scoreSHA를대조하고125개중검증19만조건선택에사용합니다. 과거4특성/score는제외합니다.'),
('evaluate','4. 검증15설정과동일성검사',P,"for config in protocol['configs']:",5,'같은native지원·참조분모에서15설정을평가하고identitycontrol은부모와예측/지표가정확히같아야합니다. 제약을사후완화하지않습니다.'),
('select','5. 조건0/15면새선택없음',P,"dump(out/'validation_candidates.json'",4,'실제0/15조건실패로selected:null이며새all125선택결과는빈목록입니다. 다른14설정은검증TP를잃어부모정책을유지합니다.'),
('verify','6. 독립정렬·충돌·Hungarian검산',B+'verify_dedupe_native_union.py',"for config in protocol['configs']:",15,'NumPy정렬/최소거리로부분집합을다시계산하고보호285행·Hungarian855·identity19행을검사합니다. 부모의독립지원검산SHA도계승합니다.'),
('support','7. 앞선지원확대효과보존',B+'native_extension_union.py','def combine(',9,'앞선native추가는common밖에서부모예측3초초과한것만더했습니다. 이번은지원확대결과를다시고치지않고그후보만거르는별도질문입니다.'),
('visual','8. 실제관찰과할당경쟁의한계',B+'finalize_native_visual_review.py','def main():',18,'12사례108출력장중102고유프레임,참조와같은2후보의일대일경쟁을관찰했습니다. 이관찰이전체후보의무손실NMS를보장하지않으며사람GT도아닙니다.')]
sources=[(i,t,p,m,n,e,'고정부모raw·score·지원·사전조건','검산가능한예측·원시표·선택또는실패','지원/후보/매칭범위를섞지않습니다.','관찰한중복을없애면항상재현율도유지되나요?','아니요. 서로가까운별도경계도잃을수있고이번실제0/15실패로부모정책을유지했습니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'이해를위한읽기순서;직접함수호출과구분'} for a,b in zip(specs,specs[1:])];edges.append({'from':'evaluate','to':'subset','kind':'calls','source_ids':['evaluate'],'explanation':'검증루프에서subset(val,parent,scores,radius,threshold)를직접호출합니다.'})
build('S15P31E109-200','중복억제 실패와 앞선 지원확대 회복을 어떻게 분리하는가?',sources,edges)
