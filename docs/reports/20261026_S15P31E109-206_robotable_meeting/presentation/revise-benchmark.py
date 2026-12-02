"""Replace three abstract labeling slides with existing measured cases."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
p=HERE/'slides.json'
d=json.loads(p.read_text(encoding='utf-8'))
for i,s in enumerate(d['slides']): s.setdefault('legacyIndex',i)
config={
 4: ('repeat','토마토 파스타2의 라벨 범위',
     '01:54 검출은 회사 참조와 일치하고, Dataset 참조와는 어긋납니다.',
     '기존 벤치마크 fig13_timeline_pasta2를 같은 원본 80~131초로 확대했다. 회사 참조는 80~98초 볶기, 99~113초 끓이기, 114~120초 저어서 볶기, 121~129초 끓이기다. 개인 Dataset은78~131초 Cooking bacon and vegetables 한 구간이다. 화면의 젓기는 회사 원문 저어서 볶기의 축약이다. IVN 분당4후보의 실제82/99/114초를 표시한다. ±3초 일대일 조건에서114초 예측은 회사114초 경계와 맞고 Dataset의 가장 가까운131초 경계와17초 차이다. 서로 다른 출처의 라벨이며 개인 누락 또는 회사 정답을 새로 확정한 것이 아니다. 평가 대상 동작 범위를 맞추지 않으면 같은 검출의 TP/FP 판정이 달라짐을 보여준다. 개인 파일의 해당 구간 reviewed:true를 직접 확인했다. 기존 CSV·JSON·상태는 변경하지 않았다. 프레임82/104/116초는 새로 추출했고 의미를 새 라벨로 확정하지 않았다.',
     'label_benchmark_evidence.json:pasta; 기존 benchmark fig13_timeline_pasta2.svg 및 make_figures.py; spreadsheet/labels/토마토_파스타2__237df28acd31.csv; Dataset/annotations/sha256-237df28acd31/labels_진미리.csv/.json'),
 5: ('short','짧은 투입 구간의 경계 누락',
     '분말·후추·고추 투입 사이의 경계가 선택에서 빠졌습니다.',
     '토마토 파스타2의145~180초를 확대했다. 회사 참조는154~155초 분말(미상)투입,159~161초 후추 투입,169~172초 고추 찢어서 투입이다. 화면의 이름과 길이는 회사 참조의 원문 기록이며 새 영상 검수가 아니다. IVN w=2초 변화 곡선은 기존 fusion_v1의361표본 중145~180초 숫자를 그대로 사용했다. 점수는 영상별 median/MAD로 표준화하고[-3,10]으로 제한한 값이며 확률이 아니다. 선택 경계는 learned_fusion_v1의 fuse_ivn, 분당4개 예산의 기존24후보 중 이 창에 있는173초다. ±3초여도154/155/159/162초 참조 경계는 이 창의 후보로 맞힐 수 없다.169/173초와173초 예측은 일대일로 하나만 연결 가능하다. 예산·최소간격·특징의 영향을 각각 분리한 인과 실험은 아니다. AI100 최신실험과 별도인 과거 개발벤치마크 사례다. 프레임154/160/170초는 실제 추출 PTS이며1Hz표본만으로 투입의 정확한 시작을 새로 확정하지 않는다.',
     'label_benchmark_evidence.json:pasta.curve/predictions; runs/20261022_fusion_v1/curves_sha256-237df28acd31.npz; runs/20261022_learned_fusion_v1/candidates/sha256-237df28acd31.json'),
 6: ('erased','불고기3의 투입 구간 삭제',
     '짧은 투입 삭제 후, 전체 영상 재현율이 77.3%에서 68.2%로 감소했습니다.',
     '회사 시트의 식용유 투입은6~8초다. 실제 판독은6초 예열,7/8초 투입,9초 예열이다. 기존 A절차의 경계6.5/8.5초가 B 한쪽확인+끝판독 절차에서는 사라진다. B는8초 투입을9초 예열 판독으로 덮어써서 초기에 주변이 다른지 확인하는 분할을 막는다. 단순히 기존 경계만 삭제하는 필터가 아니라 관측 선택/확인/상태 처리까지 이어진 결과다. 전체 영상은회사참조22경계, ±5초 일대일 매칭에서 A TP17/예측21, B TP15/예측19, 재현율77.27→68.18%, 정밀도80.95→78.95%다. 오차 허용 및 일대일 경쟁 때문에 사라진6.5/8.5예측을 특정 참조 경계와 임의로 한 쌍씩 연결하지 않는다. 회사 작성·검수 절차는 미기록이다. 역사적 판독과점수만 재사용했으며 새 모델 판독은0회다. 프레임6/8/9초는 원본에서 새로 추출했다. 최신AI100과 같은 실험이 아니다.',
     'label_benchmark_evidence.json:bulgogi; experiments/frame_sampling/20261022_S15P31E109-135_real_confirm_end/runs/20261022_bulgogi3/result.json; procedure.mjs; 기존pilot100 reads.json'),
}
for s in d['slides']:
 i=s['legacyIndex']
 if i not in config: continue
 kind,title,caption,note,source=config[i]
 s.update(benchmarkCase=kind,title=title,caption=caption,note=note,source=source,focusCount=1)
 s['objects']=[
  dict(kind='text',value=title,x=76,y=64,w=1128,h=100,size=48,color='#18243A',bold=True,align='left'),
  dict(kind='text',value=caption,x=76,y=614,w=1128,h=56,size=25,color='#18243A',bold=True,align='left'),
  dict(kind='text',value=f'{i+1:02}',x=1160,y=678,w=44,h=24,size=16,color='#596579',bold=False,align='left')]
# The previous tenth-boundary assumption is replaced by the actual same-video case.
d['slides']=[s for s in d['slides'] if s['legacyIndex']!=12]
for i,s in enumerate(d['slides']):
 for o in s['objects']:
  if o.get('kind')=='text' and o.get('y')==678: o['value']=f'{i+1:02}'
d['slides'][0]['note']='S1의 역할과 실제 라벨·예측의 차이를 설명한다. 상세 조건은 각 장의 노트에서 확인한다. 새 제품 전체 성능 발표가 아니다.'
p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Revised',len(d['slides']),'slides; 3 actual benchmark cases, hypothetical slide removed.')
