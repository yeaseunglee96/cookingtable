"""Latest Task200 curated reading map for a distinct finite union hypothesis."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
P='experiments/boundary_detection/20261026_S15P31E109-200_ai100/linear_union.py'
defs=[('freeze','1. 실패를 바꾸지 않고 별도 질문 고정','def design():',14,'standalone18D 실패는 보존하고 기존 Mobile 예측과의 상호 보완성만 새run에서 확인합니다. 같은 검증19를 다시 보므로 독립 새 증거로 부르지 않습니다.','고정 Mobile·이전3모델score·15정책','새 freeze','실패한 run의 범위를 늘리지 않습니다.','이것이 이전 실패의 threshold를 다시 늘리는 것인가요?','아니요. 이전run은완료보존하고결합규칙이 다른별도질문으로15정책만고정합니다.'),
('load','2. 과거4 없이초기125를대조','def load(out):',17,'기존125 raw 예측과 같아야 하며 feature/project SHA·closed support·point참조를 대조합니다. 과거4 feature/target/score는 조립하지 않습니다.','이전125 raw·특성PTS·guard','common 유효125 입력','기준선과 참조/지원이 바뀌지 않게 합니다.','전체129 결과를선택에섞나요?','아니요. 선택은validation19만이고과거4는제외합니다.'),
('union','3. 원예측을모두남기고먼후보만추가','def combine(',7,'학습score의local peak/NMS3 후보 중모든Mobile예측에서3초넘게떨어진것만추가합니다. 원예측을삭제하거나재가중하지않습니다.','고정Mobile시각·학습score·threshold','원예측+추가후보','원예측을잃는효과와추가헛방을구분합니다.','추가후보가 생기면정밀도도오르나요?','아니요. 추가후보의맞음/헛방비율에따라정밀도가낮아질수있습니다.'),
('score','4. 새학습없이15검증조합확인','for config in protocol',8,'저장된3개score와5threshold만재사용합니다. 검증19에서원예측보존에따라TP가줄지않는지도assert합니다.','동일score·common지원·validation19','15개검증지표·추가개수','새encoder/optimizer/API를호출하지않습니다.','추가 후보가많으면자동으로좋다고하나요?','아니요. 정밀도와재현율조건및엄격F1이득을함께봅니다.'),
('choose','5. P/R유지와엄격F1이득일때만선택','selected=max(',2,'기존Mobile이상P/R과F1엄격증가가필수입니다. F1·FP·추가개수·L2·threshold로동률을해결하고없으면baselinefallback합니다.','15정책의validation결과','선택freeze또는fallback','동일결과를새개선으로부르지않습니다.','native나전체125결과로다시고르나요?','아니요. 이회차는common검증19만선택에씁니다.'),
('report','6. 선택후전체개발을분리집계','results={};allrows',6,'선택freeze후train106·validation19·all개발125를각각집계합니다. 전체개발점수와검증선택점수는일반화근거가아닙니다.','선택freeze·같은125 입력','새결과/실패·promotion:false','선택실패시정책확장없이보존합니다.','좋은개발지표가배포승인인가요?','아니요. 독립검산과MR보존후에도운영채택은별도입니다.')]
sources=[(id,title,P,marker,n,e,i,o,r,q,a) for id,title,marker,n,e,i,o,r,q,a in defs]
edges=[{'from':a[0],'to':b[0],'kind':'data_flow','source_ids':[b[0]],'explanation':'고정된값이후속계산으로전달되며읽기순서와실제추가규칙을연결합니다.'} for a,b in zip(defs,defs[1:])]
casefile='experiments/boundary_detection/20261026_S15P31E109-200_ai100/visual_union_cases.py'
if (R/casefile).exists():
 sources.extend([
 ('case-clock','7. 별도사례의실제영상시계를보정',casefile,'def calibrate(',5,'train-only고정12사례에서첫nativePTS/timebase를관찰합니다. 전체원본을다시decode한것처럼표시하지않고clip시계와manifest원본offset을구분합니다.','검증된clipOID·기존FFmpeg','첫nativePTS·timebase·로그·command','요청시간을실제프레임시각이라고바꾸지않습니다.','copyts플래그만있으면시계가보장되나요?','아니요. 관찰된PTS/timebase와seek범위·bucket·framecount를추가검사합니다.'),
 ('case-export','8. 프레임해시와검수상태를분리',casefile,'def extract_case(',23,'후보±4초9장을추출해rawRGB/PNG해시·실제PTS·원본mapped좌표를저장합니다. Pretendard로표시하고export의agent_visual_reviewed:false를후속관찰기록과분리합니다.','실제9RGB프레임·clip/source좌표','108장·contact·원본상태보존receipt','에이전트관찰을human reviewed로올리지않습니다.','사례그림이생기면사람검수완료인가요?','아니요. 실제에이전트관찰도별도addendum이며사람JSON의체크박스는바꾸지않습니다.')])
 edges.extend([{'from':'report','to':'case-clock','kind':'reading_order','source_ids':['case-clock'],'explanation':'수치회계후별도train-only사례관찰진입점;직접함수호출관계주장아님'},{'from':'case-clock','to':'case-export','kind':'data_flow','source_ids':['case-export'],'explanation':'관찰된calibration값을export의시계역변환과PTS검사에사용'}])
build('S15P31E109-200','기존 예측 보존 결합과 실제프레임 사례는 무엇을 확인하는가?',sources,edges)
