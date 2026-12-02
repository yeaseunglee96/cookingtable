"""Current8step guide distinguishing CPU execution proof from model selection."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'cpu_tree_native_union.py'
specs=[
('freeze','1. CPU모델과손실변경을fit전에고정',P,'def design():',14,'같은18D/native지원에서CPU비선형모델3개×threshold5개만확인합니다. 가중MSE와모델계열이함께바뀌고score는보정확률이아님을명시합니다.'),
('rows','2. 같은train행과target만학습배열로',P,'tx=np.concatenate',3,'train native유효38374행·88클립71원본만fit합니다. 삼각targetmass3207·같은cache18D를검사하고validation/test를학습배열에넣지않습니다.'),
('fit','3. CPU4threads·20트리chunk로학습',P,'with threadpool_limits(limits=4):',10,'leaf7/15/31각200트리까지warmstart합니다. 20트리chunk사이STOP/45초softbudget을확인하며early_stopping=False라검증19내부선택을추가하지않습니다.'),
('score','4. CPU모델과125score를보존',P,'fitwall=time.perf_counter()',5,'fitwall/processCPU와cached125score시간을따로기록합니다. joblib모델·rawscore·모델SHA를남기고GPU를초기화하지않습니다. encoder추출시간과구분합니다.'),
('combine','5. 같은native에서후보모델만교체',P,'def combine(',9,'기존common예측은보호하고tree peak/NMS3중common밖·보호예측3초초과후보를더합니다. 이전linear native추가와같은지원의모델계열비교입니다.'),
('select','6. 0/15면최고F1도사후선택하지않음',P,"dump(out/'validation_predictions.json'",3,'검증19의부모P/R유지+F엄격상승이필수입니다. 관찰최고F56.52%도P53.36%조건실패여서selected:null·새all125최종결과없음입니다.'),
('replay','7. CPU복원모델로375score재생',B+'verify_cpu_tree_native.py','with threadpool_limits(limits=4):',10,'직렬화모델의설정/200트리를검사하고복원후125클립×3점수를계산했습니다. 저장score오차0,mask375·target행·Hungarian855도검산합니다. timer는모델로드후시작하므로로드시간으로부르지않습니다.'),
('support','8. 앞선지원확대와새CPU가설을분리',B+'native_extension_union.py','def combine(',9,'앞선지원확대의큰회복은문맥범위차이를포함합니다. 이번CPU가설은같은native지원이며품질조건은실패했습니다. AI100명시승인·출처/검수상태·운영미채택을유지합니다.')]
sources=[(i,t,p,m,n,e,'고정cache·train행·부모기준·사전조건','CPU실측·raw모델/score·선택또는실패','실행가능성/모델품질/지원범위를분리합니다.','CPU에서돌았으면새모델을채택하나요?','아니요. 실행과재생은확인됐어도품질0/15실패로부모연구정책과운영Mobile을유지합니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'실행/해석순서이며직접호출관계와구분'} for a,b in zip(specs,specs[1:])];edges.append({'from':'select','to':'combine','kind':'calls','source_ids':['select'],'explanation':'선택freeze뒤조건부combine(items,scores,threshold)를직접호출합니다.'})
build('S15P31E109-200','CPU 학습 가능성과 품질 조건 실패를 어떤 증거로 구분하는가?',sources,edges)
