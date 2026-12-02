"""Caption-free monotone CLIP/text alignment pilot for a generic steak recipe.

This tests the sequence-prior idea, not StepFormer or Drop-DTW reproduction.
No ground-truth timestamps are used to build prompts or fit the alignment.
"""
import json
from pathlib import Path

import numpy as np
import torch
from transformers import CLIPModel, CLIPTokenizerFast

from boundary_eval import GT, kts, metrics

ROOT = Path(__file__).parent
DATA = ROOT if (ROOT / "clip_masked_1fps.npy").exists() else ROOT.parent / "work"
MODEL = "openai/clip-vit-base-patch32"
TIMES = np.arange(3, 134)
FEATURES = np.load(DATA / "clip_masked_1fps.npy").astype(np.float64)

# Generic recipe vocabulary fixed independently of this video's timestamps.
# It does not encode this video's pan-flip, lid, or repeat-seasoning sequence.
STAGES = [
    ("pan", "a photo of an empty frying pan heating on a stove"),
    ("oil", "a photo of someone pouring cooking oil into a frying pan"),
    ("meat", "a photo of raw steak being placed in a frying pan"),
    ("season", "a photo of someone seasoning a steak in a frying pan"),
    ("sear", "a photo of steak searing in a frying pan"),
    ("turn", "a photo of someone turning a steak over in a frying pan"),
    ("second_side", "a photo of steak searing on its other side in a frying pan"),
    ("finish", "a photo of cooked steak being sliced with a knife"),
]


def text_features():
    tokenizer = CLIPTokenizerFast.from_pretrained(MODEL, local_files_only=True)
    model = CLIPModel.from_pretrained(MODEL, local_files_only=True).eval()
    tokens = tokenizer([prompt for _, prompt in STAGES], padding=True,
                       truncation=True, return_tensors="pt")
    with torch.inference_mode():
        features = model.get_text_features(**tokens)
        if hasattr(features, "pooler_output"):
            features = features.pooler_output
        features = torch.nn.functional.normalize(features, dim=-1)
    return features.cpu().numpy().astype(np.float64)


def align(scores, min_len=2):
    """Viterbi monotone path with every step present and minimum occupancy."""
    n, m = scores.shape
    prefix = np.vstack([np.zeros(m), np.cumsum(scores, axis=0)])
    dp = np.full((m+1, n+1), -np.inf)
    back = np.full((m+1, n+1), -1, dtype=int)
    dp[0, 0] = 0
    for stage in range(1, m+1):
        for end in range(stage*min_len, n-(m-stage)*min_len+1):
            best, best_start = -np.inf, -1
            for start in range((stage-1)*min_len, end-min_len+1):
                value = dp[stage-1, start]+prefix[end, stage-1]-prefix[start, stage-1]
                if value > best:
                    best, best_start = value, start
            dp[stage, end], back[stage, end] = best, best_start
    ends = [n]
    end = n
    for stage in range(m, 0, -1):
        end = int(back[stage, end])
        if end < 0:
            raise RuntimeError("alignment failed")
        ends.append(end)
    starts = sorted(ends)[1:-1]
    return [int(TIMES[i]) for i in starts]


def main():
    texts = text_features()
    raw = FEATURES @ texts.T
    # Center each prompt and each frame. This is prompt-relative evidence,
    # not a supervised probability or fitted duration distribution.
    centered = raw-raw.mean(axis=0, keepdims=True)
    centered /= raw.std(axis=0, keepdims=True)+1e-6
    scores = centered-centered.mean(axis=1, keepdims=True)
    pred = align(scores)
    kts_pred = [int(TIMES[i]) for i in kts(FEATURES, len(pred))]
    uniform = [float(t) for t in np.linspace(6, 131, len(pred))]
    result = {"video": "U84grB8u_-k.mp4", "method": "generic recipe text CLIP similarities + forced monotone Viterbi alignment; not StepFormer/Drop-DTW",
              "selection_used_ground_truth": False,
              "inputs": "cached 131 cropped CLIP image frames at 1fps, CLIP text prompts; no subtitle/audio/OCR",
              "vlm_calls": 0, "stages": STAGES,
              "ground_truth_action_onsets_s": GT,
              "boundaries_by_stage": [{"stage_starting": STAGES[j+1][0], "t_s": t}
                                      for j, t in enumerate(pred)],
              "ordered_alignment": {"candidates_s": pred, "plus_minus_3_s": metrics(pred),
                                    "plus_minus_1_s": metrics(pred, 1)},
              "kts_same_count": {"candidates_s": kts_pred, "plus_minus_3_s": metrics(kts_pred),
                                 "plus_minus_1_s": metrics(kts_pred, 1)},
              "uniform_same_count": {"candidates_s": uniform, "plus_minus_3_s": metrics(uniform),
                                     "plus_minus_1_s": metrics(uniform, 1)},
              "similarity_at_selected_s": [{"t_s": t, "stage_scores":
                                            {name: round(float(raw[t-3, j]), 4)
                                             for j, (name, _) in enumerate(STAGES)}}
                                           for t in pred]}
    (ROOT / "ordered_recipe_alignment_results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for name in ["ordered_alignment", "kts_same_count", "uniform_same_count"]:
        x = result[name]
        print(name, x["plus_minus_3_s"]["matched"], x["plus_minus_1_s"]["matched"], x["candidates_s"])


if __name__ == "__main__":
    main()
