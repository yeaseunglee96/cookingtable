"""Read-only provenance/dependency audit; credentials are never serialized."""
import csv, json, importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def main():
    rows=[]
    for p in sorted((ROOT/'video').rglob('labels_*.csv')):
        if 'TRASH' in p.parts or not list(p.parent.glob('*.mp4')): continue
        labels=list(csv.DictReader(p.open(encoding='utf-8-sig')))
        meta=[]
        for j in p.parent.glob('labels_*.json'):
            obj=json.loads(j.read_text(encoding='utf-8-sig'))
            prov=obj.get('provenance',{})
            meta.append({'file':j.name,'provenance':{k:prov.get(k) for k in ['annotator_type','human_reviewed','model','thinking_level','sampling_fps','annotation_policy']},'videos':[{'sha256':v.get('sha256'),'annotation':{k:v.get('annotation',{}).get(k) for k in ['author','completed']},'segments':[{k:s.get(k) for k in ['start_s','end_s','label','reviewed','ai_origin']} for s in v.get('annotation',{}).get('segments',[])]} for v in obj.get('videos',[])]})
        rows.append({'path':p.relative_to(ROOT).as_posix(),'rows':labels,'metadata':meta})
    out=Path(__file__).with_name('input_audit.json')
    out.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    for r in rows:
        print(r['path'],len(r['rows']),json.dumps(r['metadata'],ensure_ascii=False)[:1700])
if __name__=='__main__': main()
