"""Current8step guide for train-only grouped OOF without frozen-label leakage."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools/code_reader'));from make_examples import build
B='experiments/boundary_detection/20261026_S15P31E109-200_ai100/';P=B+'train_inner_oof.py'
specs=[
('folds','1. 원본77개를묶어held원본분리',P,'def fold_plan():',7,'seed200·OID정렬로26/26/25원본을나누고한원본의모든clip을같이둡니다. 각원본은held에한번,fit에두번들어가며원본교집합은없습니다.'),
('freeze','2. 내부30/outer새0선택범위를고정',P,'def design():',14,'train내부OOF는새모델선택용이고기존검증19노출120회를없애지않습니다. 기존보호예측은train전체라벨을봤을수있어이번순수모델OOF에섞지않습니다.'),
('inputs','3. train106배열/target만조립',P,'def load_train(out):',14,'125배열container에서train106만decompress하고검증19배열/target/score/metric은조립하지않습니다. 같은raw18D·nativeguard·참조4427/유효38374행을검사합니다.'),
('linear','4. foldFIT만정규화한CPU선형모델',P,'def fit_linear(',10,'각foldFIT의native행만mean/std와positiveweight를계산합니다. held원본은이계산과600step학습에들어가지않고학습뒤에만점수를예측합니다.'),
('tree','5. foldFIT bins/가중치만사용한CPUtree',P,'def fit_tree(',6,'트리도foldFIT행/target만fit하고held라벨은학습/가중치/bins에사용하지않습니다. class불균형가중은human/AI검수상태가중과다릅니다.'),
('fitloop','6. 18모델의heldscore를중복없이합성',P,'for kind,param in configs:',4,'3fold×선형3/tree3의heldscore만합칩니다. 같은clip이한모델설정에서두번합성되지않고각106clip이정확히한번들어가야합니다.'),
('select','7. 선형내부후보와tree조건선택freeze',P,'assert len(table)==30;',2,'OOF선형λ.01/.5가내부기준이고treeP/R동시유지설정0개로선형을내부후보로고정했습니다. 최종outer성능이나운영채택이아닙니다.'),
('verify','8. 원본배제/정규화/636CPU재생검산',B+'verify_train_inner_oof.py','for receipt in [x for x in training',18,'18fit메타·9fold정규화·636held재생오차0·6설정한번합성·9540Hungarian행을검산했습니다. 라벨출처/reviewstate는품질등급·자동가중으로해석하지않습니다.')]
sources=[(i,t,p,m,n,e,'고정train원본·시각cache·라벨기준·사전조건','fold별모델/heldscore·OOF합성·내부후보freeze','새모델학습범위와선택/평가의역할을분리합니다.','원본배제OOF점수가편향없는최종성과인가요?','아니요. 이OOF도내부설정선택용이며기존outer노출도이미있습니다. 이번outer새평가0·운영교체0입니다.') for i,t,p,m,n,e in specs]
edges=[{'from':a[0],'to':b[0],'kind':'reading_order','source_ids':[b[0]],'explanation':'읽기순서;함수호출관계와구분'} for a,b in zip(specs,specs[1:])];edges.extend([{'from':'fitloop','to':id,'kind':'calls','source_ids':['fitloop'],'explanation':'kind에따라fit_linear/fit_tree를조건부직접호출합니다.'} for id in ('linear','tree')])
build('S15P31E109-200','학습 원본 내부 OOF 선택과 라벨 출처·상태를 어떻게 구분하는가?',sources,edges)
