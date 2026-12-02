"""Build a self-contained HTML presentation using real video evidence."""
import base64
import csv
import hashlib
import html
import json
from pathlib import Path
import urllib.request

import cv2

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
TMP = ROOT / 'tmp/methodology-html'
TMP.mkdir(parents=True, exist_ok=True)


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def esc(text):
    return html.escape(str(text), quote=True)


with (ROOT / 'video/manifest.csv').open(encoding='utf-8-sig', newline='') as stream:
    records = list(csv.DictReader(stream))
pilaf = next(r for r in records if 'f52dc07b0853' in r['path'])
fc06 = next(r for r in records if r['legacy_id'] == 'FC06')
project_path = Path(pilaf['path']).with_suffix('.project.json')
draft = read(project_path)
# The app can archive the v1 run when its prompt changes. This presentation
# describes yesterday's v1 analysis, including its retained 286 observations.
versions = [draft] + draft.get('analysis_history', [])
v1 = next(v for v in versions if v.get('prompt_version') == 'cooking-second-v1' and v.get('samples'))
draft = {**draft, **v1}
assert len(draft['samples']) == 286 and len(draft['ai_segments']) == 33
summary = read('experiments/frame_sampling/pan_full_hsv/summary.json')
scan = read('experiments/frame_sampling/pan_full_hsv/FC06/scan.json')

font = TMP / 'PretendardVariable.woff2'
font_url = 'https://raw.githubusercontent.com/orioncactus/pretendard/v1.3.9/packages/pretendard/dist/web/variable/woff2/PretendardVariable.woff2'
if not font.is_file():
    urllib.request.urlretrieve(font_url, font)
assert font.read_bytes()[:4] == b'wOF2'
font_uri = 'data:font/woff2;base64,' + base64.b64encode(font.read_bytes()).decode()
font_license = (ROOT / 'presentations/robotable_direction/assets/Pretendard-LICENSE.txt').read_text(encoding='utf-8')

frames = {}
def frame(record, second):
    key = record['oid'] + '@' + str(second)
    if key not in frames:
        cap = cv2.VideoCapture(str(ROOT / record['path']))
        cap.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
        ok, original = cap.read()
        cap.release()
        if not ok:
            raise ValueError('Cannot decode requested frame: ' + key)
        original = cv2.resize(original, (1280, round(original.shape[0] * 1280 / original.shape[1])))
        ok, jpeg = cv2.imencode('.jpg', original, [cv2.IMWRITE_JPEG_QUALITY, 91])
        assert ok
        frames[key] = {'uri': 'data:image/jpeg;base64,' + base64.b64encode(jpeg).decode(),
                       'time_s': second, 'source': record['path'], 'bgr': original,
                       'jpeg_sha256': hashlib.sha256(jpeg.tobytes()).hexdigest()}
    return frames[key]['uri']


def photo(record, second, style='', cls='', alt=''):
    return f'<img class="{cls}" style="{style}" src="{frame(record, second)}" alt="{esc(alt or record["dish"] + " " + str(second) + "초 프레임")}">'


def roi(second, width, height, top, left):
    state = min(scan['states'], key=lambda s: abs(s['time_s'] - second))
    x, y = state['center']; a, b = [v * .78 for v in state['axes']]
    seed = summary['config']['manual_seeds']['FC06']
    sx, sy = seed[0]; sa, sb = [v * .78 for v in seed[1]]
    overlays = (f'<ellipse cx="{sx}" cy="{sy}" rx="{sa}" ry="{sb}" transform="rotate({seed[2]} {sx} {sy})" class="fixed-ellipse"/>'
                f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" transform="rotate({state["angle"]} {x} {y})" class="tracked-ellipse"/>')
    return f'<div class="roi-photo" style="left:{left}px;top:{top}px;width:{width}px;height:{height}px">' + photo(fc06, second) + f'<svg viewBox="0 0 320 180" role="img" aria-label="기록된 고정 ROI와 추적 ROI">{overlays}</svg><span class="stamp">FC06 / {second:03d}s</span></div>'


# One illustrative adjacent-frame HSV comparison, not a new benchmark.
distances = {}
for kind, channels, bins, ranges in [('HS', [0, 1], [24, 16], [0, 180, 0, 256]), ('V', [2], [16], [0, 256])]:
    histograms = []
    for second in (124.5, 125.0):
        frame(pilaf, second)
        bgr = frames[pilaf['oid'] + '@' + str(second)]['bgr']
        hsv = cv2.cvtColor(cv2.resize(bgr, (320, 180)), cv2.COLOR_BGR2HSV)
        histogram = cv2.calcHist([hsv], channels, None, bins, ranges)
        histograms.append(cv2.normalize(histogram, None, norm_type=cv2.NORM_L1))
    distances[kind] = cv2.compareHist(*histograms, cv2.HISTCMP_BHATTACHARYYA)

methods = [('uniform', '균일 샘플링'), ('full_hsv', '전체 화면 HSV'), ('fixed_hsv', '고정 팬 ROI'),
           ('tracked_hsv', '추적 팬 ROI'), ('full_tracked_mean', '전체 + 추적 ROI')]
chart = ''
comparison_values = []
for method, label in methods:
    a = next(r for r in summary['aggregate'] if r['cohort'] == 'fixed10' and r['density_pm'] == 3 and r['method'] == method)
    b = next(r for r in summary['aggregate'] if r['cohort'] == 'bulgogi1' and r['density_pm'] == 3 and r['method'] == method)
    comparison_values.append({'method': method, 'fixed10': a['fine_boundaries'], 'bulgogi1': b['fine_boundaries']})
    chart += f'''<div class="comparison-row"><div class="method-name">{label}</div>
    <div class="bar-line"><div class="bar-track"><div class="bar" style="width:{a['fine_boundaries']/6*100}%"></div></div><span>{a['fine_boundaries']} / 6</span></div>
    <div class="bar-line"><div class="bar-track"><div class="bar second" style="width:{b['fine_boundaries']/7*100}%"></div></div><span>{b['fine_boundaries']} / 7</span></div></div>'''

timeline = ''
for i, row in enumerate(draft['ai_segments']):
    group = 'uncertain' if row['uncertain'] else ('stir' if row['label'] == '볶기' else ('wait' if row['label'] == '대기' else 'add'))
    width = (row['end_s'] - row['start_s']) / draft['duration_s'] * 100
    title = f"{row['start_s']:.1f}–{row['end_s']:.1f}s / AI 초안: {row['label']}"
    timeline += f'<button class="segment {group}" style="width:{width}%" data-segment="{i}" title="{esc(title)}" aria-label="{esc(title)}"></button>'

def meta(section, number):
    return f'<div class="meta"><span>ROBOTABLE</span><span>{section}</span><span>METHOD / {number:02d}</span></div>'

def footer(text):
    return f'<div class="foot">{text}</div>'

def notes(content):
    return f'<aside class="notes" hidden>{content}</aside>'

sources = {
    'HSV': 'https://docs.opencv.org/4.x/df/d9d/tutorial_py_colorspaces.html',
    'Histogram': 'https://docs.opencv.org/4.x/d8/dc8/tutorial_histogram_comparison.html',
    'OpticalFlow': 'https://docs.opencv.org/4.x/d4/dee/tutorial_optical_flow.html',
    'Tracking': 'https://docs.ultralytics.com/modes/track',
}
def link(name, uri):
    return f'<a href="{esc(uri)}" target="_blank" rel="noopener">{esc(name)}</a>'

slides = []
slides.append(f'''<section class="slide hero active" data-title="조리 영상 방법론">
<div class="sheet"><div class="paper">{meta('HSV / PAN ROI',1)}
<h1>조리 영상<br>방법론</h1><div class="hero-copy"><h2>색의 변화와<br>팬 영역을 함께 관찰</h2><p>HSV 변화 분석과 팬 ROI 추적 비교<br>필라프 AI 1차 라벨링을 활용한 후속 검토</p></div>
{footer('발표 초안 / 2026.10.15')}</div><div class="visual hero-visual">{photo(pilaf,220,cls='hero-img')}<div class="shade"></div><div class="image-top">필라프 1 / 실제 영상 220s</div><div class="big-en">HSV<br>× ROI</div></div></div>
{notes('사용자의 방법론 발표 초안. 스테이크 YOLOE 실험은 제외했다. HSV·수동 초기화 ROI 실험은 기존 저장소 자료, 팬 탐지와 추적의 통합은 확장안이다. 필라프 AI 1차 구간은 사용자가 전체 육안 확인을 완료했다고 확인했다.')}</section>''')

slides.append(f'''<section class="slide" data-title="HSV 색 변화"><div class="sheet"><div class="paper">{meta('COLOR CHANGE',2)}
<h1>HSV<br>색 변화</h1><div class="copy"><h2>색과 밝기의 분포로<br>변화 시점을 찾는다</h2><p>프레임 간 변화가 큰 시점을 후보로 선택한다.</p></div>
<div class="hsv-row"><div><b>H</b><span>색상</span></div><div><b>S</b><span>채도</span></div><div><b>V</b><span>밝기</span></div></div>
<div class="technical">H–S 24×16 / V 16 / L1 정규화<br>Bhattacharyya 거리의 백분위 순위 평균</div>
{footer('HSV 점수는 시각적 변화량이며, 조리 단계 확정에는 추가 확인이 필요하다.')}</div>
<div class="visual pair-visual"><div class="image-top">필라프 1 / 전체 화면 비교 예시</div><figure class="frame-one">{photo(pilaf,124.5)}<figcaption>124.5s</figcaption></figure><figure class="frame-two">{photo(pilaf,125.0)}<figcaption>125.0s</figcaption></figure></div></div>
{notes('H–S와 V를 별도로 계산한 뒤 영상 내 순위로 결합한다. 3차원 HSV 히스토그램이 아니다. 예시 프레임은 320×180으로 축소해 비교했으며, 거리 HS=' + f'{distances["HS"]:.4f}' + ', V=' + f'{distances["V"]:.4f}' + '. 이 예시 계산은 전체 필라프 벤치마크나 정답 평가가 아니다. 색·밝기 변화에는 조명, 반사, 손과 도구의 가림도 영향을 줄 수 있다. ' + link('OpenCV 색 공간',sources['HSV']) + ' / ' + link('OpenCV 히스토그램 비교',sources['Histogram']) + '. 구현 근거: experiments/frame_sampling/hs_v_ablation/summary.json.')}</section>''')

slides.append(f'''<section class="slide" data-title="팬 ROI 추적"><div class="sheet"><div class="paper">{meta('REGION TRACKING',3)}
<h1>팬 ROI<br>추적</h1><div class="copy"><h2>팬 테두리를 따라<br>조리 영역을 갱신한다</h2><p>기존 구현은 팬 타원을 수동으로 지정하고<br>영상의 특징점과 테두리로 위치를 보정한다.</p></div>
<ol class="steps"><li><span>01</span>테두리 특징점의 광학 흐름 추적</li><li><span>02</span>팬 테두리 에지에 타원을 재정렬</li><li><span>03</span>팬 내부 영역의 HSV 변화 비교</li></ol>
{footer('추적이 유효하지 않은 프레임 쌍에는 전체 화면 HSV 점수를 사용한다.')}</div>
<div class="visual"><div class="image-top">기존 실험 FC06 / 기록된 ROI 오버레이</div>{roi(70,600,337.5,64,28)}{roi(0,288,162,438,28)}{roi(150,288,162,438,340)}
<div class="roi-legend"><span class="fixed-key">고정 ROI</span><span class="tracked-key">추적 ROI</span></div><p class="visual-note">타원의 축을 0.78배로 줄인<br>팬 내부에서 히스토그램을 계산한다.</p></div></div>
{notes('실제 FC06 프레임에 scan.json의 좌표를 그대로 올린 증거 도식. 노란 점선은 고정 seed, 연두 실선은 기록된 tracking state다. Lucas–Kanade 왕복 오차와 RANSAC으로 특징점 이동을 확인하고 팬 테두리 정렬로 누적 오차를 보정한다. 실제 추적 정확도 IoU는 측정되지 않았다. ' + link('OpenCV 광학 흐름',sources['OpticalFlow']) + '. 로컬 근거: experiments/frame_sampling/pan_full_hsv/FC06/scan.json, experiments/archive/legacy/scripts/compare_pan_full.py.')}</section>''')

slides.append(f'''<section class="slide" data-title="팬 객체 탐지 연결 방향"><div class="sheet"><div class="paper">{meta('DETECTION / EXTENSION',4)}
<h1 class="compact">팬 탐지<br>연결 방향</h1><div class="copy"><h2>초기 ROI 설정을<br>객체 탐지로 확장한다</h2><p>팬의 위치를 탐지한 뒤 같은 객체를 추적하고,<br>그 영역 안에서 HSV 변화를 비교하는 구조.</p></div>
<ol class="steps"><li><span>01</span>팬 객체 탐지로 초기 영역 설정</li><li><span>02</span>ROI 추적으로 프레임 간 위치 갱신</li><li><span>03</span>팬 내부 변화와 전체 화면 신호 비교</li></ol>
{footer('확장안 / 현재 자료에서는 객체 탐지와 HSV 추적의 통합 검증 전이다.')}</div>
<div class="visual hero-visual">{photo(pilaf,90,cls='hero-img')}<div class="shade"></div><div class="image-top">필라프 1 / 실제 영상 090s</div><div class="big-en smaller">DETECT<br>& TRACK</div><div class="image-bottom">탐지와 추적을 연결하는 제안 구조</div></div></div>
{notes('이 장은 다음 구현의 설계이며 완료한 실험이나 탐지 결과를 뜻하지 않는다. 스테이크 YOLOE 수치·영상·마스크를 사용하지 않았다. 팬 객체 탐지 모델의 선택과 학습 필요 여부는 별도 확인 대상이다. 탐지 결과를 시간에 따라 연관시키는 구조의 참고: ' + link('Ultralytics 추적 문서',sources['Tracking']) + '.') }</section>''')

slides.append(f'''<section class="slide" data-title="영역별 비교 결과"><div class="sheet"><div class="paper">{meta('CONTROLLED COMPARISON',5)}
<h1 class="compact">영역별<br>비교 결과</h1><div class="copy"><h2>ROI 추적의 효과는<br>영상에 따라 달랐다</h2><p>선택 프레임 수를 맞춰 영역 효과를 비교했다.</p></div>
<div class="findings"><p>불고기에서는 HSV 계열의<br>정밀 관측 기회가 늘어났다.</p><p>고정 카메라 영상에서는<br>추적 ROI의 일관된 우위를 확인하지 못했다.</p></div>
{footer('기존 개발 실험 / 분당 후보 밀도 3 조건 / 독립 사람 정답 검증 전')}</div>
<div class="visual chart-visual"><div class="chart-title">정밀 관측이 가능했던 기준 경계 수</div><div class="chart-columns"><span>고정 카메라 10개<br>기준 경계 6개</span><span>불고기 1개<br>기준 경계 7개</span></div><div class="chart">{chart}</div><p class="chart-foot">정밀 관측: 기준 경계의 앞뒤를<br>1초 이내 간격의 선택 프레임으로 둘러싼 경우<br><strong>이 수치는 조리 단계 인식 정확도가 아니다.</strong></p></div></div>
{notes('표시된 수치는 pan_full_hsv/summary.json의 density_pm=3, fixed10 및 bulgogi1 집계. fixed10은 총 999개, 불고기는 총 491개 선택 프레임으로 각 코호트 내부 방법들의 예산을 맞췄다. 기준은 미검수 개발 초안이며 fixed10의 6개 경계는 3개 짧은 행동의 시작·끝에 해당한다. 전체+추적 ROI는 두 점수의 평균이다. 작은 참조 표본과 동일 영상에서의 선택 때문에 일반적인 우위나 통계적 유의성을 주장하지 않는다.')}</section>''')

slides.append(f'''<section class="slide" data-title="필라프 AI 1차 라벨링"><div class="sheet"><div class="paper">{meta('PILAF / AI DRAFT',6)}
<h1 class="compact">AI 1차<br>라벨링</h1><div class="copy"><h2>어제 필라프 영상의<br>초별 관찰 결과를 확보했다</h2><p>Gemini 3.8 Flash / thinking medium<br>1초 간격의 관찰을 연속 구간으로 묶었다.</p></div>
<div class="stats"><div><b>{len(draft['samples'])}</b><span>초별 AI 결과</span></div><div><b>{len(draft['ai_segments'])}</b><span>AI 구간</span></div><div><b class="review-status">완료</b><span>전체 구간 확인</span></div></div>
{footer('필라프 1 / 285.08초 / 사용자가 전체 구간의 육안 확인을 완료했다.')}</div>
<div class="visual ai-visual"><div class="image-top">필라프 1 / 실제 영상 183s</div><figure class="ai-frame">{photo(pilaf,183)}</figure><div class="timeline-title">AI 1차 구간 33개 / 구간을 눌러 확인</div><div class="timeline">{timeline}</div><div class="timeline-axis"><span>0s</span><span>285.08s</span></div><div class="timeline-legend"><span class="wait-key">대기</span><span class="stir-key">볶기</span><span class="add-key">투입</span><span class="uncertain-key">불확실</span></div><div id="segment-detail" aria-live="polite">183.0–187.0s<br><strong>AI 초안: 재료 넣기</strong></div><p class="ai-foot">대표 이미지는 183초 프레임으로 고정되어 있다.<br>타임라인은 AI가 처음 생성한 구간을 표시한다.</p></div></div>
{notes('필라프 1 원본 SHA256 f52dc07b0853d383de0049a517c67969cd94c544b0b1881ac648927e18816fa1. 기존 cooking-second-v1 결과의 0–285초 총 286개 samples와 AI 1차 구간 33개를 사용했다. 2026-10-15 사용자가 모든 구간을 눈으로 확인했다고 명시적으로 확인했다. 앱의 reviewed 체크는 반영되지 않았으며, 실제 육안 확인 완료와 앱의 저장 상태를 구분했다. 확인 완료 구간 수를 앱 플래그에서 추정하거나 프로젝트의 검수 상태를 자동 변경하지 않았다. 시각화를 위해 기름·재료·양념 넣기를 투입 색상으로 묶었으며 원본 라벨은 변경하지 않았다. 라벨링 파일: ' + esc(project_path.as_posix()))}</section>''')

slides.append(f'''<section class="slide" data-title="필라프 후속 비교 설계"><div class="sheet"><div class="paper">{meta('NEXT COMPARISON',7)}
<h1 class="compact">필라프<br>비교 설계</h1><div class="copy"><h2>같은 영상과 예산으로<br>세 관찰 영역을 비교한다</h2><p>전체 화면, 고정 팬 ROI, 추적 팬 ROI를<br>동일 조건에서 나란히 확인한다.</p></div>
<ol class="steps final-steps"><li><span>01</span>육안 확인한 라벨·경계를 비교 기준으로 사용</li><li><span>02</span>같은 HSV 특징과 선택 프레임 수 적용</li><li><span>03</span>경계 관측 기회·누락·추적 실패 비교</li></ol>
{footer('계획 / 필라프 영상에서 HSV와 ROI의 정답 비교는 아직 수행 전이다.')}</div>
<div class="visual hero-visual">{photo(pilaf,145,cls='hero-img')}<div class="shade"></div><div class="image-top">필라프 1 / 실제 영상 145s</div><div class="big-en smaller">HSV<br>+ ROI</div><div class="image-bottom">변화 시점과 관찰 영역을 함께 검토</div></div></div>
{notes('향후 비교 설계. 사용자가 전체 육안 확인을 완료한 라벨과 경계를 비교 기준으로 사용한다. 실제 평가 시에는 이 기준의 영상 SHA256과 라벨 버전을 고정한다. 영역 효과를 분리하려면 같은 영상, 색 특징, 샘플 간격, 선택 프레임 수, 후속 판단 설정을 유지한다. ROI 위치 정확도와 관측 기회는 각각 평가해야 한다. 아직 필라프 전체 HSV 스캔, 팬 자동 탐지·추적 평가, 정답 경계 비교 또는 토큰 절약 실험은 수행하지 않았다.')}</section>''')

CSS = r'''
*{box-sizing:border-box}html,body{margin:0;height:100%;overflow:hidden}body{font-family:Pretendard,sans-serif;background:#101815;color:#090e0b}button,select{font:inherit}button{cursor:pointer}#viewport{position:relative;width:100vw;height:100vh}#stage{position:absolute;width:1600px;height:900px;transform-origin:top left;background:#17231e;overflow:hidden}#backdrop{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;filter:brightness(.26) saturate(.7);transform:scale(1.025)}.slide{position:absolute;inset:0;display:none}.slide.active{display:block}.sheet{position:absolute;left:64px;top:52px;width:1472px;height:796px;display:grid;grid-template-columns:816px 656px}.paper{position:relative;background:#ebffc1}.visual{position:relative;background:#18241f;color:#f4f7ef;overflow:hidden}.meta{position:absolute;left:32px;right:32px;top:28px;display:flex;align-items:start;justify-content:space-between;font-size:19px;font-weight:450;letter-spacing:-.3px}.meta span:first-child{font-weight:700}.meta span:last-child{text-align:right}h1{position:absolute;left:28px;top:112px;margin:0;font-size:112px;line-height:.99;font-weight:530;letter-spacing:-7px}.compact{font-size:103px;letter-spacing:-6px}.hero h1{top:155px;font-size:119px;line-height:1.03;font-weight:500;letter-spacing:-8px}h2{font-size:37px;line-height:1.21;font-weight:450;letter-spacing:-1.7px;margin:0 0 18px}p{font-size:25px;line-height:1.42;letter-spacing:-.7px;margin:0}.copy{position:absolute;left:32px;right:32px;top:368px}.hero-copy{position:absolute;left:231px;right:30px;top:505px}.hero-copy h2{font-size:41px}.hero-copy p{font-size:24px}.foot{position:absolute;left:32px;right:32px;bottom:24px;font-size:19px;line-height:1.35;letter-spacing:-.45px}.hero-img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:53% center}.shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.08),rgba(0,0,0,0) 36%,rgba(0,0,0,.65))}.image-top{position:absolute;left:28px;right:28px;top:28px;font-size:21px;font-weight:450;z-index:2;letter-spacing:-.4px}.hero-visual .image-top{color:#fff;text-shadow:0 1px 9px #111}.big-en{position:absolute;left:22px;bottom:36px;font-size:126px;line-height:.93;font-weight:440;letter-spacing:-7px;color:#f8ffe8}.big-en.smaller{font-size:89px;bottom:95px;letter-spacing:-5px}.image-bottom{position:absolute;left:28px;bottom:34px;font-size:24px;color:#f6ffe9;letter-spacing:-.7px}.hsv-row{position:absolute;left:32px;right:32px;top:530px;display:flex;gap:85px}.hsv-row div{display:flex;align-items:baseline;gap:19px}.hsv-row b{font-size:72px;line-height:1;font-weight:500;letter-spacing:-4px}.hsv-row span{font-size:26px}.technical{position:absolute;left:32px;right:32px;top:646px;font-size:24px;line-height:1.42;letter-spacing:-.7px}.pair-visual figure{position:absolute;left:28px;width:600px;margin:0}.pair-visual img{width:600px;height:337.5px;display:block}.pair-visual figcaption{position:absolute;left:16px;top:14px;background:rgba(10,17,13,.76);font-size:24px;padding:6px 10px;color:#fff}.frame-one{top:65px}.frame-two{top:426px}.steps{position:absolute;left:32px;right:32px;top:552px;margin:0;padding:0;list-style:none;font-size:26px;line-height:1.35;letter-spacing:-.7px}.steps li{display:flex;gap:22px;align-items:baseline;padding:11px 0}.steps span{font-size:23px;color:#4f6045;font-weight:500;min-width:28px}.roi-photo{position:absolute;overflow:hidden}.roi-photo img{position:absolute;width:100%;height:100%}.roi-photo svg{position:absolute;inset:0;width:100%;height:100%}.fixed-ellipse{fill:none;stroke:#f5d87b;stroke-width:1.2;stroke-dasharray:3 2}.tracked-ellipse{fill:none;stroke:#c1ff73;stroke-width:1.5}.stamp{position:absolute;left:9px;top:9px;background:rgba(0,0,0,.74);padding:5px 8px;font-size:18px;color:white}.roi-legend{position:absolute;left:28px;top:636px;display:flex;gap:38px;font-size:24px}.roi-legend span:before{content:'';display:inline-block;width:28px;height:0;vertical-align:middle;margin-right:10px;border-top:3px solid #c1ff73}.roi-legend .fixed-key:before{border-color:#f5d87b;border-top-style:dashed}.visual-note{position:absolute;left:28px;right:28px;top:686px;font-size:25px;color:#dee6d9}.findings{position:absolute;left:32px;right:32px;top:550px}.findings p{font-size:27px;margin-bottom:25px;line-height:1.33}.chart-title{position:absolute;left:28px;right:28px;top:28px;font-size:27px;line-height:1.25;font-weight:500;letter-spacing:-.9px}.chart-columns{position:absolute;left:28px;right:28px;top:80px;display:grid;grid-template-columns:1fr 1fr;gap:16px;font-size:22px;line-height:1.25;color:#c2ccbf}.chart{position:absolute;left:28px;right:28px;top:154px}.comparison-row{position:relative;height:101px;display:grid;grid-template-columns:1fr 1fr;gap:12px;align-content:start}.method-name{grid-column:1/3;font-size:24px;margin-bottom:3px;letter-spacing:-.7px}.bar-line{display:flex;align-items:center;gap:13px;font-size:25px;font-variant-numeric:tabular-nums}.bar-track{width:203px;height:17px;background:#344439;position:relative}.bar{height:17px;background:#d9ff9a;min-width:0}.bar.second{background:#86b8a2}.bar-line span{white-space:nowrap;width:63px}.chart-foot{position:absolute;left:28px;right:28px;bottom:25px;font-size:22px;line-height:1.4;color:#cbd5c5}.chart-foot strong{font-weight:500;color:#eaffc9}.stats{position:absolute;left:32px;right:32px;top:569px;display:flex;gap:51px}.stats div{min-width:169px}.stats b{display:block;font-size:88px;font-weight:450;letter-spacing:-5px;line-height:1.1}.stats span{font-size:24px;display:block;margin-top:10px;letter-spacing:-.7px}.ai-frame{position:absolute;left:28px;top:65px;width:600px;height:337.5px;margin:0}.ai-frame img{width:100%;height:100%}.timeline-title{position:absolute;left:28px;top:436px;font-size:24px}.timeline{position:absolute;left:28px;right:28px;top:485px;height:56px;display:flex}.segment{border:0;border-right:1px solid #18241f;padding:0;min-width:1px;border-radius:0}.segment:hover,.segment:focus-visible{outline:3px solid white;z-index:2}.wait{background:#7d8b7d}.stir{background:#dbff9c}.add{background:#96c9b3}.uncertain{background:#f2c978}.timeline-axis{position:absolute;left:28px;right:28px;top:551px;display:flex;justify-content:space-between;font-size:20px;color:#cbd7c2}.timeline-legend{position:absolute;left:28px;right:28px;top:594px;display:flex;gap:22px;font-size:20px;color:#d7e1d1}.timeline-legend span:before{content:'';display:inline-block;width:12px;height:12px;margin-right:8px;background:#7d8b7d}.timeline-legend .stir-key:before{background:#dbff9c}.timeline-legend .add-key:before{background:#96c9b3}.timeline-legend .uncertain-key:before{background:#f2c978}#segment-detail{position:absolute;left:28px;right:28px;top:637px;font-size:26px;line-height:1.3;font-variant-numeric:tabular-nums;color:#f6ffe7}#segment-detail strong{font-weight:500}.ai-foot{position:absolute;left:28px;right:28px;bottom:22px;font-size:19px;color:#c3cec0;line-height:1.32}.notes{position:absolute;left:96px;right:96px;bottom:91px;max-height:600px;overflow:auto;background:#f4ffd9;color:#132314;border:2px solid #17291b;padding:34px;font-size:27px;line-height:1.55;z-index:9;box-shadow:0 15px 45px #0008}.notes a{color:#195d35}#toolbar{position:fixed;bottom:7px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:17px;color:#d6e5cc;background:#102018e8;padding:6px 15px;border-radius:3px;font-size:13px;z-index:20;opacity:.85}#toolbar button{background:none;border:0;color:inherit;padding:2px 7px;font-size:15px}#toolbar select{background:#13251b;border:0;color:inherit;max-width:240px;font-size:13px}#toolbar span{font-variant-numeric:tabular-nums}#toolbar button:hover{color:white}body.capture #toolbar{display:none}body.capture #stage{transform:none!important;left:0!important;top:0!important}@media print{html,body{height:auto;overflow:visible}#viewport{height:auto}#stage{position:static;transform:none!important;width:1600px;height:auto;overflow:visible;background:#17231e}#backdrop{display:none}.slide{position:relative;display:block;height:900px;break-after:page}.notes,#toolbar{display:none!important}}@page{size:1600px 900px;margin:0}
'''
CSS += '.stats b.review-status{font-size:64px;line-height:96.8px;letter-spacing:-3px}'
JS = r'''
const slides=[...document.querySelectorAll('.slide')],menu=document.querySelector('#slide-menu');let current=0;
slides.forEach((s,i)=>menu.add(new Option(String(i+1).padStart(2,'0')+'  '+s.dataset.title,String(i))));
function fit(){const s=Math.min(innerWidth/1600,innerHeight/900),stage=document.querySelector('#stage');stage.style.transform=`scale(${s})`;stage.style.left=`${(innerWidth-1600*s)/2}px`;stage.style.top=`${(innerHeight-900*s)/2}px`;}
function showSlide(n){current=Math.min(slides.length-1,Math.max(0,n));slides.forEach((s,i)=>s.classList.toggle('active',i===current));menu.value=String(current);document.querySelector('#counter').textContent=`${String(current+1).padStart(2,'0')} / ${String(slides.length).padStart(2,'0')}`;history.replaceState(null,'','#'+(current+1));}
window.showSlide=showSlide;window.addEventListener('resize',fit);menu.addEventListener('change',()=>showSlide(+menu.value));document.querySelector('#prev').onclick=()=>showSlide(current-1);document.querySelector('#next').onclick=()=>showSlide(current+1);
function toggleNotes(){const n=slides[current].querySelector('.notes');n.hidden=!n.hidden;}document.querySelector('#source-toggle').onclick=toggleNotes;
document.querySelector('#fullscreen').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
document.addEventListener('keydown',e=>{if(e.target.tagName==='SELECT')return;if(['ArrowRight','PageDown',' '].includes(e.key)){e.preventDefault();showSlide(current+1)}else if(['ArrowLeft','PageUp'].includes(e.key)){e.preventDefault();showSlide(current-1)}else if(e.key==='Home')showSlide(0);else if(e.key==='End')showSlide(slides.length-1);else if(e.key.toLowerCase()==='n')toggleNotes();else if(e.key.toLowerCase()==='f')document.querySelector('#fullscreen').click();});
document.querySelectorAll('[data-segment]').forEach(b=>b.onclick=()=>{const s=AI_SEGMENTS[+b.dataset.segment];document.querySelector('#segment-detail').replaceChildren();const detail=document.querySelector('#segment-detail');detail.append(document.createTextNode(`${s.start_s.toFixed(1)}–${s.end_s.toFixed(1)}s`),document.createElement('br'));const label=document.createElement('strong');label.textContent='AI 초안: '+s.label+(s.uncertain?' / 불확실':'');detail.append(label);});
fit();showSlide(Math.max(0,(parseInt(location.hash.slice(1))||1)-1));if(new URLSearchParams(location.search).has('capture'))document.body.classList.add('capture');
'''
page = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>조리 영상 방법론 / HSV와 팬 ROI / 발표 초안</title><style>'
page += f'@font-face{{font-family:Pretendard;font-style:normal;font-weight:100 900;font-display:block;src:url("{font_uri}") format("woff2");}}' + CSS
page += '</style></head><body><main id="viewport"><div id="stage">' + photo(pilaf,220,cls='',alt='조리 영상 배경').replace('<img ', '<img id="backdrop" ',1)
page += ''.join(slides) + '</div></main><nav id="toolbar" aria-label="발표 탐색"><button id="prev" aria-label="이전 장">이전</button><span id="counter"></span><button id="next" aria-label="다음 장">다음</button><select id="slide-menu" aria-label="장 선택"></select><button id="source-toggle">근거 N</button><button id="fullscreen">전체 화면 F</button></nav>'
page += '<script>const AI_SEGMENTS=' + json.dumps([{k:s[k] for k in ['start_s','end_s','label','uncertain']} for s in draft['ai_segments']],ensure_ascii=False) + ';' + JS + '</script>'
page += '<!-- Pretendard license\n' + font_license.replace('--','- -') + '\n--></body></html>'
page = '\n'.join(line.rstrip() for line in page.splitlines()) + '\n'
(OUT/'index.html').write_text(page,encoding='utf-8')
receipt = {'date':'2026-10-15','slide_count':len(slides),'font':'Pretendard Variable v1.3.9','font_url':font_url,
           'sources':[{ 'path':str(p), 'sha256':hashlib.sha256((ROOT/p).read_bytes()).hexdigest()} for p in [project_path,Path('experiments/frame_sampling/pan_full_hsv/summary.json'),Path('experiments/frame_sampling/pan_full_hsv/FC06/scan.json')]],
           'frames':[{k:v for k,v in f.items() if k not in ['uri','bgr']} for f in frames.values()],
           'illustrative_hsv_distance':distances,'comparison':comparison_values,'new_model_calls':0,
           'excluded':'steak YOLOE experiment','pilaf_full_benchmark_performed':False,
           'ai_source_prompt_version':draft['prompt_version'],'ai_sample_count':len(draft['samples']),
           'human_visual_review':{'status':'complete','source':'explicit user confirmation on 2026-10-15',
                                  'app_review_flags_updated':False}}
(TMP/'source_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'html':str(OUT/'index.html'),'slides':len(slides),'bytes':len(page.encode('utf-8')),'frames':len(frames)},ensure_ascii=False))
