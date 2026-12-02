# Build the 둘러보기 feed from the team's human-reviewed Dataset videos:
# small 360p clips + a 1080 px cover photo per video (cut from the ORIGINAL video), steps from labels (merged to <= 7, Korean names).
# usage (repo root): python apps/cooking_app/build_feed.py
# needs: ffmpeg on PATH or FFMPEG=<path>; Pillow (pip install pillow); the original videos listed in Dataset/manifest.csv
# (Git LFS: git lfs pull --include="<path column>" --exclude=""). VIDEO_ROOT=<folder that holds video/> when they sit in another checkout.
import csv, json, os, subprocess, pathlib, sys
try:
    from PIL import Image, ImageFilter, ImageStat
except ImportError:
    sys.exit("Pillow is needed to write the cover JPEGs: pip install pillow")
ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = pathlib.Path(os.environ.get("VIDEO_ROOT", ROOT))
OUT = ROOT / "apps/cooking_app/assets/feed"; OUT.mkdir(parents=True, exist_ok=True)
FF = os.environ.get("FFMPEG", "ffmpeg")
PICK = ["sha256-0756", "sha256-6ab4", "sha256-4dfe", "sha256-a466", "sha256-03c4", "sha256-ae12", "sha256-dcca", "sha256-7146", "sha256-e65d"]
# Videos allowed in the public web build (https://k15e109.p.ssafy.io/app/): only the Robotable company videos
# given to the team for experiments (user decision 2026-10-27, S15P31E109-252). YouTube-sourced videos and
# videos with an unconfirmed source stay in the phone/internal build (feed.ts) only.
PUBLIC = ["sha256-0756", "sha256-4dfe", "sha256-ae12", "sha256-e65d"]
NAME = {"전분입힌닭고기볶음": "닭고기 볶음", "계란채소치즈볶음": "계란 채소 치즈볶음", "필라프_3": "필라프", "청경채볶음": "청경채 볶음", "김치우동": "김치 우동"}
KO = {
 "Empty pan on stove": "빈 팬 올리기", "Empty pan on stovetop": "빈 팬 올리기", "Turning on stove": "불 켜기", "Turning off stove": "불 끄기",
 "Heating pan": "팬 달구기", "Preheating pan": "팬 달구기", "Heating the wok": "웍 달구기", "Heating the oiled wok": "기름 두른 웍 달구기",
 "Prepare and coat the wok": "웍에 기름 코팅하기", "Adding oil": "기름 두르기", "Heating oil": "기름 데우기", "Adjusting heat": "불 조절하기",
 "Adding garlic": "마늘 넣기", "stir-frying garlic": "마늘 볶기", "Adding onions": "양파 넣기", "Cooking onions": "양파 볶기",
 "Adding onions and Cooking": "양파 넣고 볶기", "Cooking onions and garlic": "양파·마늘 볶기", "Adding meat": "고기 넣기",
 "Adding marinated beef": "양념한 소고기 넣기", "Cooking beef and vegetables": "소고기·채소 볶기", "Cooking meat and vegetables": "고기·채소 볶기",
 "Cook the chicken": "닭고기 익히기", "Stir-fry the chicken": "닭고기 볶기", "Cook the minced meat": "다진 고기 볶기",
 "Set aside the cooked meat and drain": "익힌 고기 덜어 두기", "Drain the mixture in a strainer": "체에 밭쳐 기름 빼기",
 "Add the chopped meat and combine": "다진 고기 넣고 섞기", "Add grilled and chopped pork ingredients and stir-fry": "구운 돼지고기 넣고 볶기",
 "Adding bacon, Adding garlic": "베이컨·마늘 넣기", "Adding bacon, mushrooms, garlics and shrimp": "베이컨·버섯·마늘·새우 넣기",
 "Adding garlic, shrimp, and bacon": "마늘·새우·베이컨 넣기", "Cooking bacon and vegetables": "베이컨·채소 볶기",
 "Cooking bacon, mushrooms, garlics and shrimps": "베이컨·버섯·새우 볶기", "Cooking onions, mushrooms, and bacon": "양파·버섯·베이컨 볶기",
 "Adding ham and mushrooms": "햄·버섯 넣기", "Adding mushrooms": "버섯 넣기", "Adding enoki mushrooms": "팽이버섯 넣기",
 "Adding fish cake, enoki mushrooms, and green onions": "어묵·팽이버섯·대파 넣기", "Adding kimchi and onions": "김치·양파 넣기",
 "Cooking kimchi and onions": "김치·양파 볶기", "Adding udon noodles": "우동면 넣기", "Cooking udon in broth": "국물에 우동 끓이기",
 "Adding water": "물 붓기", "Adding vegetables": "채소 넣기", "Cooking vegetables": "채소 볶기", "Adding greens": "채소 잎 넣기",
 "Add scallions": "파 넣기", "Add peppercorns": "후추 넣기", "Adding red pepper flakes": "고춧가루 넣기", "Adding sesame seeds": "깨 뿌리기",
 "Adding bok choy": "청경채 넣기", "Cooking bok choy": "청경채 볶기", "Stir-frying bok choy": "청경채 볶기", "Stirring bok choy": "청경채 뒤적이기",
 "Transferring bok choy to a serving plate": "접시에 담기", "Adding egg": "달걀 넣기", "Adding eggs": "달걀 넣기", "Cooking egg": "달걀 익히기",
 "Cooking eggs": "달걀 익히기", "Add egg and scramble": "달걀 스크램블", "Prepare the wok and scramble the eggs": "달걀 스크램블",
 "Cooking eggs and vegetables": "달걀·채소 볶기", "Cooking vegetables and eggs": "채소·달걀 볶기", "Add vegetables and stir-fry with the egg": "채소 넣고 달걀과 볶기",
 "Cooking vegetables, eggs, and cheese": "채소·달걀·치즈 볶기", "Adding cheese": "치즈 넣기", "Adding parmesan cheese": "파르메산 치즈 넣기",
 "Adding milk": "우유 붓기", "Adding pasta": "파스타 면 넣기", "Cooking pasta": "면 볶기", "Cooking spaghetti": "스파게티 익히기",
 "Cooking pasta in sauce": "소스에 면 졸이기", "Cooking pasta with sauce": "소스와 면 섞기", "Adding sauce": "소스 넣기", "Cooking sauce": "소스 끓이기",
 "Adding the dark sauce": "노두유 넣기", "Adding seasoning": "양념 넣기", "Adding rice": "밥 넣기", "Adding the rice": "밥 넣기",
 "Add rice and stir-fry": "밥 넣고 볶기", "Add rice and stir-fry with the mixture": "밥 넣고 재료와 볶기", "Cooking rice": "쌀 익히기",
 "Pressing rice": "밥 눌러 펴기", "Season and stir-fry the rice": "간하고 밥 볶기", "add soy sauce and stir-fry the rice": "간장 넣고 밥 볶기",
 "add chopped mixture and stir-fry the rice wtih the mixture": "다진 재료 넣고 밥 볶기", "Season the rice and finish with greens": "간하고 채소로 마무리",
 "Add shrimp and greens and finish the rice": "새우·채소 넣고 마무리", "Serve the fried rice": "볶음밥 담기", "Add chopped ingredients": "썬 재료 넣기",
 "Cook the chopped mixture": "썬 재료 볶기", "Adding ingredients": "재료 넣기", "Cooking ingredients": "재료 볶기", "Mixing ingredients": "재료 섞기",
 "String ingredients and Cooking fried rice": "재료 섞으며 볶음밥 볶기", "Leaving to cook": "그대로 익히기", "Tilting the wok": "웍 기울여 섞기",
 "Clear the wok": "웍 비우기", "Clear the wok and finish cooking": "웍 비우고 마무리",
}
def merge(segs, n=7):
    segs = [dict(s) for s in segs]
    while len(segs) > n:
        i = min(range(len(segs)), key=lambda k: segs[k]["end"] - segs[k]["start"])
        j = i - 1 if i == len(segs) - 1 or (i > 0 and segs[i-1]["end"]-segs[i-1]["start"] < segs[i+1]["end"]-segs[i+1]["start"]) else i + 1
        a, b = sorted((i, j)); A, B = segs[a], segs[b]
        lab = A["label"] if A["end"]-A["start"] >= B["end"]-B["start"] else B["label"]
        segs[a:b+1] = [{"start": A["start"], "end": B["end"], "label": lab}]
    return segs

# Covers are cut from the ORIGINAL video (S15P31E109-764). The first version took one 240 px square from the 360p clip, which the
# featured card on 둘러보기 (2:1) then stretched across the whole width: very blurry.
COVER_W, COVER_H = 1080, 608        # 16:9 like the sources: the 2:1 featured card shows 89% of its height and the 120x92 list tile
                                    # 73% of its width from this one picture (resizeMode cover), so nothing is cropped twice
COVER_QUALITY, COVER_MAX = 85, 150_000  # progressive JPEG; quality steps down by 3 only when a frame is heavier than ~150 KB
NEAR, STEP = 0.5, 0.1               # cover = the sharpest frame (variance of the Laplacian) within +-0.5 s of the step time, never a motion-blurred one
# Where the dish sits when the picture is narrower than 16:9 (a vertical video, or one inside black side bars): 0 = top, 1 = bottom.
# Anything not listed is centred.
FOCUS = {"07562391": 0.56, "6ab41cfc": 0.65}

def frames(src, start, vf, w, h, count, pix):
    """`count` frames from `start` s through the ffmpeg filter `vf`, as raw w*h bytes each (gray or rgb24)."""
    size = w * h * (3 if pix == "rgb24" else 1)
    data = subprocess.run([FF, "-v", "error", "-ss", "%.3f" % max(start, 0), "-i", str(src), "-vf", vf, "-frames:v", str(count),
                           "-f", "rawvideo", "-pix_fmt", pix, "-"], check=True, capture_output=True).stdout
    return [data[i * size:(i + 1) * size] for i in range(len(data) // size)]

def picture_box(src, w, h, times):
    """The part of the frame that is not black bars (x0, y0, x1, y1). A column or row belongs to the picture when any pixel in it,
    in any of the sampled moments, is brighter than 40/255, so a dark scene alone does not shrink the box."""
    cols, rows = [0] * w, [0] * h
    for tm in times:
        for g in frames(src, tm, "scale=%d:%d" % (w, h), w, h, 1, "gray"):
            cols = [max(a, max(g[x::w])) for x, a in enumerate(cols)]
            rows = [max(a, max(g[y * w:(y + 1) * w])) for y, a in enumerate(rows)]
    xs, ys = [x for x, m in enumerate(cols) if m > 40], [y for y, m in enumerate(rows) if m > 40]
    if len(xs) < w / 4 or len(ys) < h / 4: return 0, 0, w, h    # nearly all dark: do not guess, keep the whole frame
    return xs[0], ys[0], xs[-1] + 1, ys[-1] + 1

def cover_window(box, w, h, focus):
    """The biggest 16:9 window inside the picture (4 px in from detected bars, which are smeared by compression). A picture
    narrower than 16:9 keeps its full width and is cut top and bottom around `focus`."""
    x0, y0, x1, y1 = box
    x0 += 4 if x0 else 0; y0 += 4 if y0 else 0; x1 -= 4 if x1 < w else 0; y1 -= 4 if y1 < h else 0
    pw, ph = x1 - x0, y1 - y0
    if pw * 9 >= ph * 16:               # 16:9 or wider: keep the full height, cut the sides evenly
        cw, ch = round(ph * 16 / 9), ph
        cx, cy = x0 + (pw - cw) // 2, y0
    else:
        cw, ch = pw, round(pw * 9 / 16)
        cx, cy = x0, round(min(max(y0 + focus * ph - ch / 2, y0), y1 - ch))
    return cx - cx % 2, cy - cy % 2, cw - cw % 2, ch - ch % 2

def sharpness(img):
    """Variance of the Laplacian of the grayscale picture, the usual focus measure: higher is sharper."""
    return ImageStat.Stat(img.convert("L").filter(ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), 2, 128))).var[0]

def make_cover(src, w, h, dur, t, focus, jpg):
    """Write the cover JPEG for the moment `t` of the original `src`; returns (picture box, JPEG quality, time of the chosen frame)."""
    box = picture_box(src, w, h, [t] + [dur * f for f in (0.15, 0.4, 0.65, 0.9)])
    x, y, cw, ch = cover_window(box, w, h, focus)
    # HD sources are BT.709 / limited range, but several carry no colour tags and ffmpeg would then guess BT.601 (colours off by a few levels)
    vf = "crop=%d:%d:%d:%d,scale=%d:%d:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv,format=rgb24,fps=%d" % (
        cw, ch, x, y, COVER_W, COVER_H, round(1 / STEP))
    cand = [Image.frombytes("RGB", (COVER_W, COVER_H), f) for f in frames(src, t - NEAR, vf, COVER_W, COVER_H, round(2 * NEAR / STEP) + 1, "rgb24")]
    if not cand: sys.exit("no frame near %.1f s in %s" % (t, src))
    i = max(range(len(cand)), key=lambda k: sharpness(cand[k]))
    for q in range(COVER_QUALITY, 69, -3):
        cand[i].save(jpg, "JPEG", quality=q, optimize=True, progressive=True, subsampling="4:2:0")
        if jpg.stat().st_size <= COVER_MAX: break
    return box, q, max(t - NEAR, 0) + i * STEP

feed = []
for r in csv.DictReader(open(ROOT/"Dataset/manifest.csv", encoding="utf8")):
    if not any(r["video_id"].startswith(p) for p in PICK): continue
    raw = [{"start": float(x["start_s"]), "end": float(x["end_s"]), "label": x["label"]} for x in csv.DictReader(open(ROOT/r["annotation_path"], encoding="utf-8-sig"))]
    steps = merge(raw)
    # neighbouring steps that translate to the same name become one
    out = []
    for s in steps:
        k = KO.get(s["label"]) or sys.exit("no ko: " + s["label"])
        if out and out[-1]["label"] == k: out[-1]["end"] = s["end"]; continue
        out.append({"label": k, "start": round(s["start"], 1), "end": round(s["end"], 1)})
    vid = r["video_id"].split("-")[1][:8]
    mp4, jpg = OUT/f"{vid}.mp4", OUT/f"{vid}.jpg"
    portrait = int(r["height"]) > int(r["width"])
    scale = "scale=360:-2" if portrait else "scale=-2:360"
    orig = SRC / r["path"]
    if not orig.is_file() or orig.stat().st_size < 1024:    # missing, or still the small Git LFS pointer text
        sys.exit("original video is not here (git lfs pull --include=\"%s\" --exclude=\"\"; VIDEO_ROOT if it is in another checkout): %s" % (r["path"], orig))
    if not mp4.exists():
        subprocess.run([FF, "-v", "error", "-y", "-i", str(orig), "-vf", scale + ",fps=24", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "31",
                        "-g", "24", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], check=True)
    last = out[-1]; t = (last["start"] + last["end"]) / 2
    box, q, at = make_cover(orig, int(r["width"]), int(r["height"]), float(r["duration_s"]), t, FOCUS.get(vid, 0.5), jpg)
    # source whose picture fills less than 90% of the frame (a vertical video inside black side bars): its cover is cut from that
    # small picture and upscaled, so it is softer; the featured card on 둘러보기 skips these (S15P31E109-378, -764)
    letterbox = (box[2] - box[0]) * (box[3] - box[1]) < 0.9 * int(r["width"]) * int(r["height"])
    feed.append({"key": "f" + vid, "letterbox": letterbox, "dish": NAME.get(r["dish"], r["dish"]), "by": r["path"].split("/")[1][3:], "duration": round(float(r["duration_s"])),
                 "vid": vid, "portrait": portrait, "public": any(r["video_id"].startswith(p) for p in PUBLIC), "steps": out})
    print(vid, r["dish"], len(raw), "->", len(out), mp4.stat().st_size // 1000, "KB; cover %dx%d %d KB q%d from %.1f s (step time %.1f), picture %s%s"
          % (COVER_W, COVER_H, jpg.stat().st_size // 1000, q, at, t, box, " letterbox" if letterbox else ""), flush=True)
def write(path, cards, note):
    lines = ["// 둘러보기 feed: " + note + " (360p clips and 1080 px covers in assets/feed), steps from reviewed labels merged to <= 7.",
             "// Generated by build_feed.py; rebuild instead of editing by hand.", 'import type { Card } from "./types";', "", "export const FEED: Card[] = ["]
    for c in cards:
        steps = ", ".join("{ label: %s, start: %s, end: %s }" % (json.dumps(x["label"], ensure_ascii=False), x["start"], x["end"]) for x in c["steps"])
        # the whole template is parenthesised: `%` binds tighter than `+`, so without it only the last piece was formatted and the script died here (S15P31E109-378 version)
        lines.append(('  { key: %s, dish: %s, by: %s, duration: %d, portrait: %s,' + (" letterbox: true," if c["letterbox"] else "") + '\n    video: require("../../assets/feed/%s.mp4"), cover: require("../../assets/feed/%s.jpg"),\n    steps: [%s] },')
                     % (json.dumps(c["key"]), json.dumps(c["dish"], ensure_ascii=False), json.dumps(c["by"], ensure_ascii=False), c["duration"], "true" if c["portrait"] else "false", c["vid"], c["vid"], steps))
    lines.append("];")
    (ROOT / path).write_bytes(("\n".join(lines) + "\n").encode("utf8"))

# phones / Expo Go (internal test): every picked video. Web build: only PUBLIC ones, so other files are never bundled.
write("apps/cooking_app/src/lib/feed.ts", feed, "the team's human-reviewed Dataset videos for phones and internal tests")
# on the public site the source is the company, not the teammate whose folder holds the file
write("apps/cooking_app/src/lib/feed.web.ts", [{**c, "by": "로보터블 제공"} for c in feed if c["public"]], "public web build — Robotable company videos only, no YouTube sources")
