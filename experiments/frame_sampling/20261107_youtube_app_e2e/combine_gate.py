"""D18 제안 경로 조합(호출 없음): 관문(Sonnet 판 1장) → cooking이면 2B 판독 + Sonnet 묶기·이름 + 앱 판정(R1 v2·R2), 아니면 '요리 아님'.
python combine_gate.py  → runs/gate_path_scores.json, 표 출력. 시간은 관문과 2B 판독을 동시에 돌린다고 보고 max(관문, 2B) + 묶기 + 이름."""
import json, pathlib, statistics as st
from collections import Counter
HERE = pathlib.Path(__file__).resolve().parent
g = {r["id"]: r for r in json.loads((HERE / "runs" / "gate_scores.json").read_text(encoding="utf-8"))["clips"]}
sc = json.loads((HERE / "runs" / "run3_scores.json").read_text(encoding="utf-8"))
W = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/youtube_e2e_20261107/runs")
WANT = {"yt_cook": "steps", "company": "steps", "yt_eat": "not_cooking", "synthetic": "not_cooking"}
DIRS = {"2B_base_orig": ["b_base_mapped", "b3_base_orig"], "2B_lora_orig": ["b_lora_mapped", "b3_lora_orig"], "2B_ekt1_orig": ["b3_ekt1_orig"], "2B_ekt5_orig": ["b3_ekt5_orig"], "2B_lora640_orig": ["b3_lora640_orig"], "2B_t4640_orig": ["b3_t4640_orig"], "2B_b2640_orig": ["b3_b2640_orig"], "2B_lorafp8_orig": ["b3_lorafp8_orig"], "2B_lorabf16_orig": ["b3_lorabf16_orig"]}
out = {}
for path, dirs in DIRS.items():
    clips = sc[path]["clips"]; rows = {}; times = []; luna = Counter()
    for cid, c in clips.items():
        gk = g[cid]["kind"]
        kind = "not_cooking" if gk != "cooking" else ("steps" if c["proposed"] == "steps" or (c["proposed"] == "not_cooking" and c.get("rule") == "R3") else c["proposed"])
        if gk == "cooking" and c["proposed"] == "not_cooking" and c.get("rule") == "R3":
            kind = "steps?"   # R3 is replaced by the gate: would need the steps the app gives without R3 (did not occur, see table)
        srv = next(json.loads((W / d / cid / "server.json").read_text(encoding="utf-8")) for d in dirs if (W / d / cid / "server.json").exists())
        t = srv["timing_s"]; read = t.get("pod_read_one_video") or t.get("pod_read_share") or 0
        times.append(max(g[cid]["call"]["wall_s"], read) + t.get("recipe_call", 0) + t.get("ko_call", 0) if gk == "cooking" else g[cid]["call"]["wall_s"])
        if kind == "steps": luna.update(c["luna"])
        rows[cid] = dict(group=c["group"], gate=gk, kind=kind, ok=(kind == WANT[c["group"]]))
    summ = {grp: f"{sum(r['ok'] for r in rows.values() if r['group'] == grp)}/{sum(1 for r in rows.values() if r['group'] == grp)}" for grp in WANT}
    summ.update(server_s_median=round(st.median(times), 1), luna_cook=dict(luna))
    out[path] = dict(summary=summ, clips=rows); print(path, summ)
(HERE / "runs" / "gate_path_scores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
a = sc["A_sonnet"]["summary"]; print("A_sonnet(+R1~R3) for reference:", {k: f"{a[k]['proposed_ok']}/{a[k]['n']}" for k in WANT}, a["luna_cook"])
