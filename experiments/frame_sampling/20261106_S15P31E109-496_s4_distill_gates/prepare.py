"""고정된 S4 AI 목표와 학생 입력 준비 상태를 분리한다. GPU·모델 호출 없음."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
REPO=next(p for p in HERE.parents if (p/'.git').exists())
REF='f7315de4ed854899ab7558df0138c7a789fe44f4'
REF_PATH='experiments/boundary_detection/20261103_S15P31E109-404_recipe_steps_ref/recipe_steps_ref.json'
LOCK_PATH='experiments/frame_sampling/20261105_S15P31E109-435_small_vlm_diag/day8_gates/t4/split_lock.json'


def main():
    sha=subprocess.check_output(['git','rev-parse',REF],cwd=REPO,text=True).strip()
    raw=subprocess.check_output(['git','show',sha+':'+REF_PATH],cwd=REPO)
    targets=json.loads(raw)['clips']
    lock_raw=subprocess.check_output(['git','show','b617bc030653949baededfc8b076ff01fbe0dbc8:'+LOCK_PATH],cwd=REPO)
    lock=json.loads(lock_raw)
    split=lock['split'];groups={k:set(v) for k,v in split.items()}
    assert not groups['train'] & (groups['dev']|groups['final'])
    available={k:[c for c in v if c in targets] for k,v in split.items()}
    assert len(available['train'])==36
    train=[]
    for clip in available['train']:
        target=targets[clip];starts=[s['start'] for s in target['steps']]
        assert starts and starts[0]==0 and starts==sorted(set(starts)) and starts[-1]<target['n']
        value={'clip':clip,'split':'train','teacher':'Luna AI recipe reference; runtime identity as recorded upstream',
            'human_reviewed':False,'duration_s':target['n'],'target_steps_original':target['steps'],
            'source_commit':sha,'source_file':REF_PATH,'source_file_sha256':hashlib.sha256(raw).hexdigest(),
            'student_s3_input':None,'student_s3_input_ready':False,
            'not_ready_reason':'Fresh transcript from the fixed S3 ep2 on train36 is required; Luna frame targets are not student predictions.',
            'training_allowed_now':False}
        p=HERE/'targets/train'/f'{clip}.json';p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(value,ensure_ascii=False,indent=1)+'\n');train.append(clip)
    # 학습 패키지에는 개발·확인 정답 본문을 넣지 않고 평가용 포인터만 남긴다.
    evaluation={k:[{'clip':c,'source_commit':sha,'source_file':REF_PATH,'json_pointer':'/clips/'+c,
        'training_allowed':False} for c in available[k]] for k in ['dev','final']}
    (HERE/'evaluation_manifest.json').write_text(json.dumps(evaluation,ensure_ascii=False,indent=2)+'\n')
    manifest={'source_commit':sha,'source_reference_count':len(targets),'overlap_counts':{k:len(v) for k,v in available.items()},
        'train_clips':train,'student_s3_transcripts_ready':0,'training_ready':False,'new_model_calls':0,
        'new_gpu_calls':0,'holdout_target_bodies_in_training_package':False,
        'split_lock_sha256':hashlib.sha256(lock_raw).hexdigest(),
        'teacher_source_sha256':hashlib.sha256(raw).hexdigest()}
    (HERE/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k not in ['train_clips']},ensure_ascii=False))


if __name__=='__main__':main()
