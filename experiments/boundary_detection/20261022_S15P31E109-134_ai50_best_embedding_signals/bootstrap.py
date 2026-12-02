"""Snapshot reusable numeric routines; audit Git evidence without old32 training."""
import ast,csv,hashlib,io,json,pathlib,shutil,subprocess
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2]
old=R/'experiments/boundary_detection/20261022_S15P31E109-133_gemma_kts_signal_context'
src=(old/'core_snapshot.py').read_text(encoding='utf-8');tree=ast.parse(src)
names={'read','sha','dump','now','Head','normalize','predict','fit','counts','metric','candidates'}
nodes=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom)) or getattr(n,'name',None) in names]
(H/'temporal.py').write_text(ast.unparse(ast.Module(body=nodes,type_ignores=[]))+'\n',encoding='utf-8')
shutil.copyfile(old/'signals.py',H/'signals.py')
for name in ['model.py','evaluate.py']:
 shutil.copyfile(R/'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50'/name,H/('ai50_'+name))
# Rename the local evaluation import only; preserve exact original source separately.
p=H/'ai50_evaluate.py';p.write_text(p.read_text(encoding='utf-8').replace('from model import','from ai50_model import'),encoding='utf-8')
(H/'fonts').mkdir(exist_ok=True);shutil.copyfile(old/'fonts/Pretendard-Regular.ttf',H/'fonts/Pretendard-Regular.ttf')
ranking='experiments/boundary_detection/20261020_s1bench_unified/data/ranking.csv'
commit=subprocess.check_output(['git','log','-1','--format=%H','--',ranking],cwd=R,text=True).strip()
blob=subprocess.check_output(['git','show',commit+':'+ranking],cwd=R)
(H/'git-ranking-evidence.csv').write_bytes(blob)
rows=list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))
selected=[x for x in rows if x['budget_per_min']=='4' and x['method_id'] in ['egemma_kts_1fps','clip_kts_1fps','clip_rbf_pelt_budget']]
audit=dict(task='S15P31E109-134',selected_encoder='google/embeddinggemma-2',selection_basis='same32 same4/min sameboundaryF1; old data only consulted as historical selection evidence; no old32 caches or labels loaded in this experiment',
 git_commit=commit,git_path=ranking,git_blob_sha256=hashlib.sha256(blob).hexdigest(),rows=selected,
 caveat='DINO 54.3% in41video supervised report is observation A, not comparable boundary F1; no universal encoder-best claim',
 official_card='https://huggingface.co/google/embeddinggemma-2/blob/914f7f89142e33e77833254d9c9b90c3cef7303b/README.md',
 local_original_wrapper_missing=True,implementation='official SentenceTransformer vision-only multimodal encoder, pinned revision; match280 tokens/fullframeFP32; cannot claim bitwise oldwrapper reproduction')
(H/'encoder-selection.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(audit,ensure_ascii=False))
