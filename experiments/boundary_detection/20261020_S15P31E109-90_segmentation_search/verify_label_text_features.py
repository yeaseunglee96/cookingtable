"""Independent vocabulary provenance and stored-vector aggregation audit."""
import json
import os
from pathlib import Path
import re
import unicodedata
import numpy as np
from search import HERE,ROOT,sha,dump


def clean(text):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',text).casefold()).strip()


def main():
    cfg=json.loads((HERE/'config_label_text_states.json').read_text());folder=HERE/'feature_sets'/cfg['text_feature_set']
    target=folder/'independent_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());validation=json.loads((folder/'validation.json').read_text())
    assert validation['status']=='passed' and cfg==protocol['config']
    assert sha(HERE/'config_label_text_states.json')==protocol['config_sha256']
    assert sha(HERE/'label_text_features.py')==protocol['execution_source_sha256']
    assert all(sha(HERE/n)==v for n,v in protocol['dependencies'].items())
    source=HERE/'runs'/cfg['cohort_source_run'];assert sha(source/'protocol.json')==protocol['source_protocol_sha256']
    assert sha(source/'publication_validation.json')==protocol['source_publication_sha256']
    original=json.loads((source/'protocol.json').read_text());assert original['inputs']==protocol['inputs'] and original['fold_by_video']==protocol['fold_by_video']
    items={item['id']:item for item in protocol['inputs']};folds=protocol['fold_by_video']
    for item in items.values():assert sha(ROOT/item['label'])==item['label_sha256']
    pools=json.loads((folder/'vocabulary_pools.json').read_text());labels=sorted({clean(s['label']) for item in items.values() for s in item['segments']})
    assert pools['labels']==protocol['labels']==labels and len(pools['pools'])==128
    seen=set();sizes=[]
    for row in pools['pools']:
        key=row['outer_fold'],row['query_video'];assert key not in seen;seen.add(key);fold,vid=key;query=items[vid]
        refs=[item for item in items.values() if folds[item['id']]!=fold and item['source_group']!=query['source_group']]
        allowed=sorted(set(clean(s['label']) for item in refs for s in item['segments']))
        assert row['reference_videos']==[item['id'] for item in refs]
        assert row['labels']==allowed and [labels[index] for index in row['label_indices']]==allowed;sizes.append(len(allowed))
    assert seen=={(fold,vid) for fold in range(4) for vid in items}
    generic_folder=HERE/'feature_sets'/cfg['generic_text_feature_set'];generic_protocol=json.loads((generic_folder/'protocol.json').read_text());generic_validation=json.loads((generic_folder/'validation.json').read_text())
    assert protocol['generic_actions']==generic_protocol['actions'] and protocol['templates']==generic_protocol['templates']
    assert protocol['weights']==generic_protocol['weights'] and sha(Path(protocol['weights']['local_path']))==protocol['weights']['sha256']
    prompts=[template.format(text) for text in labels+protocol['generic_actions'] for template in protocol['templates']]
    assert prompts==protocol['prompts'] and validation['new_clip_text_forwards']==len(prompts)
    assert validation['batch_forward_calls']==(len(prompts)+15)//16 and validation['maximum_prompt_bpe_tokens']<=75
    path=ROOT/validation['feature_source'];assert sha(path)==validation['feature_sha256'];arrays=dict(np.load(path))
    prompt_vectors=arrays['prompt_vectors'];expected=[]
    for lo in range(0,len(prompts),3):
        vector=prompt_vectors[lo:lo+3].astype(np.float64).sum(axis=0)/3
        vector/=max(float(np.sqrt(np.sum(vector*vector))),1e-12);expected.append(vector)
    saved=np.concatenate([arrays['labels'],arrays['generic']]);error=float(np.max(abs(np.array(expected)-saved)));assert error<=1e-6
    assert saved.shape==(len(labels)+22,512) and np.isfinite(saved).all()
    norm_error=float(np.max(abs(np.linalg.norm(saved,axis=1)-1)));assert norm_error<=1e-5
    assert sha(ROOT/generic_validation['feature_source'])==generic_validation['feature_sha256']
    generic=np.load(ROOT/generic_validation['feature_source'])['features'];generic_error=float(np.max(abs(generic-arrays['generic'])));assert generic_error<=1e-6
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import open_clip
    tokenizer=open_clip.get_tokenizer('ViT-B-16');tokens=tokenizer(prompts).numpy();assert np.array_equal(tokens,arrays['tokens'])
    lengths=[len(tokenizer.encode(text)) for text in prompts];assert lengths==validation['prompt_bpe_lengths'] and max(lengths)<=75
    image_folder=HERE/'feature_sets'/cfg['feature_set'];image_receipts=json.loads((image_folder/'receipts.json').read_text())
    assert json.loads((image_folder/'validation.json').read_text())['status']=='passed'
    for vid in items:
        record=image_receipts[vid];assert sha(ROOT/record['source'])==record['sha256']
        image=np.load(ROOT/record['source'])['clip'];assert image.shape[1]==512 and np.isfinite(image).all()
    receipt=dict(status='passed',eligible_query_pools_reconstructed=128,vocabulary_size=len(labels),minimum_eligible_vocabulary=min(sizes),maximum_eligible_vocabulary=max(sizes),
                 prompt_vectors_aggregated=len(prompts),token_arrays_exact=True,maximum_aggregation_error=error,maximum_unit_norm_error=norm_error,
                 generic_maximum_absolute_error=generic_error,image_cache_hashes_checked=len(items),source_weights_checked=True,
                 verifier_sha256=sha(Path(__file__)),inputs={n:sha(folder/n) for n in ['protocol.json','validation.json','vocabulary_pools.json','text_features.npz']},
                 new_model_forwards=0,paid_api_calls=0,scope='All reference pools/exclusions and stored-vector arithmetic/tokenization independently reconstructed;image/text weight provenance checked. No independent re-inference of all label vectors,no semantic accuracy or segmentation benchmark completion.')
    dump(target,receipt);print(json.dumps(receipt),flush=True)


if __name__=='__main__':main()
