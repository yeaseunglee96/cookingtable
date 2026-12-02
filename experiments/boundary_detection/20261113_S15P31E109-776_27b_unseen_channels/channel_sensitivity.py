"""Posthoc channel-cluster uncertainty for the locked 4-27 comparison."""

import json
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
data = json.loads((HERE / "agreement.json").read_text(encoding="utf-8"))
clips = data["per_clip"]
assert len(clips) == 59

channels = {}
for cid, clip in clips.items():
    group = clip["group"]
    assert group.startswith("youtube-channel:") and clip["den"] >= 0, cid
    entry = channels.setdefault(group, {"clips": 0, "den": 0, "trained_hit": 0, "half_hit": 0})
    entry["clips"] += 1
    entry["den"] += clip["den"]
    entry["trained_hit"] += clip["new_hit"]
    entry["half_hit"] += clip["old_hit"]

assert len(channels) == 12
assert (sum(x["den"] for x in channels.values()),
        sum(x["trained_hit"] for x in channels.values()),
        sum(x["half_hit"] for x in channels.values())) == (11004, 6644, 7304)

rng = random.Random(20261113)
names = sorted(channels)
samples = []
for _ in range(20000):
    drawn = rng.choices(names, k=len(names))
    den = sum(channels[name]["den"] for name in drawn)
    samples.append(sum(channels[name]["trained_hit"] - channels[name]["half_hit"]
                       for name in drawn) / den)
samples.sort()

out = {
    "definition": "Posthoc paired bootstrap resampling 12 source channels; ratio of summed seconds; trained minus half Sonnet name agreement. Not human accuracy or a new independent test.",
    "seed": 20261113,
    "replicates": len(samples),
    "channels": len(channels),
    "clips": len(clips),
    "den": 11004,
    "trained_minus_half": (6644 - 7304) / 11004,
    "ci95_percentile": [samples[int(0.025 * len(samples))], samples[int(0.975 * len(samples))]],
    "top_two_channel_den_share": sum(sorted((v["den"] for v in channels.values()), reverse=True)[:2]) / 11004,
    "by_channel": {name: {**v, "difference": (v["trained_hit"] - v["half_hit"]) / v["den"]}
                   for name, v in sorted(channels.items())},
}
(HERE / "channel_sensitivity.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: out[k] for k in ("channels", "clips", "den", "trained_minus_half", "ci95_percentile", "top_two_channel_den_share")}))
