"""Real-frame batch alignment, actual precision, and IVN reference-path parity."""
import argparse
import importlib.metadata
import itertools
import json
import time
import types
import numpy as np
import torch
from attention import load_gemma,load_internvideo
from extract import H,DATA,native_frames,clip_frames,dump,sha

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--encoder',required=True,choices=['gemma','internvideo']);a=parser.parse_args()
    torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    dataset=json.loads((DATA/'data/dataset.json').read_text(encoding='utf-8'));video=dataset['videos'][0]
    model,probe,encode=(load_gemma if a.encoder=='gemma' else load_internvideo)()
    qtypes={};original=probe._capture_one
    def track(layer,q,k,v,mask=None,scale=None):
        qtypes[str(layer)]=dict(q=str(q.dtype),k=str(k.dtype),v=str(v.dtype));return original(layer,q,k,v,mask,scale)
    probe._capture_one=track
    if a.encoder=='gemma':
        source=native_frames(DATA/video['media_path'],H/'validation-decode.log')
        try:batch=list(itertools.islice(source,8))
        finally:source.close()
        order=np.argsort([-model._input_length({'image':x}) for x in batch]);np.testing.assert_array_equal(order,np.arange(len(batch)))
    else:
        frames=clip_frames(DATA/video['media_path']);batch=np.stack([frames[np.clip(np.arange(t*4-8,t*4+8),0,len(frames)-1)] for t in range(4)])
    began=time.perf_counter()
    with torch.inference_mode():
        probe.begin();emb=encode(batch);graph,structure=probe.arrays();checks=[]
        for row in range(len(batch)):
            probe.begin();single=encode(batch[row:row+1]);g,s=probe.arrays()
            cos=float(np.dot(emb[row],single[0])/(np.linalg.norm(emb[row])*np.linalg.norm(single[0])))
            error=float(np.max(np.abs(graph[row]-g[0])))
            assert cos>.999 and error<.02,(row,cos,error)
            checks.append(dict(row=row,embedding_cosine=cos,graph_max_abs_error=error))
        reference=None
        if a.encoder=='internvideo':
            probe.enabled=False;fast=encode(batch[:1]);saved=[]
            for block in model.model.blocks:
                saved.append(block.attn.forward);block.attn.forward=block.attn._naive_attn
            try:plain=encode(batch[:1])
            finally:
                for block,forward in zip(model.model.blocks,saved):block.attn.forward=forward
            cos=float(np.dot(fast[0],plain[0])/(np.linalg.norm(fast[0])*np.linalg.norm(plain[0])))
            relative=float(np.linalg.norm(fast-plain)/np.linalg.norm(plain));assert cos>.999 and relative<.02,(cos,relative)
            reference=dict(original_naive_vs_sdpa_cosine=cos,relative_l2=relative)
    specs=json.loads((H/'protocol.json').read_text(encoding='utf-8'))['user_requested_encoders'][a.encoder]
    dump(H/(a.encoder+'-encoder-validation.json'),dict(status='PASS',actual_encoder=specs,actual_parameter_dtype=str(next(model.parameters()).dtype),actual_attention_dtypes=qtypes,
        thinking_level='not_applicable_frozen_encoder',weight_sha256=sha(H/'runtime'/a.encoder/'model.safetensors'),model_parameters=sum(p.numel() for p in model.parameters()),
        packages={p:importlib.metadata.version(p) for p in ['torch','transformers','sentence-transformers','numpy']},gpu=torch.cuda.get_device_name(0),
        batch_alignment=checks,reference_path=reference,wall_s=time.perf_counter()-began,paid_calls=0,source_sha256=sha(__file__)))
    print(a.encoder,'ENCODER_VALIDATION_PASS',reference,flush=True)

if __name__=='__main__':main()
