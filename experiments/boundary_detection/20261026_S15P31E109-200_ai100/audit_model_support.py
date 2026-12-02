"""CPU checkpoint/config audit of the preregistered common support bound."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
import torch
H=Path(__file__).resolve().parent;R=H.parents[2]
freeze=json.loads((H/'comparison_freeze_v2.json').read_text('utf-8'))
f=freeze['model_freeze'];b=R/f['baseline_checkpoint'];v=R/f['mobile_checkpoint']
assert hashlib.sha256(b.read_bytes()).hexdigest()==f['baseline_checkpoint_sha256']
assert hashlib.sha256(v.read_bytes()).hexdigest()==f['mobile_checkpoint_sha256']
ck=torch.load(b,map_location='cpu',weights_only=False);vc=torch.load(v,map_location='cpu',weights_only=False)
assert list(ck['spec']['dilations'])==[1,2,4] and len(ck['mean'])==92 and len(vc['mean'])==20
assert f['proposal_threshold']==.1 and f['proposal_nms_s']==1
result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','baseline_spec':ck['spec'],'baseline_dimension':92,'verifier_dimension':20,'checkpoint_sha256':{'baseline':f['baseline_checkpoint_sha256'],'mobile':f['mobile_checkpoint_sha256']},
 'support_derivation':{'TCN_conv_layers':'three kernel3 dilations1,2,4 => sampled-index radius7; input45diff+valid and its previous-step absolute derivative needs earliest rawframe i-9 and latest i+7',
 'descriptor':'MLP common inputs include current baseline score and its previous-step derivative => earliest frame i-10, latest i+7. Difference/embedding2s windows lie inside this conservative envelope.',
 'baseline_and_proposal_local_peak':'Compare baseline scores at i-1/i/i+1 => rawframe i-10..i+8.',
 'mobile_local_peak':'Two adjacent indices cannot both pass strict-left/non-strict-right baseline local-max inequalities. Thus a positive verifier proposal has -1 adjacent verifier output; there is no additional nested positive adjacent-MLP future context. NMS1 cannot make a new positive adjacent proposal.',
 'common_conservative_hull':'i-11..i+8; complete support required, no padded clip edges or invalid samples. Extra past index retained by preregistered policy; do not tighten based on measured performance.',
 'NMS_and_recursive':'Mask-invalid final candidate positions are removed before ranking/NMS/recursive selection; selected valid-score candidates can influence competition across a clip. This is offline selection, not a causal streaming model.'},
 'no_model_inference':True,'no_test_features':True,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(H/'verification_model_support.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print('MODEL_SUPPORT_AUDIT_PASS')
