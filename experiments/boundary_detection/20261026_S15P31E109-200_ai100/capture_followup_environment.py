"""Post-run interpreter observation, explicitly distinct from a runtime capture."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,json,platform,sys,hashlib
import numpy as np,torch
H=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--label',required=True);a=ap.parse_args();assert a.label in ('training_interpreter','verification_interpreter')
out=H/'runs/followup_environment_addendum_v1';out.mkdir(exist_ok=True);p=out/(a.label+'.json');assert not p.exists()
obj={'at':datetime.now(timezone.utc).isoformat(),'scope':'Post-run observation of the explicitly invoked interpreter, not a backdated in-run environment capture; no dependency install or global configuration changes performed in this work','label':a.label,'python_executable':sys.executable,'python_version':sys.version,'platform':platform.platform(),'numpy_version':np.__version__,'torch_version':torch.__version__,'torch_cuda_version':torch.version.cuda,'cuda_available_now':torch.cuda.is_available(),'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
if a.label=='training_interpreter' and obj['cuda_available_now']:obj['GPU_name_now']=torch.cuda.get_device_name(0)
p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),'utf-8');print('ENVIRONMENT_ADDENDUM_WRITTEN',a.label)
