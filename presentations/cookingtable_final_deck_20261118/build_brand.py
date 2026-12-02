# index.html을 바꾸지 않고 로고 스타일 비교판 index_brand.html을 만든다.
#   python build_brand.py
# 바뀌는 것: brand.css를 덧붙이고, 구간 표지 4장을 노란 바탕 + 미미로 바꾼다. 장 수·대본·클릭 수는 그대로.
import re
from pathlib import Path

HERE = Path(__file__).parent
s = (HERE / 'index.html').read_text(encoding='utf-8')
s = s.replace('<link rel="stylesheet" href="deck.css">', '<link rel="stylesheet" href="deck.css">\n<link rel="stylesheet" href="brand.css">', 1)
s = s.replace('<title>쿠킹테이블 최종 발표</title>', '<title>쿠킹테이블 최종 발표 (로고 스타일판)</title>', 1)

COVERS = {
    '서비스': ('02', '요리를 기록하는 앱', '02_tada'),
    '기술': ('03', '영상을 단계로 나누는 AI', '05_magnifier'),
    '결과': ('04', '외부 API 없이 Claude 수준', '09_wow'),
    '시연': ('05', '방금 만든 파스타 올리기', '11_cooking'),
}
count = 0
def cover(m):
    global count
    block = m.group(0)
    name = re.search(r'data-name="([^"]+)"', block).group(1)
    if name not in COVERS:
        return block
    n, desc, mimi = COVERS[name]
    script = re.search(r'<aside class="script">.*?</aside>', block, re.S).group(0)
    notes = re.search(r'<aside class="notes">.*?</aside>', block, re.S)
    count += 1
    video = re.search(r'<video class="bgv"[^>]*></video>', block).group(0)
    return (f'<section class="slide nochrome sect brand" data-sec="3" data-name="{name}">\n  {script}\n'
            f'  <div class="cv-frame">{video}</div>\n'
            f'  <img class="cv-mimi" src="assets/mimi/{mimi}.png" alt="">\n'
            f'  <div class="cv-txt"><p class="cv-n">{n}</p><p class="cv-k">SECTION</p>'
            f'<h2 class="cv-t">{name}</h2><p class="cv-d">{desc}</p></div>\n'
            + (f'  {notes.group(0)}\n' if notes else '') + '</section>')

# 구간 표지는 기존판(영상 꽉 채움)을 그대로 쓴다(2026-11-17 사용자 결정).
# 노란 표지 시안을 다시 보려면 아래 줄의 # 를 지우고, 커밋 491cf4b7f5의 brand.css에서 .sect.brand 규칙을 가져온다.
# s = re.sub(r'<section class="slide nochrome sect vbg".*?</section>', cover, s, flags=re.S)

# 제목 옆 짝꿍 캐릭터: 제목 글자 일부로 찾는다(장 순서가 바뀌어도 따라감)
BUDDIES = [
    ('단계가 필요합니다', 'mimi/03_point'),
    ('로보터블이 낸 과제', 'brand/camera'),
    ('라벨 작업', 'mimi/06_shrug'),
    ('데이터로 만드는 비용', 'mimi/04_think'),
    ('데이터 수집 창구', 'brand/radish'),
    ('단계별로 나눕니다', 'brand/camera'),
    ('만들고 공유합니다', 'brand/tomato'),
    ('점수를 쌓습니다', 'mimi/10_thumbsup'),
    ('최적의 방법을 탐색', 'mimi/05_magnifier'),
    ('못 잡습니다', 'mimi/06_shrug'),
    ('Claude 수준에', 'mimi/09_wow'),
    ('0회로 돌아갑니다', 'brand/tomato'),
    ('지금 올려 볼게요', 'mimi/11_cooking'),
    ('이 로봇이', 'brand/radish'),
]
placed = []
def add_buddy(m):
    h2 = m.group(0)
    text = re.sub(r'<[^>]+>', '', h2)
    for key, img in BUDDIES:
        if key in text and key not in placed:
            placed.append(key)
            return h2[:-5] + f'<span class="buddy-wrap"><img class="buddy" src="assets/{img}.png" alt=""></span></h2>'
    return h2
# 제목 옆 캐릭터는 빼기로 했다(2026-11-17 사용자 결정). 다시 넣으려면 아래 줄의 # 를 지운다.
# s = re.sub(r'<h2 class="[^"]*\b(t2|t1)\b[^"]*"[^>]*>.*?</h2>', add_buddy, s, flags=re.S)
missing = []
(HERE / 'index_brand.html').write_text(s, encoding='utf-8')
print('ok, 구간 표지 바꿈', count, '짝꿍', len(placed), '못 찾음', missing)
