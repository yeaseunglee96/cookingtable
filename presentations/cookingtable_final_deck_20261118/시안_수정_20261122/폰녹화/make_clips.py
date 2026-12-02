"""폰 녹화(1248x1972 커버 화면)에서 덱용 클립을 자른다.
구간: (파일, 시작초, 끝초, 배속). 위 상태 표시줄 104px를 잘라 내고 폭 720, H.264 CRF 18, 30fps, 무음."""
import subprocess, os, sys
REC = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('app') else r'rec'
OUT = r'../../assets/video/app'
os.makedirs(OUT, exist_ok=True)
CLIPS = {
    # 13장: 홈 / 이름 확인 / AI가 나눈 단계
    'app13_home':   [('r02', 0.3, 6.0, 1)],
    'app13_name':   [('r02', 24.5, 29.5, 1)],
    'app13_steps':  [('r03', 1.0, 10.0, 1)],
    # 14장: 손잡이를 끌어 경계 옮기기(지나치게 → 되돌려 0:11.5) → 완료 → "1단계를 고쳤어요"
    'app14_fix':    [('r04', 1.5, 5.0, 1), ('r04', 20.5, 24.0, 1), ('r04', 31.8, 37.5, 1)],
    # 15장: 레시피 카드 / 블로그 글 회전 카드 / 숏폼 회전 카드
    'app15_card':   [('r05', 14.5, 21.0, 1)],
    'app15_blog':   [('r05', 44.0, 54.0, 1)],
    'app15_short':  [('r05', 78.0, 86.0, 1)],
    # 9장 소비자용 앱: 홈 → 이름 확인 → 업로드(10배) → AI 분석(8배) → 완료 → 결과 (영상 고르기 창은 개인 썸네일이라 뺌)
    'app09_flow':   [('r02', 0.3, 6.0, 1), ('r02', 24.5, 28.0, 1), ('r02', 40.0, 97.0, 10), ('r02', 97.0, 129.0, 8),
                     ('r02', 129.0, 135.0, 1), ('r02', 149.0, 154.0, 1)],
}
def build(name, segs):
    args = ['ffmpeg', '-v', 'error', '-y']
    for f, a, b, sp in segs:
        args += ['-i', os.path.join(REC, f + '.mp4')]
    fl = ''
    for i, (f, a, b, sp) in enumerate(segs):
        fl += f'[{i}:v]fps=30,trim=start={a}:end={b},setpts=(PTS-STARTPTS)/{sp},fps=30,{CROP.get(name, "crop=1248:1868:0:104,scale=720:-2")},setsar=1[v{i}];'
    fl += ''.join(f'[v{i}]' for i in range(len(segs))) + f'concat=n={len(segs)}:v=1:a=0[o]'
    out = os.path.join(OUT, name + '.mp4')
    args += ['-filter_complex', fl, '-map', '[o]', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', out]
    subprocess.run(args, check=True)
    d = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size', '-of', 'csv=p=0', out], capture_output=True, text=True).stdout.strip()
    print(name, d)
ONLY = [a for a in sys.argv[1:] if a.startswith('app')]
CROP = {'app14_zoom': 'crop=1188:390:30:1440,scale=980:-2', 'app13_zoom': 'crop=1150:660:50:840,scale=520:-2', 'app15_zoom': 'crop=1140:760:54:1100,scale=500:-2'}
CLIPS['app14_zoom'] = [('r04', 1.5, 5.0, 1), ('r04', 20.5, 24.0, 1)]
CLIPS['app13_zoom'] = [('r03', 3.5, 10.0, 1)]
CLIPS['app15_zoom'] = [('r05', 14.5, 17.2, 1)]
for k, v in CLIPS.items():
    if ONLY and k not in ONLY: continue
    build(k, v)
