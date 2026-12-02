"""S1 검출 방식 벤치마크 보고서(HTML) 생성. 수치는 bench_summary.json, posthoc_lab_pelt.json에서 읽는다."""
import json, re
from pathlib import Path

HERE = Path(__file__).parent
B = json.load(open(HERE / 'bench_summary.json', encoding='utf-8'))
P = json.load(open(HERE / 'posthoc_lab_pelt.json', encoding='utf-8'))
FF = json.load(open(HERE / 'check_fullframe_lab.json', encoding='utf-8'))
SV = json.load(open(HERE / 'steak_vs_team.json', encoding='utf-8'))
KB = json.load(open(HERE / 'kakao_bench.json', encoding='utf-8'))
TB = B['test_by_budget']; ST = B['steak']; NREF = B['steak_n_ref']; WINS = B['wins_vs_M1_10videos']; DIAG = B['stir_diag_test']
style = re.search(r'<style>(.*?)</style>', open(HERE / 'deck_template.html', encoding='utf-8').read(), re.S).group(1)

NAME = {
    'M0 균등 간격': '균등 간격', 'M1 흑백 차분 상위K': '방법론 1 · 흑백 차분 상위 K', 'M2 임베딩 군집': '방법론 2 · 임베딩 군집',
    'M3 1+2 반반': '방법론 3 · 1+2 반반 결합', 'P1 lab (단일)': 'Lab 색 앞뒤 비교', 'P1 hsv (단일)': 'HSV 앞뒤 비교',
    'P1 clip (단일)': 'CLIP 앞뒤 비교', 'P1 entropy (단일)': '밝기 엔트로피 앞뒤 비교', 'P1 hf (단일)': '고주파 변화 앞뒤 비교',
    'P1 lbp (단일)': 'LBP 질감 앞뒤 비교', 'P1 edge (단일)': '에지 밀도 앞뒤 비교', '제안1 저비용 결합': 'Lab+LBP+에지+HSV 순위 결합',
    '제안1 저비용+CLIP': '저비용 결합+CLIP', '제안1 좁은 창': 'CLIP 앞뒤 3초 · NMS ±1초', '제안2 진입×지속': '팀원 제안 2 · 진입×지속 변화',
    'E 제안1+제안2 결합 w5': '제안 1+2 결합', 'PELT RBF (CLIP)': 'PELT · CLIP', 'PELT RBF (저비용 특징)': 'PELT · 저비용 결합 특징',
}
KIND = {'M0 균등 간격': 'base', 'M1 흑백 차분 상위K': 'team', 'M2 임베딩 군집': 'team', 'M3 1+2 반반': 'team',
        'P1 lab (단일)': 'prop', 'PELT RBF (CLIP)': 'lit', 'P1 clip (단일)': 'lit', 'P1 hsv (단일)': 'lit'}
COL = {'base': 'var(--muted)', 'team': 'var(--coral)', 'lit': 'var(--mint)', 'prop': 'var(--blue)'}


def f3(x): return '–' if x is None else f'{x:.3f}'


def line_chart(series, xlab, ylab, ymax, xticks, xfmt=str, w=760, h=360):
    L, R, T, Bm = 64, 200, 16, 50; pw, ph = w - L - R, h - T - Bm
    xs = [x for _, xv, _ in series for x in xv]; x0, x1 = min(xs), max(xs)
    X = lambda x: L + (x - x0) / (x1 - x0) * pw; Y = lambda y: T + ph - y / ymax * ph
    o = [f'<svg viewBox="0 0 {w} {h}" role="img" class="chart">']
    v = 0.0
    while v <= ymax + 1e-9:
        o.append(f'<line x1="{L}" x2="{L+pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/><text x="{L-10}" y="{Y(v)+5:.1f}" class="tick" text-anchor="end">{v:.1f}</text>'); v += 0.1
    for x in xticks: o.append(f'<text x="{X(x):.1f}" y="{T+ph+22}" class="tick" text-anchor="middle">{xfmt(x)}</text>')
    o.append(f'<text x="{L+pw/2}" y="{h-6}" class="axis" text-anchor="middle">{xlab}</text>')
    o.append(f'<text x="16" y="{T+ph/2}" class="axis" text-anchor="middle" transform="rotate(-90 16 {T+ph/2})">{ylab}</text>')
    labs = []
    for key, xv, yv in series:
        k = KIND[key]; c = COL[k]; wd = 3.2 if k == 'prop' else 1.8; dash = ' stroke-dasharray="5 4"' if k == 'base' else ''
        o.append(f'<polyline points="{" ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in zip(xv, yv))}" fill="none" stroke="{c}" stroke-width="{wd}"{dash}/>')
        o += [f'<circle cx="{X(a):.1f}" cy="{Y(b):.1f}" r="3" fill="{c}"/>' for a, b in zip(xv, yv)]
        labs.append([Y(yv[-1]), key, c])
    labs.sort()
    for i in range(1, len(labs)):
        if labs[i][0] - labs[i - 1][0] < 15: labs[i][0] = labs[i - 1][0] + 15
    o += [f'<text x="{L+pw+10}" y="{y+4:.1f}" class="lab" fill="{c}">{NAME[k]}</text>' for y, k, c in labs]
    return '\n'.join(o + ['</svg>'])


CURVE = ['M0 균등 간격', 'M1 흑백 차분 상위K', 'M2 임베딩 군집', 'M3 1+2 반반', 'P1 hsv (단일)', 'PELT RBF (CLIP)', 'P1 lab (단일)']
BUD = ['1', '2', '3', '4', '6']
ch_recall = line_chart([(m, [int(b) for b in BUD], [TB[m][b]['R2'] for b in BUD]) for m in CURVE],
                       '분당 후보 수', '재현율 (±2초)', 0.6, [1, 2, 3, 4, 6])
ch_cost = line_chart([(m, [TB[m][b]['frames'] / 1000 for b in BUD], [TB[m][b]['cap'] for b in BUD]) for m in CURVE],
                     'S2 판독 프레임 수 (천 장, 시험 5편)', '경계 포착률 (관측 폭 ≤1초)', 0.6, [5, 10, 15, 20], xfmt=lambda x: f'{x}k')

# 표 1: 시험 5편, 분당 3개
T1 = ['M0 균등 간격', 'M1 흑백 차분 상위K', 'M2 임베딩 군집', 'M3 1+2 반반', 'P1 lab (단일)', 'PELT RBF (CLIP)', 'P1 clip (단일)',
      'P1 hsv (단일)', '제안1 좁은 창', '제안2 진입×지속', 'P1 entropy (단일)', 'E 제안1+제안2 결합 w5', 'P1 hf (단일)',
      'PELT RBF (저비용 특징)', '제안1 저비용+CLIP', '제안1 저비용 결합', 'P1 lbp (단일)', 'P1 edge (단일)']
cls = lambda m: 'prop' if m == 'P1 lab (단일)' else 'team' if m.startswith('M') and m != 'M0 균등 간격' else ''
t1 = '\n'.join(
    f'<tr class="{cls(m)}"><th scope="row">{NAME[m]}</th><td>{TB[m]["3"]["R2"]:.3f}</td><td>{TB[m]["3"]["R5"]:.3f}</td>'
    f'<td>{TB[m]["3"]["P2"]:.3f}</td><td>{TB[m]["3"]["mae5"]:.2f}초</td><td>{TB[m]["3"]["add"]:.3f}</td><td>{TB[m]["3"]["tra"]:.3f}</td>'
    f'<td>{TB[m]["3"]["app"]:.3f}</td><td>{WINS.get(m, "–") if m != "M1 흑백 차분 상위K" else "–"}{"/10" if m != "M1 흑백 차분 상위K" else ""}</td></tr>'
    for m in T1)

# 표 2: 스테이크 정밀 기준
T2 = [('M0 균등 간격', ''), ('M1 흑백 차분 상위K', 'team'), ('M2 임베딩 군집', 'team'), ('M3 1+2 반반', 'team'),
      ('P1 lab (단일)', ''), ('P1 hsv (단일)', ''), ('제안2 진입×지속', ''), ('PELT RBF (CLIP)', 'prop'), ('제안1 좁은 창', '')]
n = str(NREF)
t2 = '\n'.join(
    f'<tr class="{c}"><th scope="row">{NAME[m]}</th><td>{ST[m]["15"]["F1"]:.2f}</td><td>{ST[m][n]["F1"]:.2f}</td>'
    f'<td>{ST[m][n]["R1"]:.2f}</td><td>{ST[m][n]["P1"]:.2f}</td><td>{f3(ST[m][n]["add"])[:4]}</td><td>{f3(ST[m][n]["lid"])[:4]}</td></tr>'
    for m, c in T2)
pl = P['steak']['PELT RBF (Lab)']; plf = P['fried']['PELT RBF (Lab)']
t2 += (f'\n<tr class="prop"><th scope="row">PELT · Lab (사후 추가)</th><td>{pl["15"]["F1"]:.2f}</td><td>{pl[n]["F1"]:.2f}</td>'
       f'<td>{pl[n]["R"]:.2f}</td><td>{pl[n]["P"]:.2f}</td><td>–</td><td>–</td></tr>')

# 표 3: 두 기준 동시 비교(권장안 근거)
rob = [('P1 lab w5 (기본)', 'Lab 앞뒤 5초'), ('PELT RBF (Lab)', 'PELT · Lab'), ('PELT RBF (CLIP)', 'PELT · CLIP'),
       ('P1 lab w2 nms1', 'Lab 앞뒤 2초 · NMS ±1초')]
t3 = '\n'.join(
    f'<tr class="{"prop" if k == "PELT RBF (Lab)" else ""}"><th scope="row">{nm}</th><td>{P["fried"][k]["dev"]["R2"]:.3f}</td>'
    f'<td>{P["fried"][k]["test"]["R2"]:.3f}</td><td>{P["steak"][k][n]["F1"]:.2f}</td></tr>' for k, nm in rob)
t3 += (f'\n<tr class="team"><th scope="row">방법론 1 · 흑백 차분 상위 K</th><td>–</td><td>{TB["M1 흑백 차분 상위K"]["3"]["R2"]:.3f}</td>'
       f'<td>{ST["M1 흑백 차분 상위K"][n]["F1"]:.2f}</td></tr>')

t5 = '\n'.join(f'<tr class="{"prop" if "PELT · Lab · 전체" in k else "team" if "방법론" in k else ""}"><th scope="row">{k}</th>'
               f'<td>{v["dev"]["R2"]:.3f}</td><td>{v["test"]["R2"]:.3f}</td><td>{v["test"]["P2"]:.3f}</td><td>{v["steak_F1"]:.2f}</td></tr>' for k, v in FF.items())

TEAM = {'10': (43.5, '10/36'), '20': (67.9, '19/36'), '30': (81.8, '27/36'), '36': (83.8, '31/36, 후보 38개')}
sv_rows = ['방법론 1 · 흑백 차분 상위 K', '균등 간격', 'Lab 앞뒤 5초 · ±3초 NMS', 'PELT · Lab (전체 화면)', 'PELT · CLIP', 'PELT · DINOv2 (팬 영역)']
t6 = f'<tr class="team"><th scope="row">팀원 전수 실험 최고값 (같은 영상에서 3,632개 설정 중 선택)</th>' + ''.join(f'<td>{TEAM[k][0]:.1f}%</td>' for k in ('10', '20', '30', '36')) + '<td>–</td></tr>'
t6 += '\n'.join(f'<tr class="{"prop" if "PELT · Lab" in m or "DINOv2" in m else "team" if "방법론" in m else ""}"><th scope="row">{m}</th>'
               + ''.join(f'<td>{SV[m][k]["F2"]*100:.1f}%</td>' for k in ('10', '20', '30', '36')) + f'<td>{SV[m]["36"]["F1"]*100:.1f}%</td></tr>' for m in sv_rows)

kb_order = sorted(KB['results'].items(), key=lambda kv: -kv[1]['k1.0_tol1']['F1'])
t7 = chr(10).join(f'<tr class="{"prop" if k.startswith("PELT") else "team" if "방법론" in k else ""}"><th scope="row">{k}</th>'
               f'<td>{r["k0.5_tol1"]["F1"]*100:.1f}%</td><td>{r["k1.0_tol1"]["F1"]*100:.1f}%</td><td>{r["k1.0_tol2"]["F1"]*100:.1f}%</td></tr>' for k, r in kb_order)

# 진단: 볶기 구간 백분위
dg = [('M1 흑백 차분 상위K', 'team'), ('M2 임베딩 군집', 'team'), ('P1 edge (단일)', ''), ('P1 lbp (단일)', ''),
      ('P1 hsv (단일)', ''), ('P1 clip (단일)', ''), ('P1 lab (단일)', 'prop')]
t4 = '\n'.join(f'<tr class="{c}"><th scope="row">{NAME[m]}</th><td>{DIAG[m]["stir_pct"]*100:.0f}</td><td>{DIAG[m]["boundary_pct"]*100:.0f}</td>'
               f'<td>{(DIAG[m]["boundary_pct"]-DIAG[m]["stir_pct"])*100:+.0f}</td></tr>' for m, c in dg)

m1, lab = TB['M1 흑백 차분 상위K'], TB['P1 lab (단일)']
V = dict(R_M1=f'{m1["3"]["R2"]:.3f}', R_LAB=f'{lab["3"]["R2"]:.3f}', UP=f'{(lab["3"]["R2"]/m1["3"]["R2"]-1)*100:.0f}',
         ADD_M1=f'{m1["3"]["add"]:.3f}', ADD_LAB=f'{lab["3"]["add"]:.3f}', P_LAB=f'{lab["3"]["P2"]:.3f}', P_M1=f'{m1["3"]["P2"]:.3f}',
         CAP_M1=f'{m1["3"]["cap"]:.3f}', CAP_LAB2=f'{lab["2"]["cap"]:.3f}', FR_M1=f'{m1["3"]["frames"]/1000:.1f}', FR_LAB2=f'{lab["2"]["frames"]/1000:.1f}',
         FR_SAVE=f'{(1-lab["2"]["frames"]/m1["3"]["frames"])*100:.0f}', WIN_LAB=WINS['P1 lab (단일)'],
         PL_F=f'{plf["test"]["R2"]:.3f}', PL_S=f'{pl[n]["F1"]:.2f}', PC_S=f'{ST["PELT RBF (CLIP)"][n]["F1"]:.2f}', NREF=NREF,
         M1_S=f'{ST["M1 흑백 차분 상위K"][n]["F1"]:.2f}', LAB_S=f'{ST["P1 lab (단일)"][n]["F1"]:.2f}')

html = f'''<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>S1 검출 방식 벤치마크</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;800&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>{style}
table{{min-width:640px}}
@page{{size:A4 landscape;margin:9mm 11mm}}
code{{overflow-wrap:anywhere}}
@media print{{body{{background:#fff;font-size:12.5px}}main{{max-width:none;padding:0;gap:0}}.slide{{break-before:page;border:0;padding:0;gap:12px}}.slide:first-child{{break-before:auto}}h1{{font-size:30px}}h2{{font-size:21px}}.lead{{font-size:15px}}.kpi b{{font-size:26px}}svg.chart{{width:auto;max-width:100%;min-width:0;max-height:112mm;margin:0 auto}}table{{font-size:11px;min-width:0}}th,td{{padding:4px 7px}}.note{{font-size:10.5px}}}}
</style>
<main>

<section class="slide">
  <div class="eyebrow">S1 전이 후보 검출 · 벤치마크 · 2026-10-14</div>
  <h1>S1 기본값으로 <span class="hl">PELT 변화점 탐지</span>를 권합니다</h1>
  <p class="lead">방법론 1~3, 팀원 제안 1·2, 논문 기법(GEBD 앞뒤 비교, PELT)을 같은 후보 수·같은 0.5초 격자로 비교했습니다. 경계 밀도가 다른 세 데이터 모두에서 PELT가 1위이거나 상위권이었고, 방법론 1~3은 균등 간격과 큰 차이가 없거나 더 낮았습니다.</p>
  <div class="tablebox"><table style="min-width:620px">
    <thead><tr><th style="text-align:left">데이터 (경계 간격)</th><th>지표</th><th>1위</th><th>PELT · Lab</th><th>방법론 1</th><th>균등 간격</th></tr></thead>
    <tbody>
      <tr><th scope="row">볶음밥 LFS 시험 5편 (넓음)</th><td>재현율 ±2초 · 분당 3개</td><td>Lab 앞뒤 5초 {TB["P1 lab (단일)"]["3"]["R2"]:.3f}</td><td class="hl">{P["fried"]["PELT RBF (Lab)"]["test"]["R2"]:.3f}</td><td>{TB["M1 흑백 차분 상위K"]["3"]["R2"]:.3f}</td><td>{TB["M0 균등 간격"]["3"]["R2"]:.3f}</td></tr>
      <tr><th scope="row">스테이크 정밀 기준 (3.8초)</th><td>F1 ±2초 · 후보 {NREF}개</td><td>PELT · DINOv2 {SV["PELT · DINOv2 (팬 영역)"]["36"]["F2"]:.2f}</td><td class="hl">{SV["PELT · Lab (전체 화면)"]["36"]["F2"]:.2f}</td><td>{SV["방법론 1 · 흑백 차분 상위 K"]["36"]["F2"]:.2f}</td><td>{SV["균등 간격"]["36"]["F2"]:.2f}</td></tr>
      <tr><th scope="row">편집 숏폼 5편 (2.1초)</th><td>F1 ±1초 · 후보 = 경계 수</td><td>PELT · CLIP {KB["results"]["PELT · CLIP"]["k1.0_tol1"]["F1"]:.2f}</td><td class="hl">{KB["results"]["PELT · Lab (전체 화면)"]["k1.0_tol1"]["F1"]:.2f}</td><td>{KB["results"]["방법론 1 · 흑백 차분 상위 K"]["k1.0_tol1"]["F1"]:.2f}</td><td>{KB["results"]["균등 간격"]["k1.0_tol1"]["F1"]:.2f}</td></tr>
    </tbody>
  </table></div>
  <ul>
    <li><b>무엇</b>: 프레임 특징의 분포가 바뀌는 지점을 RBF 커널 PELT로 찾습니다. 후보 수만 주면 되고 창 길이·NMS 폭을 정하지 않습니다. 특징은 저비용이면 Lab 색(OpenCV, 6개 숫자), 정확도 우선이면 CLIP·DINOv2(사전학습 모델 추론만, 학습 없음)입니다.</li>
    <li><b>왜</b>: 볶는 동작은 색·장면 분포를 거의 바꾸지 않고 재료 투입·덜어내기·익음은 바꿉니다. Lab 신호는 볶기 구간을 백분위 {DIAG["P1 lab (단일)"]["stir_pct"]*100:.0f}, 경계를 {DIAG["P1 lab (단일)"]["boundary_pct"]*100:.0f}로 갈랐고, 흑백 차분은 {DIAG["M1 흑백 차분 상위K"]["stir_pct"]*100:.0f}와 {DIAG["M1 흑백 차분 상위K"]["boundary_pct"]*100:.0f}로 구분하지 못했습니다.</li>
    <li><b>고정 창의 한계</b>: Lab 앞뒤 5초 비교는 경계가 넓은 볶음밥에서 최고지만, 경계가 촘촘한 스테이크·숏폼에서는 창이 넓어 무너집니다. 방법론 1의 6초 간격 규칙도 같은 이유로 촘촘한 영상에서 크게 손해를 봅니다.</li>
  </ul>
  <p class="note">기준 경계는 모두 사람 정답이 아닙니다: ① 팀 1fps Luna 보정 라벨 ② 팀원 MR의 스테이크 행동표 ③ 같은 방법으로 만든 숏폼 5편 행동표(어시스턴트 검토 초안). 특징 종류 일부는 결과를 본 뒤 골랐습니다. 회사 정답 라벨이 오면 같은 스크립트로 재평가합니다.</p>
</section>

<section class="slide">
  <div class="eyebrow">벤치 설계</div>
  <h2>회사 명세서의 비교 측정 조건을 그대로 따랐습니다</h2>
  <div class="cols">
    <ul>
      <li><b>교체 가능한 모듈</b>: 검출 = 점수 함수(특징 → 시점별 점수) + 선택 규칙(점수, K → 후보). <code>s1bench.py</code>의 <code>methods()</code>에 한 줄로 추가합니다.</li>
      <li><b>같은 조건</b>: 모든 방식에 같은 후보 수 K(분당 1·2·3·4·6개), 같은 2fps 격자, 같은 S2 규칙(10초 균등 + 후보 ±2초 0.5초 간격).</li>
      <li><b>지표</b>: 재현율(±2·±5초 일대일 매칭), 정밀도, 경계 평균 오차, 판독 프레임 수, 경계 포착률, 유형별 재현율(투입 · 덜어내기·세척 · 외관 변화).</li>
    </ul>
    <ul>
      <li><b>평가 분리</b>: 개발 5편(v1YP, Mpes, 4FBV, OsF1, U84g)에서 계열별 설정을 고르고 시험 5편(U13K, f1n3, db3X, xokD, 8jWU)에서 보고합니다.</li>
      <li><b>신호를 따로 잰 뒤 결합</b>: 팀원 제안 1의 특징(Lab, 엔트로피, LBP, 에지, 고주파)과 HSV·CLIP을 하나씩 측정한 뒤 결합했습니다.</li>
      <li><b>데이터</b>: 팀 LFS 영상 10편(12.2시간) 전체, 정밀 기준은 스테이크 1편 {V["NREF"]}개 경계.</li>
    </ul>
  </div>
</section>

<section class="slide">
  <div class="eyebrow">결과 1 · 시험 5편 · 분당 후보 3개</div>
  <h2>단일 특징 중 Lab 색이 가장 좋았고, 아무렇게나 합치면 오히려 떨어졌습니다</h2>
  <div class="tablebox"><table>
    <thead><tr><th style="text-align:left">방식 (개발에서 고른 설정)</th><th>재현율 ±2초</th><th>재현율 ±5초</th><th>정밀도 ±2초</th><th>평균 오차</th><th>투입</th><th>덜어내기·세척</th><th>외관 변화</th><th>방법론1 대비 우세(10편)</th></tr></thead>
    <tbody>{t1}</tbody>
  </table></div>
  <p class="note">유형별은 ±2초 재현율. 평균 오차는 ±5초 안에서 매칭된 경계의 절대 오차. Lab+LBP+에지+HSV 순위 결합({TB["제안1 저비용 결합"]["3"]["R2"]:.3f})은 Lab 단독({V["R_LAB"]})보다 낮습니다. 약한 신호(LBP·에지)가 섞이면 희석됩니다. 명세서가 "처음부터 합치지 말고 각각 측정하라"고 한 이유가 숫자로 드러난 부분입니다.</p>
</section>

<section class="slide">
  <div class="eyebrow">결과 2 · 예산과 비용</div>
  <h2>분당 4개 이하에서는 Lab이 가장 높고, 같은 포착률을 더 적은 프레임으로 냅니다</h2>
  <div class="cols">
    <div class="chartbox">{ch_recall}</div>
    <div class="chartbox">{ch_cost}</div>
  </div>
  <p class="note">시험 5편 합산. 방법론 1이 분당 3개({V["FR_M1"]}천 장)로 얻는 경계 포착률 {V["CAP_M1"]}을 Lab은 분당 2개({V["FR_LAB2"]}천 장)로 {V["CAP_LAB2"]}까지 얻습니다. 분당 6개에서는 PELT·CLIP이 앞섭니다(재현율 {TB["PELT RBF (CLIP)"]["6"]["R2"]:.3f} vs {TB["P1 lab (단일)"]["6"]["R2"]:.3f}). 명세서 추가 기능의 비용-정확도 곡선입니다.</p>
</section>

<section class="slide">
  <div class="eyebrow">결과 3 · 팀원 MR 스테이크 정밀 기준 (U84grB8u_-k, 경계 {V["NREF"]}개)</div>
  <h2>경계가 촘촘한 영상에서는 창 크기를 정하지 않는 PELT가 강합니다</h2>
  <div class="tablebox"><table>
    <thead><tr><th style="text-align:left">방식</th><th>F1 ±1초 (후보 15개)</th><th>F1 ±1초 (후보 {V["NREF"]}개)</th><th>재현율</th><th>정밀도</th><th>투입</th><th>뚜껑·뒤집기</th></tr></thead>
    <tbody>{t2}</tbody>
  </table></div>
  <p class="note">137초에 경계 {V["NREF"]}개(평균 3.8초 간격, 시간 압축 영상). 앞뒤 5초 창과 ±3초 NMS는 후보를 15개 남짓밖에 만들지 못해 후보 수를 늘려도 정체됩니다(Lab {V["LAB_S"]}). 창 길이를 정하지 않는 PELT는 후보 수만 주면 되어 CLIP {V["PC_S"]}, Lab {V["PL_S"]}입니다. 팀원 차트(사람 정답 35개 요리 영상)에서도 RBF PELT가 1위였습니다. 투입·뚜껑 재현율은 ±1초, 후보 {V["NREF"]}개 기준입니다.</p>
</section>

<section class="slide">
  <div class="eyebrow">권장안 · 두 기준을 함께 보면</div>
  <h2>기본은 Lab 특징, 선택 규칙은 영상의 경계 밀도에 맞춥니다</h2>
  <div class="tablebox"><table style="min-width:520px">
    <thead><tr><th style="text-align:left">방식</th><th>볶음밥 개발 5편 재현율</th><th>볶음밥 시험 5편 재현율</th><th>스테이크 F1 (후보 {V["NREF"]}개)</th></tr></thead>
    <tbody>{t3}</tbody>
  </table></div>
  <ul>
    <li><b>Lab 앞뒤 5초</b>: 볶음밥처럼 경계 간격이 넓은 영상에서 최고. 촘촘한 영상에서는 창이 넓어 약합니다.</li>
    <li><b>PELT · Lab</b>: 두 기준 모두에서 상위권이고 창·NMS 설정이 없습니다. 요리 종류가 늘어나는 회사 데이터에 기본값으로 가장 안전합니다.</li>
    <li><b>PELT · CLIP</b>: 촘촘한 영상에서 최고지만 CLIP 추론이 필요합니다. 상한 확인용 비교 모듈로 둡니다.</li>
  </ul>
  <p class="note">PELT·Lab과 Lab 좁은 창은 시험 결과를 본 뒤 추가한 사후 확인이라 개발·시험을 따로 표시했습니다. 개발과 시험 수치가 비슷해 과적합 징후는 작습니다.</p>
</section>

<section class="slide">
  <div class="eyebrow">추가 확인 · 팀원 스테이크 전수 실험과 같은 조건 비교</div>
  <h2>서로 다른 특징·코드로 돌려도 PELT가 가장 좋다는 결론이 같습니다</h2>
  <div class="tablebox"><table style="min-width:600px">
    <thead><tr><th style="text-align:left">방식 (스테이크, 기준 경계 36개)</th><th>F1 ±2초 · 후보 10</th><th>후보 20</th><th>후보 30</th><th>후보 36</th><th>F1 ±1초 · 후보 36</th></tr></thead>
    <tbody>{t6}</tbody>
  </table></div>
  <ul>
    <li>팀원 실험(experiments/steak_roi_embeddings_20261013)은 같은 행동표에서 같은 36개 경계를 썼고, RBF PELT가 83.3%로 상위권이었습니다. 이 실험에서도 PELT가 가장 좋았습니다.</li>
    <li>팀원 값은 이 영상에서 고른 최고값이고, 이 실험은 이 영상으로 창·벌점을 튜닝하지 않았습니다(PELT는 후보 수만 맞춤). 다만 특징 종류(Lab, DINOv2)는 이 영상 결과를 본 뒤 고른 면이 있습니다.</li>
    <li>±2초는 이 영상에서 쉬운 기준입니다(팀원 결과에서 균등 간격 50개가 76.7%). 방식 차이는 ±1초에서 더 잘 보입니다.</li>
    <li>PELT·DINOv2(팬 영역)는 볶음밥 시험 5편에서도 0.325로 PELT·Lab(0.323)과 비슷했습니다. 저비용이면 Lab, 정확도 우선이면 DINOv2(사전학습 모델 추론만, 학습 없음)입니다.</li>
  </ul>
  <p class="note">코드: steak_vs_team.py, 결과: steak_vs_team.json. 매칭은 ±1·±2초 일대일.</p>
</section>

<section class="slide">
  <div class="eyebrow">추가 확인 · 편집된 레시피 숏폼 5편 (카톡 공유 영상, 기준 경계 {KB["n_ref_total"]}개)</div>
  <h2>경계가 2초마다 있는 편집 영상에서도 PELT가 1위지만, 방식 간 차이는 작습니다</h2>
  <div class="tablebox"><table style="min-width:560px">
    <thead><tr><th style="text-align:left">방식</th><th>F1 ±1초 · 후보 = 경계 수 0.5배</th><th>F1 ±1초 · 후보 = 경계 수</th><th>F1 ±2초 · 후보 = 경계 수</th></tr></thead>
    <tbody>{t7}</tbody>
  </table></div>
  <ul>
    <li>기준은 고지혁님 MR과 같은 방법(1fps 개요 + 0.4초 조밀 시트)으로 만든 어시스턴트 검토 초안입니다. 사람 정답이 아닙니다(kakao_review/K1~K5).</li>
    <li>편집 컷과 자막 전환이 경계와 겹쳐서, 흑백 차분도 후보 간격을 1초로 줄이면 강합니다. 방법론 1의 6초 간격 규칙은 촘촘한 경계에서 후보를 버려 크게 떨어집니다.</li>
    <li>고정 창(앞뒤 5초)은 여기서도 무너지고, 후보 수만 주면 되는 PELT가 세 데이터 모두에서 1위 또는 상위권입니다.</li>
    <li>로봇 조리 영상은 컷 없는 연속 촬영이므로, 이 결과보다 볶음밥·스테이크 결과가 실제 조건에 가깝습니다.</li>
  </ul>
  <p class="note">설정은 이 영상들로 고르지 않았습니다. 코드: kakao_bench.py, kakao_review/build_annotations.py</p>
</section>

<section class="slide">
  <div class="eyebrow">추가 확인 · 웍 영역 지정이 꼭 필요한가</div>
  <h2>웍 영역을 지정하지 않고 전체 화면으로 해도 장점이 유지됩니다</h2>
  <div class="tablebox"><table style="min-width:560px">
    <thead><tr><th style="text-align:left">방식</th><th>볶음밥 개발 5편 재현율</th><th>볶음밥 시험 5편 재현율</th><th>시험 정밀도</th><th>스테이크 F1 (후보 {V["NREF"]}개)</th></tr></thead>
    <tbody>{t5}</tbody>
  </table></div>
  <ul>
    <li>볶음밥에서는 웍 영역을 지정하면 0.01~0.03 더 좋습니다. 옆 화구 불꽃과 다른 냄비가 화면에 보이기 때문입니다.</li>
    <li>스테이크에서는 전체 화면이 오히려 좋았습니다. 팬이 화면 대부분을 차지하고 뚜껑 여닫기가 팬 바깥까지 걸칩니다.</li>
    <li>전체 화면이어도 모든 Lab 방식이 방법론 1보다 높습니다. 화각이 다른 회사 영상에는 전체 화면으로 먼저 돌리고, 화각이 정해지면 영역을 지정합니다.</li>
  </ul>
  <p class="note">이미 뽑아 둔 특징으로만 확인했습니다(새 추출·API 호출 없음). 코드: check_fullframe_lab.py</p>
</section>

<section class="slide">
  <div class="eyebrow">왜 이런 결과인가</div>
  <h2>신호가 "동작량"이 아니라 "상태"를 잴수록 순위가 올라갑니다</h2>
  <div class="cols">
    <div class="tablebox"><table style="min-width:420px">
      <thead><tr><th style="text-align:left">신호 (시험 5편)</th><th>볶기 구간 백분위</th><th>경계 백분위</th><th>차이</th></tr></thead>
      <tbody>{t4}</tbody>
    </table></div>
    <ul>
      <li>흑백 차분과 임베딩 군집은 볶기 구간을 경계와 같거나 더 높게 봅니다. 상위 K가 볶기에 소진되고 균등 간격과 비슷해집니다.</li>
      <li>LBP 질감과 에지는 볶을 때 계속 흔들려 오히려 볶기 구간을 경계보다 높게 봅니다. 팀원 제안 1에서 이 둘은 빼는 게 맞습니다.</li>
      <li>Lab 색은 볶기 구간을 무작위 수준으로 낮추고 경계를 가장 높게 둡니다. 달걀·채소·밥·소스 투입과 덜어내기는 모두 웍 안의 색 분포를 바꿉니다.</li>
      <li>팀원 제안 2(진입×지속 변화)는 덜어내기에 강하고({TB["제안2 진입×지속"]["3"]["tra"]:.3f}) 투입에 약했습니다({TB["제안2 진입×지속"]["3"]["add"]:.3f}). 노점 영상은 볶는 내내 손이 웍에 있어 "진입"이 경계를 가려내지 못합니다.</li>
    </ul>
  </div>
</section>

<section class="slide">
  <div class="eyebrow">한계와 다음 단계</div>
  <h2>회사 정답 라벨로 같은 벤치를 다시 돌리면 결론이 확정됩니다</h2>
  <div class="cols">
    <ul>
      <li>볶음밥 기준은 Luna 라벨이고 VLM이 조밀 판독한 구간에서만 평가했습니다. 스테이크 기준은 어시스턴트 검토 초안 1편입니다.</li>
      <li>볶음밥 9편이 같은 채널·주방입니다. 웍 ROI는 이 화각 기준으로 고정했습니다. 화각이 바뀌면 ROI 지정이 필요합니다.</li>
      <li>정밀도는 0.5 안팎입니다. 후보 절반은 기준 사건과 2초 이상 떨어져 있습니다. S1은 판독 위치를 고르는 단계이고, 확정은 S3·S4의 몫입니다.</li>
    </ul>
    <ul>
      <li>회사 정답 라벨과 사람 간 경계 편차(성능 상한)를 받으면 <code>s1bench.py</code>의 기준 로더만 바꿔 재평가합니다.</li>
      <li>팀원 차트의 사람 정답 영상 1편(경계 35개)을 같은 벤치에 넣으면 세 번째 독립 기준이 됩니다.</li>
      <li>S1 모듈 후보: Lab 앞뒤 비교, PELT·Lab(기본), PELT·CLIP(상한 비교), 방법론 1(기준선). DB의 <code>scan_signal</code>·<code>transition_candidate</code>에 그대로 저장할 수 있습니다.</li>
    </ul>
  </div>
  <p class="note">코드·원자료: <code>experiments/s1_two_window_20261013/</code> s1bench.py, steak_bench.py, bench_report.py, posthoc_lab_pelt.py, check_fullframe_lab.py, steak_vs_team.py, extract_handcrafted.py, bench/*.json, bench_summary.json, steak_bench.json. 근거 논문: GEBD(Shou et al., ICCV 2021, arXiv 2101.10511), PELT(Killick et al., JASA 2012), Foote(ICME 2000), ABD(Du et al., CVPR 2022). Git에는 올리지 않았습니다.</p>
</section>

</main>
</html>'''
(HERE / 's1_bench_report.html').write_text(html, encoding='utf-8')
print('ok', len(html))
