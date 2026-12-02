"""Posthoc video-level uncertainty of the observed 1p versus 3p score gap."""

import json
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
source = json.loads((HERE / "audit.json").read_text(encoding="utf-8"))
groups = {name: [v for v in source["videos"].values() if v["set"] == name]
          for name in ("team16", "ek7")}
assert (len(groups["team16"]), len(groups["ek7"])) == (16, 7)
assert (sum(v["hit"] for v in groups["team16"]), sum(v["den"] for v in groups["team16"]),
        sum(v["hit"] for v in groups["ek7"]), sum(v["den"] for v in groups["ek7"])) == (2161, 2745, 1941, 3045)

rng = random.Random(20261113)
samples = []
for _ in range(20000):
    values = {}
    for name, videos in groups.items():
        draw = rng.choices(videos, k=len(videos))
        values[name] = sum(v["hit"] for v in draw) / sum(v["den"] for v in draw)
    samples.append(values["ek7"] - values["team16"])
samples.sort()
out = {
    "definition": "Posthoc unpaired video bootstrap; resample 7 EPIC first-person and 16 team third-person clips separately, weighted by annotator-second denominator. Descriptive only: viewpoint is confounded with dataset and reference quality.",
    "seed": 20261113,
    "replicates": len(samples),
    "first_person_videos": 7,
    "third_person_videos": 16,
    "first_person_hit_den": [1941, 3045],
    "third_person_hit_den": [2161, 2745],
    "first_minus_third": 1941 / 3045 - 2161 / 2745,
    "ci95_percentile": [samples[int(0.025 * len(samples))], samples[int(0.975 * len(samples))]],
}
(HERE / "viewpoint_uncertainty.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(out, ensure_ascii=False))
