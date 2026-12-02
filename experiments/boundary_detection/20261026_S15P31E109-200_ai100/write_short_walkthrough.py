"""Re-author Task200 reading map for the bounded follow-up, not approval."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'))
from make_examples import build
P='experiments/boundary_detection/20261026_S15P31E109-200_ai100/short_linear.py'
def s(id,title,marker,n,e,i,o,q,a):return (id,title,P,marker,n,e,i,o,'초기125 원결과와 과거4를 보존하고 다음 가설은 사전에 고정해 분리합니다.',q,a)
definitions=[
 s('design','1. 작은 분류기의 질문과 예산 고정','def design():',15,'18차원 짧은 문맥·19개 학습 파라미터·3개 L2·5개 threshold·600step을 먼저 선언합니다. encoder·원본·마스크를 결과에 맞춰 바꾸지 않습니다.','고정 특성·이전125기준선','학습 전 프로토콜','기존125나 과거4 결과를 보고 범위를 늘리나요?','아니요. 이 회차는 정해진15검증 정책과 train/validation만 사용합니다.'),
 s('load','2. 과거4를 제외한125개만 입력','def load(',12,'최신 분할에서 test가 아닌106학습·19검증 클립만 조립합니다. 각 특성과 project SHA·개별 reviewed:false를 대조합니다. 공통 supervision JSON은 전체 metadata를 파싱하지만4개 특성·target·score를 만들지 않습니다.','학습106·검증19 클립 metadata','해시를 확인한125입력','과거4가 최적화에 들어가나요?','아니요. feature/target/score 코호트에서 제외하며 normalization·학습·선택에도 쓰지 않습니다.'),
 s('features','3. frozen576임베딩을18차원으로 요약','features=c.NS',12,'고정 임베딩의 전후2초와 공간차분 대비를18차원으로 만듭니다. 기존 TCN 점수 두 열을 빼서 새 분류기는 TCN을 호출하지 않습니다.','576임베딩·45차분·실제PTS','18차원 descriptor·삼각 target','encoder도 함께 학습하나요?','아니요. 이미 고정된 cache를 재사용하고 최종 linear19파라미터만 학습합니다.'),
 s('support','4. 같은 지원과 짧은 지원을 구분','def native_mask(',5,'주 비교는 기존 i-11..i+8 공통 지원을 유지합니다. 자체 i-4..i+3 감도는 지원 기회가 달라지는 별도 분석이며 선택에 사용하지 않습니다.','실제PTS·known구간·closedunknown','common/native 두 마스크','native 재현율 증가를 모델만의 효과로 부르나요?','아니요. 문맥 길이와 가용 범위 변화가 섞인 감도 결과입니다.'),
 s('normalize','5. 학습 자료만으로 평균과표준편차 계산','x=np.concatenate(',6,'normalization과 positive weight는 train106의 native 유효 표본에서만 계산합니다. validation은 이 계산에 섞지 않습니다.','학습106의 유효18D 표본·target','train-only mean/std/positive weight','검증도 정규화 평균에 섞으면 되나요?','아니요. 선택 자료의 분포 정보가 학습 전처리에 들어갈 수 있습니다.'),
 s('fit','6. 고정600step으로3모델 학습','for reg in protocol',20,'각 L2마다19파라미터 logistic 모델을 zero-init하고 fullbatch Adam600step을 실행합니다.120초/모델 예산과 STOP을 지키며 실패·loss·가중치를 보존합니다.','고정 train 행렬·3개의L2','세 체크포인트·score·학습 receipt','좋은 점수가 나올 때까지 step을 늘리나요?','아니요. 이번 회차의600step을 바꾸지 않고 실패도 저장합니다.'),
 s('selection','7. 검증19의공통지원만으로선택','feasible=[v',5,'15개 정책 중 고정 Mobile validation 정밀도·재현율을 모두 만족해야 합니다. F1·FP·L2·threshold 순서로 선택하고 하나도 없으면 기존 Mobile로 fallback합니다.','validation19 common-support 지표','선택 freeze 또는baseline fallback','native나전체125에서 더좋은 것을 고르나요?','아니요. 두 지표는 선택 이후 분리 보고용이며 과거4도 선택에서 제외합니다.'),
 s('result','8. 새회차와기존완료증거분리','result={};predictions',11,'선택된 경우 common/native와 train/validation/all개발 결과를 따로 저장합니다. 선택 실패 시 결과를 빈채로 보존하고 baseline fallback을 기록합니다.','선택 freeze·고정 예측','새run 결과/실패·운영승격false','학습 완료가 운영 채택인가요?','아니요. 독립 검산·한계·MR 보존은 별도이며 promotion_allowed:false입니다.')]
edges=[{'from':a,'to':b,'kind':'data_flow' if a!='design' else'reading_order','source_ids':[b],'explanation':'설명된 입력이 다음 단계의 고정 계산·선택으로 전달됩니다.'} for a,b in zip([x[0] for x in definitions],[x[0] for x in definitions][1:])]
build('S15P31E109-200','AI100 짧은 문맥18차원 분류기는 무엇만 학습하고 어떻게 검증하는가?',definitions,edges)
