"""마디 4-2: 서비스가 보내는 사진 조건으로 구간 대표 사진을 다시 만든다. 모델 호출 없음. 정의는 PREREG.md 3절.

python make_service_frames.py <SRC> <DST>
  SRC/<폭>/<클립>/<초:05d>.jpg : 마디 1-다-3이 쓴 구간 대표 사진(폭 448·896·1280, 볼륨 s15p31e109-524-ingr/frames5.tar).
                                 1280은 원본 영상 장면(1280x720)을 JPEG 품질 90으로 저장한 것이고, 448·896은 같은 장면을 줄인 것이다.
  DST/<조건>/<폭>/<클립>/<초:05d>.jpg : 조건별 사진. 포드의 read_vllm.py가 frames/<폭>/... 로 읽는다.
    base  : 448(목록) = SRC 448 그대로, 896(고르기) = SRC 896 그대로            -> 1-다-3과 같은 입력(기준선)
    web   : 480(고르기) = SRC 1280을 가로 480으로 줄여 JPEG 품질 75
            448(목록)   = 위 480 사진을 가로 448로 줄여 JPEG 품질 75
    phone : 1280(고르기) = SRC 1280을 크기 그대로 JPEG 품질 15로 다시 저장
            448(목록)    = 위 1280 사진을 가로 448로 줄여 JPEG 품질 75
  줄이기는 쌍선형(bilinear). 목록 사진의 448·품질 75는 서비스 서버가 받은 사진을 줄여 다시 저장하는 방식
  (StepReader.java 69행 TILE_W=448, 426행 BILINEAR, 444행 ImageIO 기본 품질 0.75)을 따른 것이다.
DST/manifest.json 에 조건·폭별 사진 수, 평균 바이트, 크기를 적는다.
"""
import hashlib, json, pathlib, sys
from PIL import Image

SRC, DST = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
WEB_W, WEB_Q = 480, 75        # media.ts 57~58행: canvas 가로 480, toDataURL("image/jpeg", 0.75)
PHONE_Q = 15                  # readserve.ts 54행 quality 0.15 -> expo-video-thumbnails Android (quality*100).toInt() = 15
LIST_W, LIST_Q = 448, 75      # StepReader.java 69·426·444행


def shrink(im, w):
    return im.resize((w, round(w * im.height / im.width)), Image.BILINEAR)


def save(im, p, q):
    p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p, format="JPEG", quality=q)


clips = sorted(d.name for d in (SRC / "1280").iterdir() if d.is_dir())
man = {}
for c in clips:
    for f in sorted((SRC / "1280" / c).glob("*.jpg")):
        big = Image.open(f).convert("RGB")
        assert big.size == (1280, 720), (f, big.size)
        # base: 그대로 복사(바이트 동일)
        for w in (448, 896):
            o = DST / "base" / str(w) / c / f.name; o.parent.mkdir(parents=True, exist_ok=True)
            o.write_bytes((SRC / str(w) / c / f.name).read_bytes())
        # web
        p = DST / "web" / str(WEB_W) / c / f.name
        save(shrink(big, WEB_W), p, WEB_Q)
        save(shrink(Image.open(p).convert("RGB"), LIST_W), DST / "web" / str(LIST_W) / c / f.name, LIST_Q)
        # phone
        p = DST / "phone" / "1280" / c / f.name
        save(big, p, PHONE_Q)
        save(shrink(Image.open(p).convert("RGB"), LIST_W), DST / "phone" / str(LIST_W) / c / f.name, LIST_Q)

for cond in ("base", "web", "phone"):
    for wd in sorted((DST / cond).iterdir()):
        fs = sorted(wd.rglob("*.jpg"))
        sizes = {Image.open(x).size for x in fs}
        h = hashlib.sha256(b"".join(x.read_bytes() for x in fs)).hexdigest()
        man[f"{cond}/{wd.name}"] = dict(n=len(fs), mean_bytes=round(sum(x.stat().st_size for x in fs) / len(fs)), sizes=sorted(sizes), sha256_concat=h)
(DST / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
print(json.dumps(man, indent=1))
