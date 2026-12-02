"""마디 4-3: 4-2 휴대폰 조건 사진(1280x720, JPEG 품질 15)을 긴 변 N으로 줄인 고르기 사진을 만든다. 모델 호출 없음. 정의는 PREREG.md 3절.

python make_min_frames.py <PHONE1280> <DST>
  PHONE1280/<클립>/<초:05d>.jpg : 4-2의 휴대폰 조건 고르기 사진(볼륨 s15p31e109-564-svcinput/frames_svc.tar 의 phone/1280)
  DST/<N>/<클립>/<초:05d>.jpg    : 긴 변 N(448·560·672·784·896)으로 쌍선형(bilinear) 축소 후 JPEG 품질 75
  448은 목록 만들기 사진(4-2 휴대폰 조건의 phone/448)과 만드는 법이 같다(같은 바이트인지 manifest에 적는다).
"""
import hashlib, json, pathlib, sys
from PIL import Image

SRC, DST = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
SIZES, Q = (448, 560, 672, 784, 896), 75   # StepReader.java 426행 BILINEAR, 444행 ImageIO 기본 품질 0.75


def shrink(im, n):
    w, h = im.size
    if w >= h:
        return im.resize((n, round(n * h / w)), Image.BILINEAR)
    return im.resize((round(n * w / h), n), Image.BILINEAR)


for f in sorted(SRC.rglob("*.jpg")):
    big = Image.open(f).convert("RGB")
    assert big.size == (1280, 720), (f, big.size)
    for n in SIZES:
        o = DST / str(n) / f.parent.name / f.name
        o.parent.mkdir(parents=True, exist_ok=True)
        shrink(big, n).save(o, format="JPEG", quality=Q)
man = {}
for n in SIZES:
    fs = sorted((DST / str(n)).rglob("*.jpg"))
    man[str(n)] = dict(n=len(fs), mean_bytes=round(sum(x.stat().st_size for x in fs) / len(fs)), sizes=sorted({Image.open(x).size for x in fs}),
                       sha256_concat=hashlib.sha256(b"".join(x.read_bytes() for x in fs)).hexdigest())
(DST / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
print(json.dumps(man, indent=1))
