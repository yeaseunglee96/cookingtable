"""Check recorded source groups without exposing URLs or credentials."""
import csv,json,hashlib,platform,importlib.metadata as metadata
import run
def main():
    out=run.HERE/'runs/20261016_initial';p=json.loads((out/'protocol.json').read_text(encoding='utf-8'));mf=list(csv.DictReader((run.ROOT/'video/manifest.csv').open(encoding='utf-8-sig')))
    records=[]
    for v in p['inputs']:
        rows=[r for r in mf if r['oid'].removeprefix('sha256:')==v['video_sha256']];assert len(rows)==1
        r=rows[0];parent=r['parent_oid'].removeprefix('sha256:');url_hash=hashlib.sha256(r['source_url'].encode()).hexdigest() if r['source_url'] else None
        group='parent:'+parent if parent else ('url:'+url_hash if url_hash else 'file:'+v['video_sha256'])
        records.append({'video_id':v['id'],'split':v['split'],'recorded_parent_oid':parent or None,'source_url_sha256':url_hash,'source_start_s':r['source_start_s'] or None,'source_end_s':r['source_end_s'] or None,'group':group,'original_source_identity_complete':bool(parent or url_hash)})
    overlap={r['group'] for r in records if r['split']=='development'}&{r['group'] for r in records if r['split']=='evaluation'};assert not overlap
    run.dump(out/'source_provenance_audit.json',{'manifest_sha256':run.sha(run.ROOT/'video/manifest.csv'),'no_recorded_source_group_overlap':True,'records':records,'limitation':'For files without recorded original source identity, distinct media hashes do not prove unrelated filming sessions; same dishes/camera setups remain correlated.'})
    packages={}
    for name in ['numpy','scipy','scikit-learn','opencv-python','ruptures','reportlab','PyMuPDF','Pillow','torch','torchvision','transformers','open_clip_torch','safetensors','huggingface-hub','requests','python-dotenv','imageio-ffmpeg','google-genai']:
        try:packages[name]=metadata.version(name)
        except metadata.PackageNotFoundError:packages[name]='not installed under this distribution name'
    run.dump(out/'environment.json',{'platform':platform.platform(),'python':platform.python_version(),'packages':packages,'embedding_device':'cpu','credentials':'loaded privately from workspace-root .env; never serialized'})
    print('Recorded parent-source split audit passed; environment versions saved')
if __name__=='__main__':main()
