"""검토용 접촉 시트: 영상의 [start, end) 구간을 step초 간격으로 디코딩해 시각을 적어 격자로 붙인다.
사용: python sheet.py VIDEO START END STEP COLS TILE_W OUT.jpg"""
import sys, subprocess
import numpy as np, imageio_ffmpeg
from PIL import Image, ImageDraw

vid, a, b, step, cols, tw, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]
th = int(tw * 9 / 16)
cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-ss', f'{a:.3f}', '-i', vid, '-t', f'{b - a:.3f}',
       '-vf', f'fps=1/{step},scale={tw}:{th}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
raw = subprocess.run(cmd, capture_output=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, th, tw, 3)
rows = (len(fr) + cols - 1) // cols
sheet = Image.new('RGB', (cols * tw, rows * (th + 18)), 'white')
d = ImageDraw.Draw(sheet)
for i, f in enumerate(fr):
    x, y = (i % cols) * tw, (i // cols) * (th + 18)
    sheet.paste(Image.fromarray(f), (x, y + 18))
    t = a + i * step  # fps 필터는 각 step 구간의 첫 프레임 근처를 낸다(근사 시각)
    d.text((x + 4, y + 3), f'{t:.1f}s', fill='black')
sheet.save(out, quality=85)
print(len(fr), 'frames', out)
