"""한 실행의 결과 요약 출력: python show.py <runs_dir>"""
import json, pathlib, sys
sys.stdout.reconfigure(encoding="utf-8")
for d in sorted(pathlib.Path(sys.argv[1]).iterdir()):
    if not (d / "server.json").exists(): continue
    s = json.loads((d / "server.json").read_text(encoding="utf-8"))
    o = json.loads((d / "app_outcome.json").read_text(encoding="utf-8")) if (d / "app_outcome.json").exists() else {}
    j = json.loads((d / "luna_judge.json").read_text(encoding="utf-8")) if (d / "luna_judge.json").exists() else {}
    oc = o.get("outcome", {})
    print(f"== {d.name} {s['seconds']}s every={s['every']} sent={s.get('sent')} read={len(s.get('readings', []))} | {oc.get('kind')} {oc.get('why') or oc.get('share') or ''} cook={o.get('cooking_share')} | {s['timing_s']}")
    a = j.get("answer") or {}; vs = {x.get("n"): x for x in a.get("steps", [])}
    for i, st in enumerate(oc.get("steps", [])):
        v = vs.get(i + 1, {})
        print(f"   {st['start']:>4}-{st['end']:<4} {st['label']}  [{v.get('verdict')}] {v.get('seen', '')}")
    if a.get("missed"): print("   missed:", a["missed"])
    for c in s["calls"]:
        u = c.get("usage") or {}
        print(f"   call {c['stage']:6} {c['wall_s']:>6}s {c.get('status')} {c.get('actual_models')} out={u.get('output_tokens')} rep${c.get('cost_usd_reported')}")
