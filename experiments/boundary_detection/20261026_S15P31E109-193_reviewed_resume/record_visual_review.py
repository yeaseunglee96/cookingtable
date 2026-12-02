"""Record the assistant's inspected22 strips separately from human reference flags."""
import run as core
H=core.H/'runs/case_diagnostic_v1'
observations={
'case001':'빈 웍에 기름병이 들어오고 이후 바닥 기름 고임과 웍을 들어 기울이는 모습이 보인다. FN9초는 라벨의 Adding oil→Heating the oiled wok 경계다.',
'case002':'전후 다섯 장 모두 같은 팬의 고기·채소를 주걱으로 뒤섞는다. 검수 라벨은195–238.954초 하나의 Cooking beef and vegetables 구간이다.',
'case003':'동일 팬·재료를 주걱으로 계속 뒤섞고 음식 배치가 달라진다. case002와 같은 넓은 검수 구간 안이다.',
'case004':'기름병이 두 번째 장에서 팬 위로 들어오고 이후 팬 바닥에 기름이 남는다. 추가 예측10.01초의 화면이다.',
'case005':'case004와 같은 시각·영상이다. 영상상의 기름 상태 변화는 보이지만 FN10초가 남는 이유는 가까운5/8/10초 참조들의 매칭 배정을 따로 확인해야 한다.',
'case006':'주걱이 이미 팬 위에 있는 상태에서 파스타를 다시 젓고 들어 올리는 모습이다. 검수 Mixing ingredients 구간 내부의283초다.',
'case007':'처음 세 장은 파스타가 팬에 있고 뒤의 두 장은 주걱으로 크게 젓는다. 검수 Cooking pasta in sauce 구간 내부이므로 시각적 움직임 시작을 별도 정답으로 추가하지 않는다.',
'case008':'가운데 장에서 파스타가 소스 위에 새로 쌓이고 이후에도 남는다. 검수 Adding pasta→Cooking pasta with sauce 부근이다.',
'case009':'빈 팬 상태가 유지되고 가운데 장에 손이 화구 손잡이 쪽으로 들어온다. 원본 시작 가까이1초 경계이며 clamp로 전후 요청시각이 중복될 수 있다.',
'case010':'빈 팬·화구와 손의 제어 동작이 보이고 마지막 장에 기름병이 들어온다. 전체 장면 내용이 크게 바뀌지 않는 초기 미세 단계다.',
'case011':'같은 냄비·어묵/재료가 보이며 뒤의 장에서 주걱이 들어와 움직인다. 다섯 장만으로 소스가 실제 들어오는 순간은 확정하지 못한다.',
'case012':'화구 불꽃 크기가 전후 달라지고 재료 배치는 유사하며 주걱이 뒤에 들어온다. 검수 Adding sauce 경계지만 소스 투입을 이 표본만으로 확정하지 않는다.',
'case013':'팬 위로 기름병이 들어오고 이후 바닥에 기름이 퍼져 있다. 초기 Adding oil 경계의 세밀한 동작이 보인다.',
'case014':'처음에는 크림색 음식이 놓인 팬이 있고 이후 주걱이 들어와 젓는다. 검수 Leaving to cook→Mixing ingredients 부근의 동작 시작이다.',
'case015':'팬의 햄·양파 등은 이미 놓여 있고 가운데부터 주걱이 들어와 뒤섞는다. 검수 Adding ingredients→Cooking ingredients 부근이며 추가 재료가 들어오는 모습은 이 표본에서 보이지 않는다.',
'case016':'처음 두 장은 재료가 놓인 팬이고 가운데부터 주걱이 들어와 움직인다. 검수 Leaving to cook의55–124초 구간 안이라 행동 시작처럼 보여도 정답 경계로 수정하지 않는다.',
'case017':'전후 모두 주걱으로 파스타를 젓고 재료를 섞는다. 검수 Cooking pasta의 긴 구간 내부다.',
'case018':'가운데부터 햄/베이컨으로 보이는 조각과 손이 들어오고 이후 팬에 재료가 더 남는다. 재료 종류는 이미지 추정이며 검수 문구를 바꾸지 않는다.',
'case019':'팬 위로 기름병이 들어오고 이후 기름 고임이 보인다. 참조7초는 초기 Adding oil 시작 부근이다.',
'case020':'전후 계란과 주걱이 있고 노른자를 깨며 계란 형태가 달라진다. 검수 Cooking eggs의32–65초 내부다.',
'case021':'가운데 장에 여러 색의 작은 채소 조각이 새로 들어와 이후 계란과 섞여 남는다. 짧은 투입/조리 경계들이65/67/68/69초로 인접한다.',
'case022':'계란을 팬에 넣고 조리하는 연속 모습이 보인다. 검수 문구 Cooking eggs/Cooking egg와 짧은 투입 구간이 인접하지만 이를 근거로 체크나 경계를 바꾸지 않는다.'}
cases=core.read(H/'cases.json');assert set(observations)=={c['case_id'] for c in cases}
rows=[]
for c in cases:
    assert core.sha(core.R/c['image_path'])==c['image_sha256']
    rows.append({'case_id':c['case_id'],'oid':c['oid'],'review_path':c['review_path'],'image_path':c['image_path'],'image_sha256':c['image_sha256'],
                 'observed':observations[c['case_id']],'scope':'five exported frames only, offsets-4/-2/0/+2/+4s; no continuous-play verification',
                 'reviewer_type':'assistant_visual_inspection','human_reference_changed':False})
obj={'at':core.now(),'kind':'agent_visual_inspection_complete','source_sha256':core.sha(__file__),'parent_cases_sha256':core.sha(H/'cases.json'),
     'visual_cases':22,'frames_seen':110,'human_review_status':'unchanged; this receipt is not human-reviewed training data',
     'cache_only_videos':8,'cache_only_visual_causes':'unknown; no frames viewed',
     'observations':rows,'interpretations':['Several sampled added-unmatched cases show ongoing stirring or a fresh utensil movement inside a broader reference segment.',
        'Other sampled matched cases show added material or motion onset; suppressing all motion would also remove real labeled transitions.',
        'Small hand/control changes, oil boundaries, and closely adjacent references remain limitations of1fps and matching granularity; no population-wide cause claim.']}
core.dump(H/'visual_review.json',obj)
core.event(H,'agent_visual_reviewed',H/'visual_review.json',{'visual_cases':22,'frames':110,'checkbox_changes':0},validation_scope='assistant inspected five frames per case on hydrated8 only; no continuous video or cache-only visual cause verification')
print('VISUAL_REVIEW_RECORDED',len(rows))
