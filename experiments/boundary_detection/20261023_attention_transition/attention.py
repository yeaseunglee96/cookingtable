"""Extract sampled-query attention graphs without retaining full NxN matrices.

Graphs use 16 fixed normalized spatial query locations and ALL valid keys.
This is a sampled graph, not full attention, attribution, or an object detector.
"""
import math
import sys
import types
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F

H = Path(__file__).resolve().parent

class Probe:
    def __init__(self, name):
        self.name = name
        self.layers = [3, 7, 15] if name == 'gemma' else [7, 15, 23]
        self.enabled = True
        self.records = {}
        self.positions = None
        self.validation = []
        self.layout = None

    def begin(self):
        self.records = {}

    def capture(self, layer, q, k, v, mask=None, scale=None):
        if not self.enabled or layer not in self.layers:
            return
        positions=self.positions
        rows=[]
        for b in range(q.shape[0]):
            if positions is not None:self.positions=positions[b:b+1]
            mb=None if mask is None else mask[b:b+1] if mask.shape[0]>1 else mask
            self._capture_one(layer,q[b:b+1],k[b:b+1],v[b:b+1],mb,scale)
            rows.append(self.records[layer])
        self.positions=positions
        self.records[layer]=(np.stack([r[0] for r in rows]),np.stack([r[1] for r in rows]))

    def _capture_one(self, layer, q, k, v, mask=None, scale=None):
        if not self.enabled or layer not in self.layers:
            return
        assert q.shape[0] == 1 and q.shape[1] == k.shape[1]
        n = q.shape[-2]
        if self.name == 'gemma':
            xy = self.positions[0]
            valid = (xy >= 0).all(-1)
            xy = xy.float()
            xy01 = (xy + .5) / (xy[valid].amax(0) + 1)
            temporal = torch.zeros(n, device=q.device, dtype=torch.long)
            query_pool = valid
            time_bins = 1
        else:
            assert n == 4 + 16 * 16 * 16, n
            valid = torch.arange(n, device=q.device) >= 4
            flat = (torch.arange(n, device=q.device) - 4).clamp_min(0)
            frame = flat // 256
            xy01 = torch.stack([(flat % 16 + .5) / 16, (flat // 16 % 16 + .5) / 16], -1)
            temporal = frame.clamp_max(15) // 4
            query_pool = valid & (frame == 8)
            time_bins = 4
        targets = torch.tensor([[(x+.5)/4, (y+.5)/4] for y in range(4) for x in range(4)], device=q.device)
        distance = ((targets[:, None] - xy01[None]) ** 2).sum(-1)
        distance[:, ~query_pool] = torch.inf
        indices = distance.argmin(-1)
        assert indices.unique().numel() == 16
        qs = q[:, :, indices]
        logits = (qs.float() * (scale if scale is not None else q.shape[-1] ** -.5)) @ k.float().transpose(-2, -1)
        selected_mask = None
        if mask is not None:
            selected_mask = mask if mask.shape[-2] == 1 else mask[..., indices, :]
            if selected_mask.dtype == torch.bool:
                logits = logits.masked_fill(~selected_mask, -torch.inf)
            else:
                logits = logits + selected_mask.float()
        weights = logits.softmax(-1)
        assert torch.isfinite(weights).all()
        if layer not in [x['layer'] for x in self.validation]:
            # Independent fused attention output check on actual selected queries.
            actual = F.scaled_dot_product_attention(qs, k, v, attn_mask=selected_mask, dropout_p=0., scale=scale)
            reconstructed = weights @ v.float()
            delta = (actual.float() - reconstructed).abs()
            relative = float(torch.linalg.vector_norm(delta) / torch.linalg.vector_norm(actual.float()).clamp_min(1e-8))
            assert relative < .02, (self.name, layer, relative)
            self.validation.append(dict(layer=layer, tokens=n, heads=q.shape[1], query_count=16,
                                        relative_l2_error=relative, max_abs_error=float(delta.max()),
                                        row_sum_max_error=float((weights.sum(-1)-1).abs().max())))
        # CLS mass is retained as a separate bin for InternVideo; padding has zero mass.
        bins = temporal * 16 + (xy01[:, 1] * 4).long().clamp(0, 3) * 4 + (xy01[:, 0] * 4).long().clamp(0, 3)
        bins[~valid] = time_bins * 16
        pooled = torch.zeros((q.shape[1], 16, time_bins * 16 + 1), device=q.device)
        pooled.scatter_add_(-1, bins[None, None].expand(q.shape[1], 16, n), weights[0])
        graph = pooled.mean(0).flatten()
        entropy = -(weights.clamp_min(1e-12).log() * weights).sum(-1)[0].mean(-1) / math.log(n)
        concentration = weights.amax(-1)[0].mean(-1)
        # Invariant to permuting key coordinates for these sampled query rows.
        # Query selection itself still depends on spatial position.
        structure = torch.cat([entropy, concentration])
        if time_bins > 1:
            time_mass = pooled[:, :, :64].reshape(q.shape[1], 16, 4, 16).sum(-1).mean(1).flatten()
            structure = torch.cat([structure, time_mass])
        self.records[layer] = (graph.cpu().numpy(), structure.cpu().numpy())
        self.layout = dict(layers=self.layers, query_grid=[4, 4], key_grid=[4, 4], key_time_bins=time_bins,
                           extra_key_bin='CLS mass for IVN, padding mass (zero) for Gemma',
                           heads=q.shape[1], graph_dim_per_layer=len(graph), structure_dim_per_layer=len(structure))

    def arrays(self):
        assert set(self.records) == set(self.layers), self.records.keys()
        graph = np.concatenate([self.records[l][0] for l in self.layers],axis=1).astype(np.float32)
        structure = np.concatenate([self.records[l][1] for l in self.layers],axis=1).astype(np.float32)
        return graph, structure

def load_gemma():
    from sentence_transformers import SentenceTransformer
    from transformers.modeling_utils import ALL_ATTENTION_FUNCTIONS
    probe = Probe('gemma')
    model = SentenceTransformer(str(H/'runtime/gemma'), device='cuda', local_files_only=True,
        model_kwargs={'torch_dtype': torch.bfloat16, 'attn_implementation': 'sdpa'}, config_kwargs={'audio_config': None})
    model[0].processor.image_processor.max_soft_tokens = 280
    model.eval()
    original = ALL_ATTENTION_FUNCTIONS['sdpa']
    def wrapped(module, query, key, value, attention_mask, **kwargs):
        if type(module).__name__ == 'Gemma4VisionAttention':
            probe.capture(module.layer_idx, query, key, value, attention_mask, kwargs.get('scaling'))
        return original(module, query, key, value, attention_mask, **kwargs)
    ALL_ATTENTION_FUNCTIONS.register('sdpa', wrapped)
    vision = [m for m in model.modules() if type(m).__name__ == 'Gemma4VisionEncoder']
    assert len(vision) == 1
    def positions(module, args, kwargs):
        probe.positions = kwargs['pixel_position_ids']
    vision[0].register_forward_pre_hook(positions, with_kwargs=True)
    def encode(images):
        return model.encode([{'image': img} for img in images], batch_size=len(images), normalize_embeddings=True, show_progress_bar=False)
    return model, probe, encode

def load_internvideo():
    from transformers import AutoConfig, AutoModel
    import transformers.modeling_utils
    from einops import rearrange
    # These names are imported by the pinned source but never called in the unfused path.
    for name in ['flash_attn', 'flash_attn.flash_attn_interface', 'flash_attn.bert_padding', 'flash_attn.modules',
                 'flash_attn.modules.mlp', 'flash_attn.ops', 'flash_attn.ops.rms_norm']:
        mod = types.ModuleType(name)
        for attr in ['flash_attn_varlen_qkvpacked_func', 'unpad_input', 'pad_input', 'FusedMLP', 'DropoutAddRMSNorm']:
            setattr(mod, attr, None)
        sys.modules.setdefault(name, mod)
    path = str(H/'runtime/internvideo')
    cfg = AutoConfig.from_pretrained(path, trust_remote_code=True, local_files_only=True)
    cfg.model_config.update(use_flash_attn=False, use_fused_rmsnorm=False, use_fused_mlp=False)
    model, info = AutoModel.from_pretrained(path, config=cfg, trust_remote_code=True, local_files_only=True, output_loading_info=True)
    assert not info['missing_keys'] and not info['unexpected_keys'], info
    model = model.cuda().half().eval()
    probe = Probe('internvideo')
    for index, block in enumerate(model.model.blocks):
        block.mlp.act = torch.nn.GELU(approximate='tanh')
        attn = block.attn
        def fast(self, x, layer=index):
            b, n, c = x.shape
            q, k, v = self.qkv(x).reshape(b, n, 3, self.num_heads, c//self.num_heads).permute(2,0,3,1,4).unbind(0)
            if self.qk_normalization:
                q = self.q_norm(q.transpose(1,2).flatten(-2,-1)).view(b,n,self.num_heads,-1).transpose(1,2)
                k = self.k_norm(k.transpose(1,2).flatten(-2,-1)).view(b,n,self.num_heads,-1).transpose(1,2)
            probe.capture(layer, q, k, v, scale=self.scale)
            y = F.scaled_dot_product_attention(q, k, v, dropout_p=0., scale=self.scale)
            return self.proj_drop(self.proj(y.transpose(1,2).reshape(b,n,c)))
        attn.forward = types.MethodType(fast, attn)
    def encode(frames):
        assert frames.shape[1:] == (16, 224, 224, 3)
        x = ((frames.astype(np.float32)/255 - np.array([.485,.456,.406],np.float32)) / np.array([.229,.224,.225],np.float32)).transpose(0,4,1,2,3)
        tokens = model.extract_features(torch.from_numpy(x.copy()).cuda().half())
        return tokens.float().mean(1).cpu().numpy()
    return model, probe, encode
