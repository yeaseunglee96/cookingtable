"""Select only required prepared data, original code and last/best state for resume."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
ROOT=BASE.parents[2]


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


LAUNCH='''"""Standalone prepared-data entry point; no original91/105 checkout required."""
import importlib.util,json,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
if len(sys.argv)<2 or sys.argv[1] not in ['train','eval','status']:
    raise SystemExit('Supported: train --run NAME --dataset DATA --resume; eval/status --run NAME')
run=sys.argv[sys.argv.index('--run')+1]
cfg=json.loads((ROOT/'student/runs'/run/'config.json').read_text(encoding='utf-8'))
dataset=cfg['dataset']
meta=json.loads((ROOT/'student/datasets'/dataset/'metadata.json').read_text(encoding='utf-8'))
assert hashlib.sha256(json.dumps(meta['config'],sort_keys=True).encode()).hexdigest()==meta['config_sha256'],'Metadata config/hash mismatch'
assert cfg==dict(dataset=dataset,**meta['config']),'Run config differs from frozen dataset config'
source=ROOT/'versions'/dataset/'student.py'
spec=importlib.util.spec_from_file_location('portable_student',source)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
module.HERE=ROOT/'student';module.BASE=ROOT;module.ROOT=ROOT;module.S105=ROOT/'reference'
original_atomic_json=module.atomic_json
def atomic_json(path,value):
    if path.name=='status.json':
        for key in ['resume_command','next_cycle_command']:
            if key in value:
                value[key]=value[key].replace('python '+source.relative_to(ROOT).as_posix(),'python launch.py')
    return original_atomic_json(path,value)
module.atomic_json=atomic_json
module.main()
'''


def main():
    p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--runs',nargs='+',required=True)
    args=p.parse_args()
    assert re.fullmatch('[A-Za-z0-9_-]+',args.name)
    out=HERE/'exports'/args.name;out.mkdir(parents=True,exist_ok=False)
    records=[];datasets=set()
    def copy(src,relative):
        dst=out/relative;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    for name in dict.fromkeys(args.runs):
        assert re.fullmatch('[A-Za-z0-9_-]+',name)
        run=HERE/'runs'/name;cfg=read(run/'config.json');dataset=cfg['dataset'];datasets.add(dataset)
        pointers=read(run/'pointers.json')
        assert 'best' in pointers and 'last' in pointers
        for entry in pointers.values():
            assert sha(run/entry['path'])==entry['sha256']
        for file in ['config.json','pointers.json','status.json','initialization.json','history.jsonl','MIGRATION_COMPLETE','fork_dataset_source.py','home_lineage.json']:
            if (run/file).exists():copy(run/file,Path('student/runs')/name/file)
        for relative in {entry['path'] for entry in pointers.values()}:
            copy(run/relative,Path('student/runs')/name/relative)
        status=read(out/'student/runs'/name/'status.json')
        status['resume_command']=f'python launch.py train --dataset {dataset} --run {name} --resume'
        step=pointers['last']['step'];status['next_cycle_command']=status['resume_command']+f' --max-steps {((step//160)+1)*160}'
        (out/'student/runs'/name/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
        records.append(dict(run=name,dataset=dataset,best=pointers['best'],last=pointers['last']))
        for evaluation in run.glob('eval_*'):
            if evaluation.is_dir():
                for item in evaluation.iterdir():
                    if item.is_file():copy(item,Path('student/runs')/name/evaluation.name/item.name)
    for dataset in sorted(datasets):
        folder=HERE/'datasets'/dataset;meta=read(folder/'metadata.json')
        assert sha(folder/'data.npz')==meta['data_sha256']
        assert sha(folder/'student_source.py')==meta['code_sha256']
        for file in ['data.npz','metadata.json','student_source.py','prepare_source.py']:
            if not (folder/file).exists():continue
            copy(folder/file,Path('student/datasets')/dataset/file)
        copy(folder/'student_source.py',Path('versions')/dataset/'student.py')
        for source in (folder/'teacher_sources').glob('*'):
            if source.is_file():copy(source,Path('student/datasets')/dataset/'teacher_sources'/source.name)
    copy(BASE/'cohort.json',Path('cohort.json'));copy(BASE/'config.yaml',Path('config.yaml'))
    copy(HERE/'environment.json',Path('environment.json'))
    copy(HERE/'resume_home.py',Path('resume_home.py'))
    for tool in ['prepare_from_cache.py','fork_dataset.py','student_v2.py','run_student.py','update_ledger.py']:
        copy(HERE/tool,Path('student')/tool)
    for file in ['model_selection.json','model_selection_history.jsonl','home_trajectory_validation.json','portable_initial_v2_validation.json','stream_ancestry.json']:
        if (HERE/file).exists():copy(HERE/file,Path('evidence')/file)
    for item in (HERE/'validation').glob('*'):
        if item.is_file():copy(item,Path('evidence/validation')/item.name)
    if (HERE/'home_after_cutoff_validation.json').exists():copy(HERE/'home_after_cutoff_validation.json',Path('evidence/home_after_cutoff_validation.json'))
    for item in (HERE/'final_evaluation').glob('*'):
        if item.is_file():copy(item,Path('evidence/final_evaluation')/item.name)
    for item in (HERE/'policy_comparisons').glob('*/*'):
        if item.is_file() and any(item.parent.name.startswith(name+'__') for name in args.runs):
            copy(item,Path('evidence/policy_comparisons')/item.parent.name/item.name)
    for file in ['final_selection_frozen.json','final_test_launch.json','final_benchmark.json','final_benchmark.md']:
        if (BASE/'reports'/file).exists():copy(BASE/'reports'/file,Path('evidence/reports')/file)
    for item in (BASE/'portable/review_sources').rglob('*'):
        if item.is_file():copy(item,Path('portable/review_sources')/item.relative_to(BASE/'portable/review_sources'))
    copy(BASE/'state.json',Path('state.json'))
    state=read(BASE/'state.json')
    for jid,entry in state['jobs'].items():
        if entry.get('status')=='teacher_validated':
            copy(BASE/entry['request_path'],Path('jobs')/jid/'request.json')
            copy(BASE/entry['response_path'],Path('teacher/responses')/(jid+'.json'))
    source=ROOT/'experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark/source_snapshot/20261020_cpu_cross_v1/baseline_evaluate.py'
    copy(source,Path('reference/source_snapshot/20261020_cpu_cross_v1/baseline_evaluate.py'))
    (out/'launch.py').write_text(LAUNCH,encoding='utf-8')
    docs=['# 준비된 데이터로 이어 학습하기','','이 폴더 전체를 복사하고 Python·torch·NumPy를 설치한 환경에서 실행한다. 실제 검증한 버전은 environment.json에 있다. 원본91/105 폴더·원본 영상·인코더·다운로드는 필요하지 않다.','',
          '분할·체크 상태·AI 보조 출처는 metadata/teacher_sources snapshot에 보존했다. 추론은 저장된 MobileNet 특징 위의 head이며 새 영상 encoder나720p전체파이프라인을 제공하지 않는다.','',
          '## 재개 명령','']
    for record in records:
        run=record['run'];data=record['dataset'];last=record['last']['step'];goal=((last//160)+1)*160
        docs+=['```powershell',f'python launch.py status --run {run}',f'python launch.py train --dataset {data} --run {run} --resume --max-steps {goal}',f'python launch.py eval --run {run} --splits train,val','```','']
    docs+=['test는2026-10-20 17:40KST이전에평가차단된다. 최종평가는 --splits test. 학습은당일17:39부터새step을시작하지않고다음날재개할수있다.','',
           '## 오늘 저녁 집에서 이어 학습','',
           '실험실 종료 cutoff 이후 같은 날 이어가려면 별도 home fork와 실제 종료시각을 명시한다. 원본 run은 바꾸지 않고 weights/optimizer/scheduler/RNG/cursor를 계승한다. 다른 실행 루프 코드와 cutoff 정책 hash는 새 checkpoint/lineage/호출 영수증에 따로 남긴다. 시계를 바꾸지 않는다.','',
           '```powershell',f'python resume_home.py --student-root student --context-root . --from-run {records[-1]["run"]} --run home_continuation_v1 --max-steps {((records[-1]["last"]["step"]//160)+1)*160} --until "2026-10-21T02:00:00+09:00"','```','',
           '새 검증 Teacher 응답을 state.json/jobs/teacher/responses에 반영한 뒤에는 원본91 없이 human_v1 캐시로 데이터 버전을 추가할 수 있다. 엄격 검증·해시 일치가 된 train 응답만 읽는다.','',
           '```powershell','python student/prepare_from_cache.py --dataset teacher_home_v1 --archive-only',f'python student/fork_dataset.py --source-run {records[-1]["run"]} --dataset teacher_home_v1 --run home_new_batch_v1',f'python resume_home.py --student-root student --context-root . --run home_new_batch_v1 --resume --max-steps {records[-1]["last"]["step"]+40} --until "2026-10-21T02:00:00+09:00"','```','',
           '각 run의 최신/최선 가중치와 optimizer/scheduler/RNG/cursor를 포함한다. 그 외 수천개 checkpoint와 원본 특징파일은 제외했다. 데이터/설정/코드 hash가 달라지면 재개가 중단된다. Git게시 여부는 별도이며 이 export만으로 원격공유 완료를 뜻하지 않는다.']
    (out/'README.md').write_text('\n'.join(docs)+'\n',encoding='utf-8')
    files={p.relative_to(out).as_posix():dict(sha256=sha(p),bytes=p.stat().st_size) for p in out.rglob('*') if p.is_file()}
    manifest=dict(jira='S15P31E109-108',runs=records,datasets=sorted(datasets),files=files,
                  total_bytes=sum(v['bytes'] for v in files.values()),matcher_sha256=sha(source),
                  runtime_dependencies=['Python','torch','numpy'],original91_or105_required=False,git_state='local uncommitted export')
    (out/'bundle_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(export=out.relative_to(ROOT).as_posix(),bytes=manifest['total_bytes'],files=len(files),runs=args.runs)),flush=True)


if __name__=='__main__':main()
