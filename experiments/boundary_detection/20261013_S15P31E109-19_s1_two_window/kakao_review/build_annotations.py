"""카톡 공유 영상 5편의 행동 시작/끝 표(어시스턴트 검토 초안).
방법은 팀원 MR(experiments/visual_action_annotations/U84grB8u_-k)과 같다:
1fps 전체 개요 시트로 구간을 잡고, 0.4초 간격 조밀 시트로 경계를 확인했다.
사람 라벨이 아니며 독립 검토 전이다. 팀 수동 라벨링 DB에는 넣지 않는다."""
import json, csv, hashlib, subprocess, re
from pathlib import Path
import imageio_ffmpeg

HERE = Path(__file__).parent
SRC = Path(r'C:/Users/SSAFY/Documents/카카오톡 받은 파일')
STEP = 0.4

# (시작초, action_code, 설명, kind) — 끝은 다음 구간 시작. 마지막 구간 끝은 영상 길이.
V = {
 'K1': ('KakaoTalk_20261013_202938204.mp4', '김치볶음밥(삼겹살)', [
  (0.0, 'porkbelly_addition', '삼겹살을 집게로 팬에 올림', 'action'),
  (1.6, 'pepper_seasoning', '후추 뿌림', 'action'),
  (3.6, 'porkbelly_frying', '원형으로 놓인 삼겹살 굽기(편집 컷)', 'state'),
  (6.0, 'green_onion_addition', '대파를 그릇에서 부음', 'action'),
  (7.2, 'stir_fry', '집게로 볶기', 'action'),
  (10.0, 'soy_sauce_addition', '간장을 국자로 부음', 'action'),
  (12.4, 'stir_fry', '볶기(수증기)', 'action'),
  (14.0, 'kimchi_addition', '김치를 집게로 넣음', 'action'),
  (15.2, 'stir_fry', '김치와 함께 볶기', 'action'),
  (17.6, 'stir_fry', '김치가 익은 상태로 볶기(편집 컷·외관 변화)', 'state'),
  (19.2, 'rice_addition', '밥 그릇을 엎어 넣음', 'action'),
  (20.8, 'ssamjang_addition', '쌈장을 밥 위에 올림', 'action'),
  (22.8, 'stir_fry', '밥과 섞어 볶기', 'action'),
  (29.6, 'seaweed_addition', '김가루 뿌림', 'action'),
  (31.2, 'corn_addition', '옥수수 넣음', 'action'),
  (32.4, 'egg_addition', '달걀을 깨서 올림', 'action'),
  (34.4, 'sesame_addition', '깨 뿌림', 'action'),
  (36.0, 'finished_display', '완성 화면(끝 자막)', 'state'),
  (37.6, 'egg_mixing', '달걀을 섞음', 'action')]),
 'K2': ('KakaoTalk_20261013_202949700.mp4', '치즈 김치볶음밥(스팸)', [
  (0.0, 'oil_addition', '식용유를 숟가락으로 두름', 'action'),
  (1.6, 'green_onion_addition', '대파 넣음(편집 컷)', 'action'),
  (2.4, 'kimchi_addition', '김치 넣음', 'action'),
  (3.6, 'onion_addition', '양파 넣음', 'action'),
  (4.4, 'spam_addition', '스팸 넣음', 'action'),
  (5.6, 'gochujang_addition', '고추장 넣음', 'action'),
  (7.2, 'chili_powder_addition', '고춧가루 넣음', 'action'),
  (8.8, 'sugar_addition', '설탕 넣음', 'action'),
  (10.0, 'soy_sauce_addition', '진간장 넣음', 'action'),
  (10.8, 'garlic_addition', '다진마늘 넣음', 'action'),
  (12.0, 'stir_fry', '볶기(편집 컷)', 'action'),
  (15.2, 'seasoning_addition', '소고기 다시다 넣음', 'action'),
  (17.2, 'rice_addition', '밥 두 공기 넣음', 'action'),
  (19.6, 'stir_fry', '밥과 섞어 볶기', 'action'),
  (24.4, 'rice_molding', '볶음밥을 그릇에 눌러 담음', 'action'),
  (26.0, 'rice_dome_plating', '그릇을 엎어 돔 모양으로 놓음', 'action'),
  (27.2, 'mozzarella_addition', '모짜렐라 치즈를 둘레에 놓음', 'action'),
  (29.6, 'lid_close', '뚜껑 덮음', 'action'),
  (30.4, 'cheese_melted', '치즈가 녹은 상태(편집 컷)', 'state'),
  (31.6, 'egg_addition', '달걀프라이 올림', 'action'),
  (33.2, 'parsley_addition', '파슬리 뿌림', 'action'),
  (35.6, 'sesame_addition', '참깨 뿌림', 'action'),
  (37.2, 'finished_display', '완성 화면', 'state')]),
 'K3': ('KakaoTalk_20261013_203012100.mp4', '간장치킨', [
  (0.0, 'oil_addition', '식용유 부음', 'action'),
  (0.8, 'chicken_addition', '닭고기를 집게로 기름에 넣음', 'action'),
  (4.0, 'deep_frying', '튀기기(뒤집기 포함)', 'state'),
  (11.6, 'drain_fried_chicken', '튀긴 닭을 건져 기름 뺌(편집 컷)', 'action'),
  (13.6, 'soy_sauce_addition', '빈 팬에 진간장 부음', 'action'),
  (14.8, 'starch_syrup_addition', '물엿 부음', 'action'),
  (16.4, 'cooking_wine_addition', '맛술 부음', 'action'),
  (18.0, 'garlic_addition', '다진마늘 넣음', 'action'),
  (18.8, 'oyster_sauce_addition', '굴소스 넣음', 'action'),
  (20.4, 'sauce_mixing', '소스 섞기', 'action'),
  (22.0, 'sauce_simmer', '소스가 끓는 상태(편집 컷)', 'state'),
  (22.4, 'fried_chicken_addition', '튀긴 닭을 소스에 넣음', 'action'),
  (23.6, 'sauce_coating', '닭에 소스를 버무림', 'action'),
  (26.8, 'sauce_coating', '소스가 졸아 윤기 나는 상태로 버무림(편집 컷·외관 변화)', 'state'),
  (32.8, 'cheongyang_pepper_addition', '청양고추 넣음', 'action'),
  (33.6, 'green_onion_addition', '대파 넣음', 'action'),
  (34.8, 'sesame_addition', '참깨 뿌림', 'action'),
  (36.0, 'sesame_oil_addition', '참기름 두름', 'action'),
  (37.2, 'final_mixing', '전체 섞기(제목 자막 포함)', 'action')]),
 'K4': ('KakaoTalk_20261013_203028380.mp4', '크림 넓적당면', [
  (0.0, 'noodle_soaking_display', '불린 넓적당면 보여줌', 'state'),
  (1.6, 'butter_melting', '버터를 팬에 녹임(편집 컷)', 'action'),
  (4.4, 'garlic_addition', '마늘 넣음', 'action'),
  (5.6, 'bacon_addition', '베이컨 넣음', 'action'),
  (6.4, 'onion_addition', '양파 넣음', 'action'),
  (7.6, 'vietnamese_pepper_addition', '베트남고추 넣음', 'action'),
  (8.0, 'salt_seasoning', '소금 뿌림', 'action'),
  (9.6, 'pepper_seasoning', '후추 뿌림', 'action'),
  (11.2, 'stir_fry', '주걱으로 볶기', 'action'),
  (16.8, 'milk_addition', '우유 부음', 'action'),
  (20.0, 'water_addition', '물 부음', 'action'),
  (21.6, 'oyster_sauce_addition', '굴소스 넣음', 'action'),
  (22.8, 'noodle_addition', '넓적당면이 들어간 상태(편집 컷)', 'state'),
  (24.4, 'rice_cake_addition', '떡 넣음', 'action'),
  (25.2, 'cheddar_addition', '체다치즈 올림', 'action'),
  (27.2, 'stir_mix', '주걱으로 섞기', 'action'),
  (34.8, 'pepper_seasoning', '후추 뿌림', 'action'),
  (36.8, 'parsley_addition', '파슬리 뿌림', 'action'),
  (37.6, 'finished_display', '완성 화면(제목·끝 자막)', 'state')]),
 'K5': ('KakaoTalk_20261013_203050619.mp4', '마제소바', [
  (0.0, 'red_pepper_oil_addition', '고추기름 두름', 'action'),
  (2.0, 'minced_beef_addition', '다진소고기 넣음', 'action'),
  (3.6, 'soy_sauce_addition', '진간장 넣음', 'action'),
  (4.4, 'garlic_addition', '다진마늘 넣음', 'action'),
  (6.0, 'stir_fry', '소고기 볶기', 'action'),
  (6.8, 'stir_fry', '소고기가 익어 갈색이 된 상태(편집 컷·외관 변화)', 'state'),
  (8.8, 'transfer_out', '볶은 소고기를 그릇에 덜어냄', 'action'),
  (10.8, 'tsuyu_addition', '쯔유 넣음', 'action'),
  (12.8, 'cooking_wine_addition', '미림 넣음', 'action'),
  (13.6, 'sugar_addition', '설탕 넣음', 'action'),
  (14.8, 'oyster_sauce_addition', '굴소스 넣음', 'action'),
  (16.0, 'chili_bean_sauce_addition', '두반장 넣음', 'action'),
  (17.2, 'noodle_addition', '칼국수 면을 물에 넣음', 'action'),
  (18.0, 'noodle_boiling', '면 삶기(편집 컷)', 'state'),
  (20.0, 'noodle_to_pan', '건진 면을 팬에 넣음', 'action'),
  (20.8, 'noodle_sauce_mixing', '면과 소스 섞기', 'action'),
  (25.2, 'noodle_tossing', '집게로 면 들어 버무림(편집 컷)', 'action'),
  (27.2, 'chives_addition', '부추 올림', 'action'),
  (30.4, 'beef_topping_addition', '볶은 소고기 올림', 'action'),
  (32.0, 'seaweed_addition', '김가루 올림', 'action'),
  (33.6, 'katsuobushi_addition', '가쓰오부시 올림', 'action'),
  (36.4, 'egg_yolk_addition', '노른자 올림', 'action'),
  (38.0, 'topping_display', '고명이 올라간 완성 상태', 'state'),
  (40.0, 'final_mixing', '젓가락으로 비비기', 'action'),
  (47.6, 'finished_display', '면을 들어 보여줌(제목 자막)', 'state')]),
}


def duration(p):
    out = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-i', str(p)], capture_output=True, text=True, encoding='utf-8', errors='replace').stderr
    h, m, s = re.search(r'Duration: (\d+):(\d+):([\d.]+)', out).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


summary = {}
for vid, (fname, dish, segs) in V.items():
    p = SRC / fname; dur = duration(p); sha = hashlib.sha256(p.read_bytes()).hexdigest()
    tl = []
    for i, (st, code, desc, kind) in enumerate(segs):
        en = segs[i + 1][0] if i + 1 < len(segs) else round(dur, 2)
        tl.append({'id': f'{vid}-S{i:03d}', 'start_seconds': st, 'end_seconds': en, 'action_code': code, 'action': desc, 'kind': kind,
                   'start_uncertainty_seconds': [0, 0] if i == 0 else [round(max(0, st - STEP), 2), st]})
    ann = {'metadata': {'video_id': vid, 'dish': dish, 'source_file': fname, 'source_sha256': sha, 'duration_seconds': round(dur, 2),
                        'time_axis': '재생 시각(초)', 'interval_convention': 'half-open [start,end)',
                        'annotation_origin': '어시스턴트(Claude) 시각 검토: 1fps 개요 시트 + 0.4초 조밀 시트. 팀원 MR U84grB8u_-k 방식과 동일',
                        'independent_human_reviewed': False, 'boundary_review_step_seconds': STEP,
                        'default_boundary_uncertainty_seconds': STEP, 'edited_video': True,
                        'limitations': ['편집된 레시피 숏폼: 컷·시간 압축·자막 포함. 경계 다수가 편집 컷과 겹친다.',
                                        '시각은 0.4초 격자 추정치이며 물리적 동작 순간이 아니다.',
                                        '독립 사람 검토 전 초안이다. 사람 정답으로 쓰지 않는다.']},
           'timeline': tl}
    out = HERE / vid; out.mkdir(exist_ok=True)
    json.dump(ann, open(out / 'annotations.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    with open(out / 'ACTION_TABLE.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(['start_seconds', 'end_seconds', 'action_code', 'action', 'kind'])
        for s in tl: w.writerow([s['start_seconds'], s['end_seconds'], s['action_code'], s['action'], s['kind']])
    summary[vid] = {'dish': dish, 'duration': round(dur, 2), 'segments': len(tl), 'boundaries': len(tl) - 1}
json.dump(summary, open(HERE / 'summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False))
