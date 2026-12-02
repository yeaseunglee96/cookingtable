"""CLIP ViT-B/32 image features, as in the archived CLIP+KTS runs."""
from __future__ import annotations

import numpy as np

MODEL_ID = "openai/clip-vit-base-patch32"


class ClipEncoder:
    def __init__(self, allow_download=False):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        local = not allow_download
        self.processor = CLIPProcessor.from_pretrained(MODEL_ID, local_files_only=local)
        self.model = CLIPModel.from_pretrained(MODEL_ID, local_files_only=local).eval().to(self.device)

    def encode(self, images):
        torch = self.torch
        chunks = []
        with torch.inference_mode(), torch.autocast(self.device, dtype=torch.float16,
                                                    enabled=self.device == "cuda"):
            for i in range(0, len(images), 16):
                batch = self.processor(images=images[i:i + 16], return_tensors="pt")
                batch = {k: v.to(self.device) for k, v in batch.items()}
                feature = self.model.get_image_features(**batch)
                if hasattr(feature, "pooler_output"):
                    feature = feature.pooler_output
                chunks.append(torch.nn.functional.normalize(feature.float(), dim=-1).cpu().numpy())
        return np.concatenate(chunks).astype(np.float64)


def lazy_loader(allow_download=False):
    state = {}

    def load():
        if "enc" not in state:
            state["enc"] = ClipEncoder(allow_download)
        return state["enc"]
    return load
