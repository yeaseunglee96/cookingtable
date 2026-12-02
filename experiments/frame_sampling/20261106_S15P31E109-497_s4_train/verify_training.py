"""완료한 학습을 다시 하지 않고 체크포인트와 학습 기록을 검증한다."""
import os,json
from pathlib import Path
from core import save
out=Path(os.environ['S4_ROOT'])/'out';source=Path(os.environ['S4_TRAIN_ROOT']);rep=json.loads((out/'train_report.json').read_text());assert rep['epochs_done']==2 and rep['log'][-1]['step']==70
for ep in [1,2]:
 p=source/f'ckpt_ep{ep}';assert (p/'adapter_model.safetensors').stat().st_size>1000000;cfg=json.loads((p/'adapter_config.json').read_text());assert cfg['r']==16 and cfg['lora_alpha']==32
save(out/'reused_training.json',{'source':str(source),'epochs':2,'source_optimizer_steps':70,'fresh_training_steps':0,'human_reviewed':False})
