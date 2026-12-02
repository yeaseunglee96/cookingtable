"""Fill decision_tree.html from measured metrics (devices/metrics.json, devices/responsive_metrics.json, shots/metrics.json).
Every number on the page comes from those files; edit the option text here, then run this script."""
import json, re
from pathlib import Path

HERE = Path(__file__).parent
app = json.loads((HERE / "devices/metrics.json").read_text(encoding="utf-8"))
mock = json.loads((HERE / "devices/responsive_metrics.json").read_text(encoding="utf-8"))
shots = json.loads((HERE / "shots/metrics.json").read_text(encoding="utf-8"))

sc = json.loads((HERE / "devices/screens_metrics.json").read_text(encoding="utf-8"))
tbx = json.loads((HERE / "devices/textbook_v2_check.json").read_text(encoding="utf-8"))
w320 = json.loads((HERE / "devices/w320_and_color.json").read_text(encoding="utf-8"))
mock_rank = json.loads((HERE / "devices/rank_metrics.json").read_text(encoding="utf-8"))
def a(dev, scr): return app[dev][scr]
PHONES = ["galaxy_s26", "galaxy_s26u_fhd", "galaxy_s26u_qhd", "iphone_16e", "iphone_17", "iphone_17_promax", "fold8_cover"]
clip13 = {dev: sum(a(dev, s + "_x13")["clipped"] for s in ("home", "explore", "me")) for dev in app}
max_clip13 = max(clip13[d] for d in PHONES)
small_now = shots["after"]["home"]["smallCharsPct"]; small_mock = shots["mock"]["home"]["smallCharsPct"]
inner_col = a("fold8_inner", "home")["colPct"]; land_col = a("fold8_inner_land", "home")["colPct"]
m = lambda tag, k: mock[tag][k]

def img(src, cap): return f'<figure><img src="{src}" alt=""><div>{cap}</div></figure>'

NODES = [
 dict(id="D1", title="홈 첫 화면에 무엇을 얼마나 담나", when="모든 기기 공통 · 가장 먼저",
  opts=[
   dict(h="A. v3 그대로", want="<b>지금 앱을 바로 쓰고</b> 개발 시간을 아끼고 싶다면", cost=f"작은 글자 {small_now}% 유지. 50~60대에게는 글자가 작다.", img="shots/after_home_r.jpg", next="→ D4로"),
   dict(h="B. 5060안 (권장)", rec=True, want="<b>포인트와 찍기 버튼만 크게</b> 보여 주고 싶다면", cost=f"작은 글자 {small_now}% → {small_mock}%. 랭킹·미션 펼침은 홈에서 빠진다.", img="shots/mock_home_r.jpg", next="→ D2, D3"),
   dict(h="C. 중간 (랭킹 한 줄 유지)", want="<b>경쟁(순위)도 동기</b>라고 본다면", cost=f"5060안에 순위 한 줄 추가: 글자 {shots['mock']['home']['chars']}→{mock_rank['chars']}자, 작은 글자 {mock_rank['smallCharsPct']}%.", img="devices/r_rankhome.jpg", next="→ D3"),
  ], ev="숫자: 390×844, 같은 기록 3개, shots/metrics.json · devices/rank 측정. C는 11/11 실사용에서 순위를 보는지 확인 후 결정 권장."),
 dict(id="D2", title="랭킹을 어디에 둘까", when="D1에서 B를 고른 경우",
  opts=[
   dict(h="A. 기록장 레벨 카드 아래 (권장)", rec=True, want="<b>홈은 찍기만</b>, 순위는 궁금할 때 보게 하려면", cost="홈에서 누를 곳 1개 감소. 순위를 보는 사람이 줄 수 있다.", next="→ D3"),
   dict(h="B. 홈 맨 아래 한 줄", want="<b>매일 순위를 보여 줘서</b> 다시 찍게 하려면", cost="= D1-C와 같은 화면.", next="→ D3"),
   dict(h="C. 없앤다", want="<b>경쟁보다 포인트 적립</b>만으로 충분하다면", cost="랭킹 화면(ranking.tsx)·주간 순위 계산이 쓸모없어진다. 팀 합의 필요.", next="→ D3"),
  ], ev="근거가 아직 없는 선택. 리워드 판정 기준(-410)이 정해지지 않아 순위가 돈과 연결되는지도 미정."),
 dict(id="D3", title="아래 탭은 몇 개", when="D1에서 B·C를 고른 경우",
  opts=[
   dict(h="A. 4탭 + 찍기 (지금)", want="<b>설정을 한 번에</b> 열 수 있어야 한다면", cost="탭 하나가 67px 폭, 글자 12px(지금 앱 실측).", next="→ D4"),
   dict(h="B. 3탭 + 찍기 (권장)", rec=True, want="<b>탭 글자를 15px로</b> 키우고 고를 곳을 줄이려면", cost="설정은 기록장 오른쪽 위 톱니로 옮긴다.", next="→ D4"),
  ], ev="지금 탭 크기: 11/6 앱 측정(홈·둘러보기·기록장·설정 각 67×50px, 글자 12px)."),
 dict(id="D4", title="휴대폰 '글자 크게' 설정을 쓰는 사람", when="모든 기기 · 50~60대는 휴대폰 글자를 키워 쓰는 경우가 많다(가설, 11/11 확인)",
  opts=[
   dict(h="A. 그대로 따른다 (지금)", want="<b>추가 작업 없이</b> 휴대폰 설정을 존중하려면", cost=f"지금 앱을 1.3배로 키우면 휴대폰 크기에서 화면 3개 합계 최대 <span class='num'>{max_clip13}곳</span> 글자가 잘린다(예: 아래 탭 '둘러...').", img="devices/galaxy_s26_home_x13.jpg", next="→ D5"),
   dict(h="B. 따르되 1.3배까지 + 줄바꿈 허용 (권장)", rec=True, want="<b>크게 보는 사람도 잘림 없이</b> 보이게 하려면", cost=f"5060안은 1.3배에서 9개 기기 모두 잘림 {sum(m(t,'clipped') for t in mock if t.endswith('_x13'))}곳. 앱 코드에 상한(maxFontSizeMultiplier)과 줄바꿈 정리가 필요.", img="devices/r_galaxy_s26_x13.jpg", next="→ D5"),
   dict(h="C. 앱 안에 '큰 글씨' 버튼", want="<b>휴대폰 설정을 모르는 사람</b>도 앱에서 키우게 하려면", cost="화면마다 두 크기를 맞춰야 해서 개발·검사가 두 배.", next="→ D5"),
  ], ev="1.3배는 휴대폰 설정 '글자 크게'를 흉내 낸 값(모든 글자 크기·줄 간격에 곱함). 실제 기기 측정은 아님."),
 dict(id="D5", title="폴드8 안쪽 화면(펼쳤을 때)", when="화면 폭 600 이상 — 폴드8 안쪽(세로 약 704, 가로 약 933)",
  opts=[
   dict(h="A. 가운데 한 열 (지금 방식)", want="<b>휴대폰과 똑같이</b> 보여 주고 싶다면", cost=f"지금 앱은 폭의 {inner_col}%(세로)·{land_col}%(가로)만 쓴다. 양옆이 빈다.", img="devices/r_fold8_inner_wide-one.jpg", next="끝"),
   dict(h="B. 두 칸: 왼쪽 할 일 · 오른쪽 기록 (권장)", rec=True, want="<b>펼친 화면을 활용</b>해 기록을 더 보여 주려면", cost=f"폭 사용 {m('r_fold8_inner_wide-two','colPct')}%(세로)·{m('r_fold8_inner_land_wide-two','colPct')}%(가로), 최근 기록 3개가 한 화면에. 화면 2벌 레이아웃 작업.", img="devices/r_fold8_inner_wide-two.jpg", next="→ D6"),
  ], ev="폴드8 크기: 삼성 발표 커버 1,248×1,972(10:16)·안쪽 1,848×2,448(4:3). 폭(dp)은 밀도 2.625로 나눈 계산값이라 실제 기기에서 확인 필요. 교과서 v2(3차): A를 고르면 넓다고 좌우로 퍼뜨리지 말고 가운데 칸+여백으로, 넓은 칸의 글은 가로 3단보다 세로로 [yeNtOumFgxY] — 5060안의 한 칸 안은 가운데 600px로 그렸다."),
 dict(id="D6", title="폴드8 펼치고 가로로 들었을 때 탭 위치", when="D5에서 B · 폭 840 이상",
  opts=[
   dict(h="A. 아래 탭 그대로", want="<b>모든 기기에서 같은 위치</b>로 익히게 하려면", cost="가로 화면 높이(약 704)에서 탭이 84px를 차지.", img="devices/r_fold8_inner_land_wide-two.jpg", next="끝"),
   dict(h="B. 왼쪽 세로 탭 (권장)", rec=True, want="<b>가로 화면 높이를 내용에</b> 쓰려면", cost=f"폭 사용 {m('r_fold8_inner_land_wide-two_nav-rail','colPct')}%, 찍기 버튼이 왼쪽 엄지 자리로. 기기별로 탭 위치가 달라진다.", img="devices/r_fold8_inner_land_wide-two_nav-rail.jpg", next="끝"),
  ], ev="안드로이드 권장 화면 크기 구분(폭 600 미만·600~839·840 이상)에 맞춘 갈림."),
]

NODES += [
 dict(id="D7", title="둘러보기 영상 목록 모양", when="화면별 결정 · D1과 따로",
  opts=[
   dict(h="A. 2열 그대로, 글자만 키움", want="<b>한 화면에 영상을 많이</b> 보여 주려면", cost=f"갤럭시 S26(360)에서 글자 {sc['explore_5060_grid_galaxy_s26']['chars']}자, 13px 미만 0, 작은 버튼 {sc['explore_5060_grid_galaxy_s26']['smallTaps']}. 폴드8 안쪽은 3열.", img="devices/explore_5060_grid_galaxy_s26.jpg", next="끝"),
   dict(h="B. 1열 큰 줄 (권장)", rec=True, want="<b>요리 이름과 길이를 한눈에</b> 읽게 하려면", cost=f"16px 미만 글자 {sc['explore_5060_list_galaxy_s26']['smallCharsPct']}%(2열은 {sc['explore_5060_grid_galaxy_s26']['smallCharsPct']}%), 사진은 작아진다. 폴드8 안쪽은 2열 줄.", img="devices/explore_5060_list_galaxy_s26.jpg", next="끝"),
  ], ev=f"지금 둘러보기: 13px 미만 글자 덩어리 {tbx['app_explore']['u13']}곳, 작은 버튼 5곳(분류 칩 높이). 두 안 모두 분류 칩 48px·13px 미만 0. 사진 대신 이모지 자리표시."),
 dict(id="D8", title="기록장 첫 화면에 달력 vs 목록", when="화면별 결정 · D1과 따로",
  opts=[
   dict(h="A. 달력 먼저 (지금 구조)", want="<b>한 달에 며칠 했는지</b>를 먼저 보여 주려면", cost=f"폭 360에서는 날짜 칸이 44px보다 좁아져 {sc['me_5060_cal_galaxy_s26']['smallTaps']}칸 모두 누름 기준 미달(7칸을 한 줄에 넣는 한계).", img="devices/me_5060_cal_galaxy_s26.jpg", next="끝"),
   dict(h="B. 포인트 → 최근 기록 목록, 달력은 접기 (권장)", rec=True, want="<b>포인트와 최근 요리</b>를 먼저 확인하려면", cost=f"작은 버튼 {sc['me_5060_list_galaxy_s26']['smallTaps']}곳, 글자 {sc['me_5060_list_galaxy_s26']['chars']}자. 폴드8 안쪽에서는 목록·달력이 나란히 보인다.", img="devices/me_5060_list_galaxy_s26.jpg", next="끝"),
  ], ev=f"지금 기록장: 13px 미만 {tbx['app_me']['u13']}곳(날짜 12px), 작은 버튼 8곳. 포인트를 맨 위에 크게 둔 것은 교과서 v2 13.8(금액이 1순위)."),
]

NODES += [
 dict(id="D9", title="포인트 화면: 합계 하나 vs 단계별", when="리워드(484)를 켤 때 · 1P = 1원 · 5,000P부터 받기",
  opts=[
   dict(h="A. 합계 한 줄", want="<b>숫자 하나만</b> 크게 보여 주려면", cost=f"5,700P가 보이는데 '아직 받을 수 없어요' — 심사 중·확정 대기가 섞여 있어 왜 못 받는지 안 보인다(문의가 생길 지점). 글자 {sc['points_5060_one_galaxy_s26']['chars']}자.", img="devices/points_5060_one_galaxy_s26.jpg", next="→ D10"),
   dict(h="B. 심사 중 → 확정 대기(날짜) → 받을 수 있음 (권장)", rec=True, want="<b>돈이 언제 들어오는지</b> 믿고 기다리게 하려면", cost=f"서버 상태(심사·대기·가능)와 같은 3칸 + 5,000P까지 남은 양. 글자 {sc['points_5060_steps_galaxy_s26']['chars']}자로 늘지만 1.3배에서도 잘림 0·화면 밖 0.", img="devices/points_5060_steps_galaxy_s26.jpg", next="→ D10"),
  ], ev="금액(3,200P 등)은 폭 320·360에서 글자 1.6배까지 키워도 한 줄(교과서 v2 13.8: 금액이 두 줄로 잘리는지 먼저 [ErzPEKW083Q]). 상태·최소 금액·1P=1원은 origin/feat/S15P31E109-484-reward-points의 RewardApi(/rewards/me)와 application.properties(min-payout 5000). 금액은 예시값. 내역은 교과서 v2 13.8대로 월 제목·날짜+시간·+/− 기호."),
 dict(id="D10", title="두 가지 'P'를 어떻게 부를까", when="지금 앱의 1,250P는 휴대폰 안 배지·미션 점수, 서버 리워드는 현금 포인트",
  opts=[
   dict(h="A. 현금 포인트만 남긴다", want="<b>숫자가 하나여야</b> 헷갈리지 않는다면", cost="배지·미션 점수(rewards.ts)를 없애거나 현금 포인트로 바꿔야 한다. 현금으로 바꾸면 예산·법/세무 확인(484 LEGAL_TAX) 필요.", next="끝"),
   dict(h="B. 둘 다 두고 이름을 나눈다 (권장)", rec=True, want="<b>재미(배지)와 돈(포인트)</b>을 둘 다 살리려면", cost="예: 배지·미션은 '요리 점수'(P 없이), 현금은 '포인트 ○○원'. 홈·기록장 문구를 바꾼다.", next="끝"),
   dict(h="C. 지금처럼 둘 다 'P'", want="<b>바꾸는 일 없이</b> 가려면", cost="홈의 1,250P를 받을 수 있다고 오해할 수 있다. 50~60대 대상 앱에서 돈과 관련된 오해는 신뢰 문제.", next="끝"),
  ], ev="앱 점수: apps/cooking_app/src/lib/rewards.ts · store.ts(휴대폰 저장). 앱 코드에 /rewards 호출 없음(486 브랜치 grep). DB 보고서 세션에도 같은 사실을 전달."),
]

cr = w320["contrast_on_bg"]
NODES += [
 dict(id="D11", title="본문 글자색을 한 단계 진하게?", when="모든 화면 · 교과서 v2 15장 새 줄: 읽는 본문은 #505050 이상 [L_E7QweLfvo]",
  opts=[
   dict(h="A. 지금 색 유지 (#6b564a)", want="<b>진미리 님 v3 색을 그대로</b> 두려면", cost=f"크림 바탕 대비 {cr['app ink2 (본문 s.body)']}:1. 4.5:1은 넘지만 교과서 v2 본문 기준(#505050 = {cr['기준 #505050']}:1)보다 옅다.", next="끝"),
   dict(h="B. 같은 코코아 계열로 진하게 (#5e4a3f) (권장)", rec=True, want="<b>색 느낌은 유지</b>하면서 50~60대가 읽기 쉽게 하려면", cost=f"대비 {cr['mock ink2']}:1(기준 {cr['기준 #505050']}:1 이상). theme.ts의 ink2 한 값만 바꾼다. 작은 보조 글자(ink3 #776458, {cr['app ink3 (작은 글자)']}:1)는 하한 #767676({cr['기준 #767676']}:1)보다 진해서 그대로 둔다.", next="끝"),
  ], ev="대비는 WCAG 상대 휘도 공식으로 계산(devices/w320_and_color.json). 5060안 화면은 모두 B 색으로 그렸다."),
]

PICKER = """<div id="pickbar"><b>내 선택</b> <span id="picks">아직 없음</span> <button id="copy">선택 복사</button> <button id="reset">지우기</button></div>
<style>
#pickbar{position:sticky;bottom:0;background:#2b1d14;color:#fff;border-radius:14px;padding:10px 14px;margin-top:20px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:15px;z-index:5}
#pickbar button{height:40px;border-radius:10px;border:0;padding:0 14px;font:inherit;font-weight:700;cursor:pointer}
#copy{background:#c9440d;color:#fff}#reset{background:#5e4a3f;color:#fff}
.opt{cursor:pointer}.opt.chosen{outline:3px solid #c9440d;outline-offset:2px}
.opt.chosen h3::after{content:" ✓ 선택";color:#c9440d}
</style>
<script>
(function(){const KEY='cookingtable-tree-picks-v1';let picks={};
try{picks=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
const save=()=>{try{localStorage.setItem(KEY,JSON.stringify(picks))}catch(e){}};
const paint=()=>{document.querySelectorAll('.node[id^=D]').forEach(n=>n.querySelectorAll('.opt').forEach(o=>o.classList.toggle('chosen',picks[n.id]===o.querySelector('h3').textContent.split('.')[0])));
 const ids=Object.keys(picks).sort((a,b)=>+a.slice(1)-+b.slice(1));document.getElementById('picks').textContent=ids.length?ids.map(i=>i+'-'+picks[i]).join(' · '):'아직 없음';};
document.querySelectorAll('.node[id^=D]').forEach(n=>n.querySelectorAll('.opt').forEach(o=>o.addEventListener('click',()=>{const k=o.querySelector('h3').textContent.split('.')[0];picks[n.id]=picks[n.id]===k?undefined:k;if(!picks[n.id])delete picks[n.id];save();paint();})));
document.getElementById('copy').onclick=()=>{const t='화면 결정: '+document.getElementById('picks').textContent;navigator.clipboard&&navigator.clipboard.writeText(t).then(()=>{document.getElementById('copy').textContent='복사됨'},()=>{prompt('복사해서 보내 주세요',t)})||prompt('복사해서 보내 주세요',t)};
document.getElementById('reset').onclick=()=>{picks={};save();paint();};paint();})();
</script>"""

def node_html(n):
    o = []
    for opt in n["opts"]:
        im = f'<img src="{opt["img"]}" alt="">' if opt.get("img") else ""
        o.append(f'<div class="opt{" rec" if opt.get("rec") else ""}"><h3>{opt["h"]}</h3><div class="want">이런 걸 원하면: {opt["want"]}</div>{im}<p class="cost">{opt["cost"]}</p><div class="next">{opt["next"]}</div></div>')
    return f'<section class="node" id="{n["id"]}"><div class="q"><span class="id">{n["id"]}</span><h2>{n["title"]}</h2><span class="when">{n["when"]}</span></div><div class="opts">{"".join(o)}</div><p class="ev">근거: {n["ev"]}</p></section>'

def tree_svg():
    # D1 -A-> D4 ; D1 -B-> D2 -> D3 ; D1 -C-> D3 ; D3 -> D4 -> D5 -B-> D6
    pos = {"D1": (20, 150), "D2": (260, 20), "D3": (500, 290), "D4": (740, 150), "D5": (980, 150), "D6": (1220, 150), "D7": (500, 470), "D8": (740, 470), "D9": (980, 470), "D10": (1220, 470), "D11": (260, 470)}
    W, H = 210, 116
    title = {n["id"]: n["title"] for n in NODES}
    rec = {n["id"]: next(o["h"] for o in n["opts"] if o.get("rec")).split(". ", 1)[-1].replace(" (권장)", "") for n in NODES}
    edges = [("D9", "D10", ""), ("D1", "D2", "B"), ("D2", "D3", ""), ("D1", "D3", "C"), ("D1", "D4", "A"), ("D3", "D4", ""), ("D4", "D5", ""), ("D5", "D6", "B")]
    wrap = lambda t, n, k: [t[i:i + n] for i in range(0, len(t), n)][:k]
    s = ['<svg viewBox="0 0 1450 600" role="img" aria-label="결정 트리">',
         '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#6d4bb0"/></marker></defs>']
    for a_, b_, lab in edges:
        (x1, y1), (x2, y2) = pos[a_], pos[b_]
        sx, sy, ex, ey = x1 + W, y1 + H / 2, x2, y2 + H / 2
        dash = ' stroke-dasharray="6 4"' if lab else ""
        s.append(f'<path d="M{sx},{sy} C{sx+40},{sy} {ex-40},{ey} {ex},{ey}" fill="none" stroke="#6d4bb0" stroke-width="1.8"{dash} marker-end="url(#ar)"/>')
        if lab:
            lx, ly = sx + (ex - sx) * 0.35, sy + (ey - sy) * 0.35
            s.append(f'<rect x="{lx-12}" y="{ly-11}" width="24" height="20" rx="6" fill="#6d4bb0"/><text x="{lx}" y="{ly+4}" font-size="12.5" fill="#fff" text-anchor="middle" font-weight="800">{lab}</text>')
    for k, (x, y) in pos.items():
        s.append(f'<a href="#{k}"><rect x="{x}" y="{y}" width="{W}" height="{H}" rx="14" fill="#fff" stroke="#6d4bb0" stroke-width="1.8"/>')
        s.append(f'<text x="{x+14}" y="{y+22}" font-size="13" font-weight="800" fill="#6d4bb0">{k}</text>')
        for i, ln in enumerate(wrap(title[k], 13, 2)): s.append(f'<text x="{x+14}" y="{y+43+i*18}" font-size="14.5" font-weight="700" fill="#2b1d14">{ln}</text>')
        for i, ln in enumerate(wrap("권장: " + rec[k], 17, 2)): s.append(f'<text x="{x+14}" y="{y+H-26+i*15}" font-size="12" fill="#6b564a">{ln}</text>')
        s.append('</a>')
    s.append('<text x="260" y="458" font-size="13" font-weight="700" fill="#1f7a52">화면별로 따로 정하는 것 (D1과 별개)</text>')
    s.append("</svg>")
    return "".join(s)

devices_table = "<table><tr><th>기기</th><th>폭×높이(dp)</th><th>출처</th><th>지금 앱 폭 사용</th><th>1.3배 글자 잘림(3화면)</th><th>5060안 1.3배 잘림</th></tr>"
for name in app:
    tag = "r_" + name + ("_wide-two" if name in ("fold8_inner", "fold8_inner_land") else "") + "_x13"
    devices_table += f"<tr><td>{name}</td><td class='n'>{app[name]['viewport'][0]}×{app[name]['viewport'][1]}</td><td>{app[name]['note']}</td><td class='n'>{a(name,'home')['colPct']}%</td><td class='n'>{clip13[name]}</td><td class='n'>{mock[tag]['clipped']}</td></tr>"
devices_table += "</table>"
dev_sec = ('<section class="node" id="devices"><div class="q"><span class="id" style="background:#1f7a52">기기</span><h2>갤럭시 S · 아이폰 · 폴드8에서 5060안</h2>'
           '<span class="when">아이폰과 갤럭시 S는 폭 360~440으로 같은 한 열 화면을 쓴다. 다른 점은 아래 여백(아이폰 홈 막대·갤럭시 내비게이션 바)뿐. 폴드8 커버는 폭보다 <b>높이(약 751)</b>가 문제라 위 여백을 줄였다.</span></div>'
           '<div class="devs">' + "".join(img(f"devices/r_{n}.jpg", n) for n in ["galaxy_s26", "galaxy_s26u_qhd", "iphone_17", "iphone_17_promax", "fold8_cover"]) + '</div>' + devices_table +
           '<p class="ev">폭 320(교과서 v2 「320에 먼저 넣어 보기」 [SPKVWJ-nhN4]) 확인: 5060안 홈·둘러보기·기록장·포인트 모두 1.3배에서도 잘림 0, 화면 밖으로 나가는 요소 0(둘러보기 분류 칩 줄은 일부러 옆으로 넘김). 기록장 달력만 칸이 44px보다 좁다(D8). 측정: capture_devices.py(지금 앱 11/6 빌드)·capture_responsive.py(5060안 mock/home_5060_r.html)·devices/w320_and_color.json. 휴대폰 크기 중 dp가 계산값인 기기는 출처 칸에 (computed)로 표시.</p></section>')


tb = json.loads((HERE / "devices/textbook_v2_check.json").read_text(encoding="utf-8"))
tb_rows = "".join(f"<tr><td>{lab}</td><td class='n'>{tb[k]['all']}</td><td class='n'>{tb[k]['u13']}</td><td class='n'>{tb[k]['u14']}</td><td class='n'>{tb[k]['u16']}</td></tr>"
                  for k, lab in [("app_home", "지금 홈"), ("app_explore", "지금 둘러보기"), ("app_me", "지금 기록장"), ("mock_home", "5060안 홈")])
tb_sec = ('<section class="node" id="textbook"><div class="q"><span class="id" style="background:#c9440d">기준</span><h2>디자인 교과서 v2와 맞춰 보기</h2>'
          '<span class="when">다른 세션이 11/7 「디자이너 마디」 영상을 더 보고 고친 교과서(로컬 브랜치 docs/design-textbook-v2, 커밋 bf2a59cf11, 아직 push 전) 기준</span></div>'
          '<div class="opts"><div class="opt"><h3>영상 근거 (18장 40~60대 앱)</h3><p class="cost">본문 14가 정석, <b>13 미만 금지</b> [eMdUriOydo0] · 원형 버튼 40 [A7krPWdx6us] · 아래 탭 아이콘 28 [eMdUriOydo0] · 펼치는 줄은 줄 전체가 버튼 [Ycyt997c6ow] · 날짜는 "10월 16일"</p></div>'
          '<div class="opt"><h3>팀 결정 (영상 근거 아님)</h3><p class="cost">본문 16 · 보조 14 · 배지 12 · 누르는 곳 44~48. 폭 600을 넘으면(폴드 펼침) 화면마다 "두 칸 vs 한 칸 확장"을 정한다(14장, [ETYQ9zaYFNw] [_7wO8CZEwBw]) → 이 페이지 D5.</p></div>'
          '<div class="opt"><h3>포인트 화면 (13.8)</h3><p class="cost">금액이 1순위로 크게 · 늘고 준 것은 +/− 기호(빨강은 오류에만) · 내역에 날짜+시간 · 합계를 누르면 계산 내역. 5060안의 "모은 포인트 1,250P"를 맨 위에 둔 근거.</p></div></div>'
          '<table><tr><th>화면 (390×844)</th><th>글자 덩어리</th><th>13px 미만 (금지)</th><th>14px 미만</th><th>16px 미만</th></tr>' + tb_rows + '</table>'
          '<p class="ev">측정: devices/textbook_v2_check.json. 지금 앱의 11~12px 글자(달력 날짜·탭 이름·부제)가 교과서 v2의 "13 미만 금지"에 걸린다.</p></section>')

page = (HERE / "decision_tree.html").read_text(encoding="utf-8")
page = re.sub(r'<div class="tree" id="tree">.*?</div>\n', lambda mt: '<div class="tree" id="tree">' + tree_svg() + '</div>\n', page, count=1, flags=re.S)
page = re.sub(r'(<p class="legend">.*?</p>\n).*?(\n</main>)', lambda mt: mt.group(1) + '<div class="wrap"><div class="left">' + tb_sec + dev_sec + "".join(node_html(n) for n in NODES) + PICKER + '</div>' + (HERE / "preview_panel.html").read_text(encoding="utf-8") + '</div>' + mt.group(2), page, count=1, flags=re.S)
(HERE / "decision_tree.html").write_text(page, encoding="utf-8")
print("written", len(page))
