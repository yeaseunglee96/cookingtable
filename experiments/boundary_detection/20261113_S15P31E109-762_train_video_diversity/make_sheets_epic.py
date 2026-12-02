"""마디 6-1: EPIC-KITCHENS 1인칭 40클립의 묶음 사진(12장, 4열 x 3행)을 만든다. 모델 호출 없음.
볼륨 s15p31e109-726-27b-distill-fp/train_data.tar에는 영상이 없고, 마디 4-19가 만든 앱 조건 묶음 사진(3초 간격, 한 장에 4x3칸, 칸 448x252)만 있다.
어긋남 0(o0)의 칸들 가운데 make_sheets.py와 같은 시각 규칙(길이 x (i+0.5)/12)에 가장 가까운 칸 12개를 잘라 같은 꼴로 붙인다.
python make_sheets_epic.py <manifest_fp.json> <o0 묶음 사진을 푼 sheets 폴더> <출력 폴더>
"""
import json, pathlib, sys
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from make_sheets import tile, sheet, times  # noqa: E402  (같은 칸 크기·글자)

man = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))["clips"]
src, out = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
for k, c in man.items():
    p = out / f"{k}.jpg"
    if p.exists():
        continue
    ts = c["offsets"]["0"]["times"]
    tiles = []
    for t in times(c["seconds"]):
        j = min(range(len(ts)), key=lambda i: abs(ts[i] - t))
        sh = Image.open(src / f"{k}_o0" / f"{j // 12}.jpg"); w, h = sh.width // 4, sh.height // 3
        x, y = (j % 12) % 4, (j % 12) // 4
        tiles.append(tile(sh.crop((x * w, y * h, (x + 1) * w, (y + 1) * h)), ts[j]))
    sheet(tiles).save(p, quality=85)
    print(k, "만듦")
