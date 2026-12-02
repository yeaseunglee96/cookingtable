"""Repair only uniquely resolvable existing file aliases; never move media."""
import json,sys
from pathlib import Path
import run
sys.path.insert(0,str(run.ROOT/'tools/dataset'))
import path_support
def main():
    if (run.HERE/'runs/20261016_initial/alias_repair_audit.json').exists():raise RuntimeError('Existing repair audit is immutable; inspect it instead of overwriting')
    path=run.ROOT/'tools/dataset/legacy_paths.json';before=run.sha(path);aliases=json.loads(path.read_text(encoding='utf-8'));bad={k:v for k,v in aliases.items() if not Path(path_support.resolve_path(k)).exists()}
    wanted={Path(v).name for v in bad.values()};matches={name:[] for name in wanted}
    for p in (run.ROOT/'video').rglob('*'):
        if p.name in wanted and p.is_file():matches[p.name].append(p)
    updates=[]
    for old,target in bad.items():
        candidates=matches[Path(target).name]
        if len(candidates)!=1:raise RuntimeError('Ambiguous alias; no updates written: '+old)
        new=candidates[0].relative_to(run.ROOT).as_posix();updates.append({'alias':old,'previous_target':target,'current_target':new,'evidence':'unchanged exact basename, unique existing file in video/'})
    for row in updates:aliases[row['alias']]=row['current_target']
    path.write_text(json.dumps(aliases,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    run.dump(run.HERE/'runs/20261016_initial/alias_repair_audit.json',{'before_sha256':before,'after_sha256':run.sha(path),'updates':updates,'media_or_labels_modified':False})
    print('Repaired',len(updates),'unique aliases; no media or label edits')
if __name__=='__main__':main()
