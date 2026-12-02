"""Curated current8step path; actual calls differ from reading order."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'full_mobile_union.py';V=B+'verify_full_mobile_union.py'
sources=[
('freeze','1. 새가설과실패조건을fit전에고정',P,'def design():',14,'1170D·3L2·600updates·15검증정책과이전18D결합이상P/R+엄격F1상승을고정합니다. 같은검증19반복·누적45정책을독립평가로부르지않습니다.','완료된18D결합·고정cache','새protocol·명시적조건','실패뒤threshold를확대하지않습니다.','F1만높으면선택하나요?','아니요. 이전18D결합의정밀도·재현율조건도함께통과해야합니다.'),
('features','2. 같은행에Mobile방향정보추가',P,'def load(out):',16,'부모18D와같은125개입력에단위정규화Mobile576D와abs시간차576D를추가합니다. encoder/decode는실행하지않습니다.','같은18D·cached embedding','1170D·descriptor/target/mask해시','새특성이무엇을추가하는지명시합니다.','학습원본77개모두loss에참여하나요?','아니요. 배정77개중실제native행을낸원본71개·88클립·38374행입니다.'),
('norm','3. 실제train행만정규화',P,'x=np.concatenate',7,'native유효train행만평균/표준편차를계산하고부모18차원정규화와targetmass동일성을assert합니다. 검증/과거4는정규화에들어가지않습니다.','38374train행·같은target','train-onlymean/std·positiveweight','고차원화외학습자료변경을막습니다.','고차원이면L2를단순mean하나요?','아니요. sum(w²)/18로부모와같은좌표별계수를유지합니다.'),
('fit','4. 고정된1171파라미터3모델학습',P,'for reg in protocol',20,'zeroinit선형모델을600fullbatchAdamupdates합니다. 모델당120초상한,localFP32,새encoder/API없음,score와모델해시를보존합니다.','train-only정규화행·3L2','3모델·고정125score','실패도재현할수있게원시결과를남깁니다.','중간점수가나쁘면더학습하나요?','아니요. 600updates와3L2를늘리지않습니다.'),
('union','5. 기존예측을전부보존하고먼후보추가',B+'linear_union.py','def combine(',7,'새score의peak/NMS3중모든기존Mobile예측에서3초초과한것만더합니다. 삭제/재가중은없으며추가FP는늘수있습니다.','Mobile예측·새score·commonmask','기존+추가시각','특성변경과결합규칙변경을섞지않습니다.','예측보존이면정밀도도보존되나요?','아니요. 추가헛방때문에정밀도가감소할수있습니다.'),
('select','6. 조건실패면새선택없음',P,"dump(out/'validation_predictions.json'",4,'검증19정책15개만선택조건을확인하고선택freeze뒤에만all125를집계합니다. 이번실제결과0/15여서새selected결과는빈목록입니다.','15정책·이전18D검증기준','selected:null·빈결과','관찰최고F1을사후채택하지않습니다.','실패하면기존rawrun을고치나요?','아니요. 새run과실패조건을보존하고기존정책을유지합니다.'),
('verify','7. 새채널과마스크를독립대조',V,'# Deliberately scalar',20,'rawcache에서정규화/시간차를다시구성하고1170D해시·native/commonmask·target해시를대조합니다. CPU재생375·Hungarian855도검사합니다.','원cache·guard·raw예측·모델','독립검산receipt','학습코드출력을그대로정답으로복사하지않습니다.','검산PASS가모델개선인가요?','아니요. 구현일치검산이며사전품질조건은0/15실패입니다.'),
('visual','8. 앞선실제프레임관찰의범위구분',B+'finalize_visual_review.py','notes=[',14,'앞선18D train-only12사례의실제9프레임관찰을별도보존합니다. AI일치/미일치는의미GT가아니며1170D실패원인으로단정하지않습니다.','실제108프레임·기존원본좌표','agent관찰·반례·한계','agent검토를사람reviewed로바꾸지않습니다.','사진을봤으니AI라벨이정답인가요?','아니요. 사람검수상태false는그대로이고1Hz비맹검관찰의한계가있습니다.')]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'기능을이해하는읽기순서이며직접함수호출을뜻하지않습니다.'} for a,b in zip(sources,sources[1:])]
edges.append({'from':'fit','to':'union','kind':'calls','source_ids':['fit'],'explanation':'검증threshold루프에서u.combine(vbase,scores,threshold)를직접호출합니다.'})
build('S15P31E109-200','고정특성 확장 가설의 조건실패와 실제관찰을 어떻게 구분하는가?',sources,edges)
