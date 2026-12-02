"""Read original labels and build an offline, Pretendard comparison report."""
from pathlib import Path
import base64
import csv
import hashlib
import html
import json
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile

import cv2

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
SOURCE = Path.home() / 'Downloads' / '로보터블_조리영상 정답 라벨 데이터.xlsx'
NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
FONT = ROOT / 'tmp/methodology-html/PretendardVariable.woff2'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def esc(value):
    return html.escape(str(value), quote=True)


def uri(path, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(path.read_bytes()).decode()


def read_company():
    with zipfile.ZipFile(SOURCE) as archive:
        strings = [''.join(x.itertext()) for x in ET.fromstring(archive.read('xl/sharedStrings.xml')).findall('s:si', NS)]
        sheets = ET.fromstring(archive.read('xl/workbook.xml')).findall('s:sheets/s:sheet', NS)
        rels = {x.get('Id'): x.get('Target') for x in ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))}
        data = {}
        for sheet in sheets:
            target = rels[sheet.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')]
            target = target.lstrip('/') if target.startswith('/') else 'xl/' + target
            records = []
            for row in ET.fromstring(archive.read(target)).findall('s:sheetData/s:row', NS):
                cells = {}
                for cell in row.findall('s:c', NS):
                    value = cell.find('s:v', NS)
                    if value is not None:
                        cells[re.sub(r'\d', '', cell.get('r'))] = strings[int(value.text)] if cell.get('t') == 's' else value.text
                if cells.get('A', '').strip() and cells.get('B', '').strip() and cells.get('A') != '시간':
                    records.append({'row': int(row.get('r')), 'time_text': cells['A'].strip(), 'label': cells['B'].strip()})
            data[sheet.get('name')] = records
        return data


def parse_time(value):
    m = re.fullmatch(r'(?:(\d+)분)?(\d+)?초?', value.replace(' ', ''))
    if not m or not any(m.groups()):
        raise ValueError(value)
    return int(m[1] or 0) * 60 + int(m[2] or 0)


def mmss(value):
    value = int(value)
    return f'{value // 60:02d}:{value % 60:02d}'


company = read_company()
manifest = list(csv.DictReader((ROOT / 'Dataset/manifest.csv').open(encoding='utf-8-sig', newline='')))
samples = []
for number, suffix in [(1, 'f52dc07b0853'), (2, '276115a77d94'), (3, 'e65db103d9c6')]:
    item = next(x for x in manifest if x['video_id'].endswith(suffix))
    labels = list(csv.DictReader((ROOT / item['annotation_path']).open(encoding='utf-8-sig', newline='')))
    review = json.loads((ROOT / item['review_path']).read_text(encoding='utf-8'))
    annotation = review['videos'][0]['annotation']
    assert annotation['completed'] and all(s['reviewed'] for s in annotation['segments'])
    assert len(labels) == len(annotation['segments'])
    c = company[f'필라프{number}']
    for segment in c:
        start, end = segment['time_text'].split('~')
        segment['start_s'], segment['end_s'] = parse_time(start), parse_time(end)
    for segment in labels:
        segment['start_s'], segment['end_s'] = float(segment['start_s']), float(segment['end_s'])
    samples.append({'number': number, 'manifest': item, 'company': c, 'ours': labels,
                    'annotation_sha256': sha(ROOT / item['annotation_path']),
                    'review_sha256': sha(ROOT / item['review_path'])})

sample = samples[0]
C, O = sample['company'], sample['ours']
DURATION = float(sample['manifest']['duration_s'])
assert len(C) == 27 and len(O) == 6
assert [(x['start_s'], x['end_s']) for x in C if x['row'] == 15] == [(154, 162)]
assert [(x['start_s'], x['end_s']) for x in C if x['row'] == 16] == [(171, 178)]
assert abs(O[-1]['end_s'] - DURATION) < .001

translations = [
    '팬을 예열하고 기름 넣기', '양파를 넣고 부드러워질 때까지 볶기',
    '고기·버섯 등 재료를 넣고 볶기', '밥·소스를 넣고 함께 볶기',
    '마무리 액체를 넣고 섞기', '초록 잎으로 장식하고 마무리',
]
stage_names = ['팬 준비', '양파 볶기', '재료 볶기', '밥·소스 볶기', '마무리', '장식']
stage_colors = ['#d8dad4', '#d8d3b8', '#c1c9b7', '#9dad9a', '#b8ad91', '#6c8270']
action_colors = {'불': '#5d615b', '예열': '#d8dad4', '투입': '#dd9b78', '저어서': '#8b9c86', '볶기': '#c6cebd', '식히기': '#e3e4de'}


def action_color(label):
    return next((color for key, color in action_colors.items() if key in label), '#b9c1b2')


def frame(t):
    dest = OUT / f'frame-{t:03d}.jpg'
    cap = cv2.VideoCapture(str(ROOT / sample['manifest']['path']))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, image = cap.read()
    cap.release()
    if not ok:
        raise ValueError(f'Missing video frame at {t}')
    image = cv2.resize(image, (960, 540))
    cv2.imwrite(str(dest), image, [cv2.IMWRITE_JPEG_QUALITY, 93])
    return uri(dest, 'image/jpeg')


frames = {t: frame(t) for t in [8, 35, 80, 126, 183, 190, 240, 262, 282]}


def track(segments, kind, start=0, end=DURATION, labels=False, height=64):
    bars = []
    for i, segment in enumerate(segments):
        a, b = max(start, segment['start_s']), min(end, segment['end_s'])
        if b <= a:
            continue
        left, width = (a-start)/(end-start)*100, (b-a)/(end-start)*100
        color = action_color(segment['label']) if kind == 'company' else stage_colors[i]
        text = ''
        if labels:
            if kind == 'ours':
                text = '' if width < 3 else f'{i+1:02d}' if width < 7 else stage_names[i]
            elif width > 10:
                text = '投入' if '投' in segment['label'] else '투입' if '투입' in segment['label'] else '젓기' if '저어서' in segment['label'] else '가열'
        tooltip = f"{mmss(segment['start_s'])}–{mmss(segment['end_s'])} {segment['label']}"
        bars.append(f'<div class="seg" title="{esc(tooltip)}" style="left:{left:.6f}%;width:{width:.6f}%;background:{color}"><span>{text}</span></div>')
    return f'<div class="track {kind}" style="height:{height}px">' + ''.join(bars) + '</div>'


def axis(start=0, end=DURATION, marks=None):
    marks = marks or [0, 60, 120, 180, 240, 285]
    return '<div class="axis">' + ''.join(f'<span style="left:{(t-start)/(end-start)*100:.5f}%">{mmss(t)}</span>' for t in marks) + '</div>'


def masthead(no, section):
    return f'<header><div>ROBOTABLE<br>LABEL COMPARISON</div><div>{section}</div><div>{no} / 03</div></header>'


def foot(left, right='필라프 1 · 04:45'):
    return f'<footer><span>{left}</span><span>{right}</span></footer>'


cards = [
    ('01', '같은 방향', '조리 진행 순서', '팬 준비에서 양파·재료·밥 투입,<br>마무리로 이어지는 큰 흐름은 같다.',
     [('회사', '팬 예열 → 재료 투입 → 볶기'), ('우리', '팬 준비 → 재료별 조리 → 마무리'), ('해석', '같은 영상을 다른 수준으로 설명')]),
    ('02', '다른 단위', '행위와 조리 단계', '회사는 투입·가열·젓기를 나누고,<br>우리는 반복 동작을 한 단계로 묶는다.',
     [('회사', '27개 행위 구간'), ('우리', '6개 조리 단계'), ('예시', '양파 투입·가열·젓기 → 양파 볶기')]),
    ('03', '다른 경계', '시작과 끝의 기준', '같은 재료를 다뤄도 행위 시작과<br>단계 시작의 시점이 다를 수 있다.',
     [('회사', '밥 투입 03:01–03:05'), ('우리', '밥·소스 단계 03:05–04:21'), ('해석', '동일 단위로 맞춘 뒤 경계 비교')]),
    ('04', '확인할 차이', '대상 해석과 공백', '표현 차이 외에 재료 해석이나<br>기록되지 않은 시간도 확인해야 한다.',
     [('대상', '회사 ‘후추’ / 우리 ‘마무리 액체’'), ('공백', '회사 02:42–02:51 미기록'), ('해석', '영상 확인으로 차이의 원인 분리')]),
]
card_html = ''
for n, title, sub, copy, rows in cards:
    card_html += f'<article class="card"><div class="number">{n}</div><h2>{title}</h2><h3>{sub}</h3><p>{copy}</p><dl>' + ''.join(f'<div><dt>{a}</dt><dd>{b}</dd></div>' for a,b in rows) + '</dl></article>'

overview = f'''<section class="sheet overview" id="overview">
{masthead('01', 'OVERVIEW')}
<div class="overview-title"><div class="eyebrow">비교 기준</div><h1>큰 조리 흐름은 비슷하고,<br>구간을 나누는 단위가 다릅니다.</h1><p>필라프 1의 회사 정답 라벨과 우리 개인 검수본 비교</p></div>
<div class="connector"><span>같은 영상, 네 가지 비교 관점</span></div><div class="cards">{card_html}</div>
<div class="overview-bottom"><div><span class="eyebrow">대응 사례의 구간 수</span><div class="counts"><span>필라프 1 <b>27 <small>/</small> 6</b></span><span>필라프 2 <b>25 <small>/</small> 6</b></span><span>필라프 3 <b>60 <small>/</small> 11</b></span></div></div><p>회사 / 우리 순서. 개수는 구간의 세밀함을 보여주며,<br>정확도나 품질 점수를 뜻하지 않습니다.</p></div>
{foot('회사 제공 엑셀 3개 시트 · Dataset의 해당 개인 검수 CSV', '대표 사례: 필라프 1 · 04:45')}
</section>'''


def photo(t, label, sub):
    return f'<figure><div class="photo"><img src="{frames[t]}" alt="필라프 1 실제 영상 {mmss(t)} 프레임"><span>{mmss(t)}</span></div><figcaption><b>{label}</b><span>{sub}</span></figcaption></figure>'


company_rows = [x for x in C if 6 <= x['row'] <= 12]
rows_html = ''.join(f'<div class="raw-row"><span>{mmss(x["start_s"])}–{mmss(x["end_s"])}</span><span>{esc(x["label"])}</span></div>' for x in company_rows)

company_page = f'''<section class="sheet detail" id="company">
{masthead('02', 'COMPANY LABELS')}
<div class="marker"></div><div class="editorial"><div class="eyebrow">회사 제공 라벨</div><h1>투입하고, 가열하고, 젓는 순간을<br>각각의 구간으로 기록합니다.</h1><div class="intro-grid"><span>행위 중심<br>27개 구간</span><p>같은 양파를 조리하는 동안에도 투입·볶기·저어서 볶기를 나눕니다.<br>재료 이름과 동작을 함께 적어, 짧은 행동의 전환을 드러냅니다.<br>아래는 제공받은 ‘필라프1’ 시트를 원래 시간대로 펼친 결과입니다.</p></div></div>
<div class="evidence"><div class="section-top"><span>실제 영상과 제공된 라벨</span><span>필라프 1 · 00:00–04:45</span></div><div class="film">{photo(35, '투입 (양파)', '회사 00:34–00:37 · 프레임 00:35')}{photo(80, '저어서 볶기(양파)', '회사 01:15–01:25 · 프레임 01:20')}{photo(126, '투입 (베이컨+버섯+마늘+새우)', '회사 02:04–02:09 · 프레임 02:06')}</div>
<div class="timeline-heading"><h2>전체 시간축</h2><span>각 색 블록이 엑셀의 한 라벨 행입니다.</span></div>
{track(C, 'company', height=90)}{axis()}
<div class="legend"><span style="--sw:#dd9b78">투입</span><span style="--sw:#8b9c86">저어서 볶기</span><span style="--sw:#c6cebd">볶기</span><span style="--sw:#d8dad4">예열</span><span style="--sw:#5d615b">불 조작</span><span style="--sw:#e3e4de">식히기</span><span class="gap-key">미기록</span></div>
<div class="enlargement"><div class="zoom-copy"><span class="eyebrow">양파 조리 구간 확대</span><h2>한 재료 안에서도<br>행동이 바뀌면 나눕니다.</h2><p>회사 라벨 7개가<br>00:34–02:04에 놓여 있습니다.</p><div class="note">전체 시간축의 사선 영역은<br>원본에 없는 02:42–02:51입니다.</div></div><div class="raw-table"><div class="raw-head"><span>시간</span><span>회사 라벨 원문</span></div>{rows_html}</div></div>
<div class="takeaway"><span>비교할 때 볼 점</span><p>세부 행동 전환을 비교하려면 우리 라벨도 같은 단위로 풀어서 맞춰야 합니다.</p></div></div>
{foot('출처: 회사 제공 엑셀 ‘필라프1’ A2:B28 · 실제 원본 영상 프레임')}
</section>'''

stage_table = ''
for i, (s, ko) in enumerate(zip(O, translations)):
    stage_table += f'<div class="stage-row"><b style="color:{stage_colors[i]}">{i+1:02d}</b><span class="time">{mmss(s["start_s"])}–{mmss(s["end_s"])}</span><div><strong>{ko}</strong><small>{esc(s["label"])}</small></div></div>'

ours_page = f'''<section class="sheet detail" id="ours">
{masthead('03', 'OUR LABELS')}
<div class="marker"></div><div class="editorial"><div class="eyebrow">우리 개인 검수 라벨</div><h1>반복되는 동작을 묶어,<br>하나의 조리 단계로 읽습니다.</h1><div class="intro-grid"><span>조리 단계 중심<br>6개 구간</span><p>AI 관찰과 단계 구성을 거쳐 사람이 검수한 CSV입니다.<br>같은 재료를 조리하는 동안의 투입·대기·젓기를 긴 단계로 묶습니다.<br>필라프 1의 검수자: 장효준. 팀 합의본과는 구분합니다.</p></div></div>
<div class="evidence"><div class="section-top"><span>실제 영상과 검수된 라벨</span><span>회사와 같은 영상 · 같은 시간축</span></div><div class="film">{photo(35, '02 양파를 넣고 볶기', '우리 00:35–02:05 · 프레임 00:35')}{photo(80, '02 같은 단계가 유지됨', '우리 00:35–02:05 · 프레임 01:20')}{photo(126, '03 다른 재료를 넣고 볶기', '우리 02:05–03:05 · 프레임 02:06')}</div>
<div class="timeline-heading"><h2>전체 시간축</h2><span>각 색 블록이 검수 CSV의 한 조리 단계입니다.</span></div>
{track(O, 'ours', labels=True, height=90)}{axis()}
<div class="stage-key">01 팬 준비 <span>02 양파 볶기</span><span>03 재료 볶기</span><span>04 밥·소스 볶기</span><span>05 마무리</span><span>06 장식</span></div>
<div class="stage-list">{stage_table}</div>
<div class="translation-note">한글은 설명용 번역이며 영어는 CSV 원문입니다. 마지막 경계는 원본 285.085초를 04:45로 표시했습니다.</div>
<div class="takeaway"><span>비교할 때 볼 점</span><p>짧은 투입·젓기·불 조작의 차이는 긴 단계 라벨만으로 확인하기 어렵습니다.</p></div></div>
{foot('출처: Dataset 개인 검수 CSV·검수 JSON · 실제 원본 영상 프레임')}
</section>'''

font_uri = uri(FONT, 'font/woff2')
css = '''
*{box-sizing:border-box}html,body{margin:0;padding:0}body{background:#d8d8d4;color:#20231f;font-family:Pretendard,sans-serif;font-weight:420;-webkit-font-smoothing:antialiased}h1,h2,h3,p,dl,dd,figure{margin:0}button{font:inherit}.sheet{position:relative;margin:30px auto;background:#f8f8f4;overflow:hidden}header{position:absolute;top:40px;left:48px;right:48px;display:flex;justify-content:space-between;align-items:flex-start;font-size:13px;line-height:1.15;font-weight:600;letter-spacing:.5px}header>div:nth-child(2){position:absolute;left:50%;transform:translateX(-50%);font-weight:450;color:#73766f}footer{position:absolute;left:48px;right:48px;bottom:30px;display:flex;justify-content:space-between;font-size:14px;color:#73766f;line-height:1.4}.eyebrow{font-size:17px;line-height:1.5;color:#75796f;font-weight:450}.overview{width:1920px;height:1080px}.overview-title{position:absolute;left:72px;top:155px}.overview-title h1{font-size:61px;line-height:1.16;letter-spacing:-2.7px;font-weight:520;margin-top:13px}.overview-title p{font-size:21px;color:#73766f;margin-top:22px}.connector{position:absolute;left:736px;top:184px;width:1112px;height:48px;background:#d5d7d0;font-size:16px;display:flex;justify-content:center;align-items:center}.connector:after{content:'';position:absolute;top:48px;height:110px;border-left:1px solid #b7bbb1}.cards{position:absolute;left:72px;right:72px;top:451px;display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.cards:before{content:'';position:absolute;top:-27px;left:12.5%;right:12.5%;border-top:1px solid #b7bbb1}.card{position:relative;background:#eeeee7;height:389px;padding:24px}.card:before{content:'';position:absolute;left:50%;top:-27px;height:27px;border-left:1px solid #b7bbb1}.number{color:#e76843;font-size:21px;font-weight:500;margin-bottom:9px}.card h2{font-size:33px;font-weight:530;letter-spacing:-1px;line-height:1.15}.card h3{font-size:18px;color:#6c7166;font-weight:430;margin-top:8px}.card p{font-size:19px;line-height:1.6;letter-spacing:-.35px;margin-top:22px}.card dl{position:absolute;left:24px;right:24px;bottom:20px}.card dl>div{display:grid;grid-template-columns:49px 1fr;border-top:1px solid #dbddd3;padding:11px 0;font-size:16px;line-height:1.35;letter-spacing:-.35px}.card dl dt{color:#7e8277}.overview-bottom{position:absolute;left:72px;right:72px;top:896px;display:flex;justify-content:space-between;align-items:center}.counts{display:flex;gap:47px;margin-top:10px}.counts>span{font-size:18px;display:flex;align-items:baseline;gap:14px}.counts b{font-size:30px;line-height:1;font-weight:480;letter-spacing:-.5px}.counts small{font-weight:350;color:#aaa;font-size:23px;padding:0 5px}.overview-bottom p{font-size:17px;color:#777c70;line-height:1.6}.detail{width:1600px;height:1800px}.marker{position:absolute;left:50px;top:169px;width:12px;height:12px;background:#272b24}.editorial{position:absolute;left:443px;right:60px;top:163px}.editorial h1{font-size:59px;font-weight:470;line-height:1.18;letter-spacing:-2.2px;margin-top:14px}.intro-grid{display:grid;grid-template-columns:174px 1fr;gap:28px;margin-top:39px}.intro-grid>span{font-size:18px;line-height:1.6;font-weight:450}.intro-grid p{font-size:18px;line-height:1.65;color:#777b70;letter-spacing:-.2px}.evidence{position:absolute;left:56px;right:56px;top:521px}.section-top{display:flex;justify-content:space-between;font-size:16px;line-height:1.5;color:#757b6d;margin-bottom:16px}.film{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.photo{position:relative;height:273px;overflow:hidden;background:#deded3}.photo img{height:100%;width:100%;object-fit:cover;display:block}.photo>span{position:absolute;left:15px;top:15px;background:#23291edc;color:white;font-size:18px;padding:6px 9px;font-variant-numeric:tabular-nums}figcaption{padding:14px 0 0;display:flex;flex-direction:column;gap:7px}figcaption b{font-weight:480;font-size:20px;letter-spacing:-.25px}figcaption>span{font-size:15px;color:#7b8073}.timeline-heading{display:flex;align-items:baseline;justify-content:space-between;margin-top:39px;margin-bottom:16px}.timeline-heading h2{font-size:24px;font-weight:490;letter-spacing:-.7px}.timeline-heading>span{font-size:16px;color:#7c8173}.track{position:relative;width:100%;background:repeating-linear-gradient(135deg,#f6f6ed 0,#f6f6ed 5px,#d0d2c7 5px,#d0d2c7 7px);overflow:hidden}.seg{position:absolute;top:0;bottom:0;border-right:2px solid #f8f8f4;display:flex;justify-content:center;align-items:center;overflow:hidden;min-width:1px}.seg span{font-size:23px;font-weight:480;white-space:nowrap;letter-spacing:-.6px;color:#283225}.axis{height:37px;position:relative;font-size:16px;font-variant-numeric:tabular-nums;color:#7c8173;margin-top:11px}.axis span{position:absolute;transform:translateX(-50%)}.axis span:first-child{transform:none}.axis span:last-child{transform:translateX(-100%)}.legend{display:flex;gap:28px;font-size:16px;line-height:1.4;color:#697060;margin-top:1px}.legend>span:before{content:'';display:inline-block;width:13px;height:13px;background:var(--sw);margin-right:8px;vertical-align:-1px}.legend .gap-key:before{border:1px solid #bfc3b5;background:repeating-linear-gradient(135deg,#f6f6ed 0,#f6f6ed 3px,#bfc3b5 3px,#bfc3b5 4px)}.enlargement{display:grid;grid-template-columns:480px 1fr;gap:50px;margin-top:53px;padding-top:25px;border-top:1px solid #d0d3c8}.zoom-copy h2{font-size:35px;line-height:1.28;font-weight:460;letter-spacing:-1.2px;margin-top:12px}.zoom-copy p{font-size:20px;color:#737b68;line-height:1.55;margin-top:18px}.note{font-size:16px;color:#888d80;line-height:1.6;margin-top:25px}.raw-head,.raw-row{display:grid;grid-template-columns:210px 1fr;align-items:center}.raw-head{height:35px;color:#909487;font-size:15px}.raw-row{height:43px;border-top:1px solid #dddcd2;font-size:20px}.raw-row>span:first-child{font-variant-numeric:tabular-nums;color:#78806c;font-size:18px}.takeaway{display:flex;gap:47px;align-items:baseline;border-top:1px solid #c9cec0;margin-top:37px;padding-top:20px}.takeaway>span{font-size:17px;color:#7f8773;white-space:nowrap}.takeaway>p{font-size:22px;line-height:1.5;letter-spacing:-.45px;font-weight:450}.stage-key{display:flex;gap:31px;font-size:16px;color:#78816d;margin-top:1px}.stage-list{margin-top:39px;border-top:1px solid #ccd0c3}.stage-row{height:76px;display:grid;grid-template-columns:55px 190px 1fr;gap:12px;align-items:center;border-bottom:1px solid #dedfd5}.stage-row>b{font-size:24px;font-weight:550;filter:brightness(.65)}.stage-row>.time{font-size:18px;color:#7d8572;font-variant-numeric:tabular-nums}.stage-row strong{font-size:22px;font-weight:460;letter-spacing:-.4px}.stage-row small{display:block;font-size:16px;color:#8b9180;margin-top:5px}.translation-note{font-size:14px;color:#95998c;margin-top:14px}#ours .takeaway{margin-top:24px}#ours .stage-row{height:70px}#ours .stage-list{margin-top:27px}.nav{position:fixed;right:24px;bottom:24px;z-index:20;display:flex;gap:8px}.nav button{border:1px solid #a9af9e;background:#f8f8f4;padding:10px 15px;cursor:pointer;color:#525e47}.capture .nav{display:none}body.capture{background:#f8f8f4}body.capture .sheet{margin:0;display:none}body.capture .sheet.active{display:block}@media print{body{background:white}.sheet{margin:0;break-after:page}.nav{display:none}}@page{size:1600px 1800px;margin:0}
'''

script = '''
function showSheet(id){document.querySelectorAll('.sheet').forEach(s=>s.classList.toggle('active',s.id===id));}
const ids=['overview','company','ours'];
document.querySelectorAll('[data-sheet]').forEach(b=>b.onclick=()=>{document.getElementById(b.dataset.sheet).scrollIntoView({behavior:'smooth'});});
document.addEventListener('keydown',e=>{if(e.key==='ArrowRight'||e.key==='ArrowLeft'){let current=ids.indexOf(document.querySelector('.sheet.active')?.id||'overview');showSheet(ids[(current+(e.key==='ArrowRight'?1:2))%3]);document.body.classList.add('capture');}});
'''
page = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>로보터블 라벨링 비교</title><meta name="viewport" content="width=device-width, initial-scale=1"><style>'
page += '@font-face{font-family:Pretendard;font-style:normal;font-weight:100 900;font-display:block;src:url("' + font_uri + '") format("woff2")}'
page += css + '.connector:after{height:192px}' + '</style></head><body>' + overview + company_page + ours_page
page += '<nav class="nav"><button data-sheet="overview">차이 요약</button><button data-sheet="company">회사 라벨</button><button data-sheet="ours">우리 라벨</button></nav><script>' + script + '</script>'
license_text = (ROOT/'presentations/robotable_direction/assets/Pretendard-LICENSE.txt').read_text(encoding='utf-8')
page += '<!-- Pretendard license\n' + license_text.replace('--', '- -') + '\n--></body></html>'
(OUT/'index.html').write_text('\n'.join(line.rstrip() for line in page.split('\n')), encoding='utf-8')

receipt = {
    'date': '2026-10-19', 'font': 'Pretendard Variable v1.3.9',
    'workbook': {'path': str(SOURCE), 'sha256': sha(SOURCE), 'sheets': {k: len(v) for k,v in company.items()}},
    'samples': samples, 'matching_basis': 'Sheet names, clip durations, ordered ingredient events, and inspected local frames; workbook has no video hash.',
    'selected_video': sample['manifest'], 'frames_s': list(frames),
    'company_pilaf1_gap_s': [162, 171],
    'interpretation': 'Descriptive comparison of stored labels, not accuracy scoring. No relabeling or model calls performed.',
    'translation_note': 'Korean explanations translate existing English CSV labels; original labels and intervals are preserved.',
    'sources_unmodified': True,
}
(OUT/'source_receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
print('Built three comparison sheets; company/ours:', [(s['number'], len(s['company']), len(s['ours'])) for s in samples])
