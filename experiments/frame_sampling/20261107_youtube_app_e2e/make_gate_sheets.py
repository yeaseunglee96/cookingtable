"""D25 입력 판 만들기(모델 호출 없음). 34편은 D18 Sonnet 관문이 본 판을 그대로 복사하고, 요리 양성 표본 EK100 58편·Breakfast 80편은 같은 규칙(영상 전체에서 12장, 앱 서버 판 그리기)으로 만든다.

python make_gate_sheets.py → <work>/gate_sheets/<id>.jpg, runs/gate_expected.json(id → 정답·묶음)
"""
import json, pathlib, shutil, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app_pipeline as ap  # noqa: E402

ROOT = HERE.parents[3]
W = ROOT / "local-data" / "youtube_e2e_20261107"
OUT = W / "gate_sheets"; OUT.mkdir(exist_ok=True)
EK = ROOT / "local-data" / "ek100_work" / "frames_1fps_448"
BF = ROOT / "local-data" / "breakfast_503" / "work" / "frames_1fps_640"
EK_MAN = ROOT / "local-data" / "ek100_2b_20261107" / "ek_manifest.json"   # 499 브랜치 pod/ek_manifest.json 사본
expected = {}
for r in json.loads((HERE / "runs" / "gate_scores.json").read_text(encoding="utf-8"))["clips"]:
    shutil.copy(W / "runs" / "gate" / r["id"] / "sheet_01.jpg", OUT / f"{r['id']}.jpg")
    expected[r["id"]] = dict(expected=r["expected"], group=r["set"], sonnet=r["kind"])


def make(cid, folder, group):
    files = sorted(folder.glob("*.jpg")); n = len(files)
    ts = [int(n * (k + 0.5) / 12) for k in range(12)]
    with tempfile.TemporaryDirectory() as t:
        s = ap.sheets(ts, [files[x] for x in ts], pathlib.Path(t))
        shutil.copy(s[0], OUT / f"{cid}.jpg")
    expected[cid] = dict(expected="cooking", group=group, sonnet=None)


for v in json.loads(EK_MAN.read_text(encoding="utf-8"))["clips"]:
    make(v, EK / v, "ek100")
for d in sorted(p for p in BF.iterdir() if p.is_dir()):
    make(d.name, d, "breakfast")
(HERE / "runs" / "gate_expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(expected), {g: sum(v["group"] == g for v in expected.values()) for g in {v["group"] for v in expected.values()}})
